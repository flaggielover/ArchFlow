import pytest

from packages.A.R16b.projects import Projects, ProjectError


@pytest.mark.parametrize("empty", [True, False])
def test_missing_database(tmp_path, empty):
    store = Projects(tmp_path)
    store.migrate()
    workspace = store.for_owner("local")
    row = workspace.create("保留")
    db = tmp_path / "archflow.db"
    backup = db.rename(tmp_path / "backup")
    if empty:
        db.touch()
    for action in (workspace.list, lambda: Projects(tmp_path), store.migrate):
        with pytest.raises(ProjectError, match="DATABASE_RECOVERY_REQUIRED"):
            action()
    assert db.exists() == empty
    backup.replace(db)
    assert workspace.list() == [row]


def test_bad_migrations(tmp_path):
    with pytest.raises(ProjectError, match="INVALID_MIGRATION_PATH"):
        Projects(tmp_path).migrate(extensions=["relative"])
