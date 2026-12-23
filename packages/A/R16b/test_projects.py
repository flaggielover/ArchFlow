from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json

from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
import pytest
import sqlalchemy as sa

from packages.A.R16b.projects import Projects, ProjectError
from packages.A.R16b.routes import local_app


@pytest.fixture()
def store(tmp_path):
    db = Projects(tmp_path / "data")
    db.migrate()
    return db


def test_empty_and_rollback(store):
    store.migrate()
    with store.engine.connect() as db:
        assert db.exec_driver_sql("pragma foreign_keys").scalar() == 1
        assert db.exec_driver_sql("pragma journal_mode").scalar() == "wal"
        assert db.exec_driver_sql("select version_num from alembic_version").scalar() == "0001"
    store.migrate(rollback=True)
    assert not sa.inspect(store.engine).has_table("projects")
    store.migrate()
    store.for_owner("a").create("住宅")
    with pytest.raises(RuntimeError, match="非空"):
        store.migrate(rollback=True)
    assert len(store.for_owner("a").list()) == 1


def test_scope_and_restart(store):
    w = store.for_owner("owner")
    a, b = [w.create("同名住宅") for _ in range(2)]
    assert a["project_id"] != b["project_id"]
    for row in (a, b):
        for kind in ("tasks", "files"):
            path = w.scope(row["project_id"], kind)
            (path / "same.txt").write_text(row["project_id"])
    updated = w.update(a["project_id"], name="庭院住宅", expected=a["updated_at"])
    again = Projects(store.root)
    again.migrate()
    w = again.for_owner("owner")
    assert w.open(b["project_id"]) == b
    assert w.open(a["project_id"]) == updated
    for row in (updated, b):
        for kind in ("tasks", "files"):
            path = w.scope(row["project_id"], kind)
            assert (path / "same.txt").read_text() == row["project_id"]
    other = again.for_owner("other")
    assert other.list() == []
    for op in (lambda: other.open(a["project_id"]), lambda: other.scope(a["project_id"], "files"),
               lambda: other.update(a["project_id"], expected=updated["updated_at"], archive=True)):
        with pytest.raises(ProjectError, match="PROJECT_NOT_FOUND"):
            op()


def test_contract(store):
    root = Path(__file__).resolve().parents[3] / "contracts/v1/schemas"
    schemas = [json.loads(p.read_text("utf8")) for p in root.glob("*.json")]
    registry = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in schemas)
    spec = json.loads((root / "project.schema.json").read_text("utf8"))
    record = store.for_owner("a").create(" 住宅 ")
    Draft202012Validator(spec, registry=registry).validate(record)
    assert record["name"] == "住宅" and "owner" not in record


@pytest.mark.parametrize("name", [None, False, "", "  ", "\u200b", "a\x00b", "b"*201])
def test_rejected_names(store, name):
    w = store.for_owner("owner")
    with pytest.raises(ProjectError, match="INVALID_NAME"):
        w.create(name)
    assert w.list() == []


def test_invalid_scope(store):
    w = store.for_owner("a")
    with pytest.raises(ProjectError):
        w.scope("../../", "files")
    row = w.create("../visible name only")
    with pytest.raises(ProjectError):
        w.scope(row["project_id"], "..")
    w.scope(row["project_id"], "tasks").rmdir()
    with pytest.raises(ProjectError):
        w.scope(row["project_id"], "tasks")


def test_parallel(store):
    w = store.for_owner("a")
    row = w.create("初稿")

    def edit(name):
        try:
            return w.update(row["project_id"], name=name, expected=row["updated_at"])["name"]
        except ProjectError as exc:
            return str(exc)

    with ThreadPoolExecutor(2) as pool:
        result = list(pool.map(edit, ["一", "二"]))
    assert result.count("VERSION_STALE") == 1
    assert w.open(row["project_id"])["name"] in result


def test_http(tmp_path):
    root = tmp_path / "data"
    url = "/api/projects"

    def client(user):
        return TestClient(local_app(root, user), base_url="http://127.0.0.1")

    with client("a") as c:
        assert c.post(url, json={"owner": "b", "name": "x"}).status_code == 422
        assert c.post(url, json={"name": " "}).status_code == 422
        a, b = [c.post(url, json={"name": "住宅"}).json() for _ in range(2)]
        assert len(c.get(url).json()) == 2
        path = url + "/" + a["project_id"]
        change = {"expected": a["updated_at"], "name": "庭院"}
        saved = c.patch(path, json=change).json()
        assert saved["name"] == "庭院"
        assert c.patch(path, json=change).status_code == 409
    with client("b") as c:
        assert c.get(path).status_code == 404
        assert c.patch(path, json=change).status_code == 404
        assert c.get(url).json() == []
    with client("a") as c:
        assert c.get(path).json() == saved
        assert c.get(url + "/" + b["project_id"]).json() == b
        archived = c.patch(path, json={"expected": saved["updated_at"], "archive": True}).json()
        assert archived["status"] == "archived"
        assert c.patch(path, json={"expected": archived["updated_at"], "name": "再次改名"}).status_code == 409


def test_local_root(tmp_path):
    with pytest.raises(ProjectError):
        Projects("relative")
    source = tmp_path / "original.db"
    source.write_bytes(b"test")
    (tmp_path / "archflow.db").hardlink_to(source)
    with pytest.raises(ProjectError, match="INVALID_DATABASE"):
        Projects(tmp_path)
    assert source.read_bytes() == b"test"


def test_failed_transaction(store):
    w = store.for_owner("a")
    with store.engine.begin() as conn:
        conn.exec_driver_sql("CREATE TRIGGER reject BEFORE INSERT ON projects "
                             "BEGIN SELECT RAISE(ABORT, 'deny'); END")
    with pytest.raises(sa.exc.IntegrityError):
        w.create("住宅")
    assert not w.list()
    assert not list(store.root.glob("prj_*"))
