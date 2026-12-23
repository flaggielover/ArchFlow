import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from packages.A.R16b import projects, routes


def test_clock(tmp_path, monkeypatch):
    store = projects.Projects(tmp_path)
    store.migrate()
    owner = store.for_owner("local")
    row = owner.create("原名")
    monkeypatch.setattr(projects, "timestamp", lambda: "2000-01-01T00:00:00.000000Z")
    newer = owner.update(row["project_id"], name="换名", expected=row["updated_at"])
    assert newer["updated_at"] > row["updated_at"]
    with pytest.raises(projects.ProjectError, match="VERSION_STALE"):
        owner.update(row["project_id"], name="迟到", expected=row["updated_at"])


def test_host(tmp_path):
    client = TestClient(routes.local_app(tmp_path, "local"), base_url="http://127.0.0.1")
    assert client.post("/api/projects", headers={"host": "remote.invalid"},
                       json={"name": "阻止写入"}).status_code == 400
    assert client.get("/api/projects").json() == []
    row = client.post("/api/projects", json={"name": "一"}).json()
    folder = tmp_path / row["project_id"]
    folder.rename(tmp_path / "detached")
    assert client.get("/api/projects/" + row["project_id"]).json() == {"detail": "INVALID_DIRECTORY"}


def test_rollback_during_ddl(tmp_path):
    store = projects.Projects(tmp_path)

    def interrupt(conn, cursor, statement, *args):
        if statement.lstrip().startswith("INSERT INTO alembic_version"):
            raise RuntimeError("中断迁移")

    sa.event.listen(store.engine, "before_cursor_execute", interrupt)
    with pytest.raises(RuntimeError, match="中断迁移"):
        store.migrate()
    sa.event.remove(store.engine, "before_cursor_execute", interrupt)
    assert not sa.inspect(store.engine).has_table("projects")
    store.migrate()
    assert store.for_owner("local").list() == []


def test_log_hardlink(tmp_path):
    unrelated = tmp_path / "untouched"
    unrelated.write_bytes(b"data")
    (tmp_path / "archflow.db-wal").hardlink_to(unrelated)
    with pytest.raises(projects.ProjectError, match="INVALID_DATABASE"):
        projects.Projects(tmp_path)
    assert unrelated.read_bytes() == b"data"
