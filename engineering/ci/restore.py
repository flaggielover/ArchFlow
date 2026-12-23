"""R15c 本机备份演练。只在临时库操作。"""
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile, copytree
import sqlite3
import sys
from tempfile import TemporaryDirectory


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def inventory(folder):
    db = folder / "demo.db"
    result = {"sha256": digest(db), "sqlite": sqlite3.sqlite_version}
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as con:
        assert con.execute("pragma integrity_check").fetchall() == [("ok",)]
        assert not con.execute("pragma foreign_key_check").fetchall()
        result["migration"] = con.execute("pragma user_version").fetchone()[0]
        result["rows"] = {name: con.execute(f"select count(*) from {name}").fetchone()[0]
                          for name in ("project", "history")}
        result["files"] = dict(con.execute("select filename, digest from history"))
        result["file_count"] = len(result["files"])
        assert result["file_count"] == result["rows"]["history"]
    return result


def verify(folder, manifest):
    assert inventory(folder) == manifest
    for name, expected in manifest["files"].items():
        assert digest(folder / name) == expected


def replay(folder):
    with closing(sqlite3.connect(folder / "demo.db")) as db:
        name, path = db.execute("select name, filename from project join history "
                                "on project.id = history.project_id").fetchone()
        assert (name, (folder / path).read_text("utf8")) == ("住宅 A", "庭院 v1")


def drill(root):
    current, tmp, backup, restore = [root / x for x in ("live", "pending", "saved", "new")]
    current.mkdir()
    tmp.mkdir()
    source = current / "demo.db"
    image = current / "brief.txt"
    image.write_text("庭院 v1", encoding="utf8")
    with closing(sqlite3.connect(source)) as writer:
        assert writer.execute("pragma journal_mode=wal").fetchone() == ("wal",)
        writer.executescript("""
            pragma foreign_keys=on;
            pragma wal_autocheckpoint=0;
            pragma user_version=1;
            create table project(id integer primary key, name text);
            create table history(project_id references project(id), filename text, digest text);
            pragma wal_checkpoint(truncate);
            insert into project values(1, '住宅 A');
        """)
        writer.execute("insert into history values (1, ?, ?)", (image.name, digest(image)))
        writer.commit()
        writer.execute("insert into project values (2, '住宅 B')")
        assert writer.in_transaction
        with closing(sqlite3.connect(source)) as reader, closing(sqlite3.connect(tmp / "demo.db")) as dest:
            reader.backup(dest)
        copyfile(source, root / "stale.db")
        writer.commit()
        assert writer.execute("select count(*) from project").fetchone() == (2,)

    meta = inventory(tmp)
    assert meta["migration"] == 1 and meta["rows"] == {"history": 1, "project": 1}
    for filename in meta["files"]:
        copyfile(current / filename, tmp / filename)
    verify(tmp, meta)
    (tmp / "manifest.json").write_text(json.dumps({
        "utc": datetime.now(timezone.utc).isoformat(), "inventory": meta
    }), encoding="utf8")
    tmp.rename(backup)
    copytree(backup, restore)
    expected = json.loads((restore / "manifest.json").read_text("utf8"))["inventory"]
    verify(restore, expected)
    replay(restore)
    with closing(sqlite3.connect(root / "stale.db")) as db:
        assert db.execute("select count(*) from history").fetchone() == (0,)
    assert digest(root / "stale.db") != expected["sha256"]
    (restore / image.name).write_bytes(b"corrupt")
    try:
        verify(restore, expected)
    except AssertionError:
        verify(backup, expected)
    else:
        raise AssertionError("未检出附件损坏")
    print("Python", sys.version.split()[0], "SQLite", sqlite3.sqlite_version,
          "WAL 写中备份、隔离恢复、历史读回、丢 WAL 与附件损坏检查通过")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("禁止优化模式")
    with TemporaryDirectory() as folder:
        drill(Path(folder))
