from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from packages.A.R16b.projects import ProjectError, Projects


def test_concurrent_wal_readers(tmp_path):
    store = Projects(tmp_path)
    store.migrate()
    ws = store.for_owner("local")
    expected = [ws.create("共享只读")]
    ready = Barrier(8)

    def reader(_):
        ready.wait(timeout=15)
        for _ in range(50):
            assert ws.list() == expected

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(reader, range(8)))


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_log_links_on_reconnect(tmp_path, suffix):
    store = Projects(tmp_path)
    store.migrate()
    log = tmp_path / ("archflow.db" + suffix)
    original = tmp_path / "original"
    original.write_bytes(b"keep")
    log.hardlink_to(original)
    with pytest.raises(ProjectError, match="INVALID_DATABASE"):
        store.for_owner("local").list()
    assert original.read_bytes() == b"keep"


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_disappearing_log_has_zero_links(tmp_path, suffix, monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    import stat
    store = Projects(tmp_path)
    store.migrate()
    real = Path.lstat
    observed = []

    def sample(path):
        if path == tmp_path / ("archflow.db" + suffix):
            observed.append(path)
            return SimpleNamespace(st_mode=stat.S_IFREG, st_nlink=0)
        return real(path)

    monkeypatch.setattr(Path, "lstat", sample)
    assert store.for_owner("local").list() == []
    assert len(observed) == 1


def test_invalid_log_directory(tmp_path):
    (tmp_path / "archflow.db-shm").mkdir()
    with pytest.raises(ProjectError, match="INVALID_DATABASE"):
        Projects(tmp_path)


def test_invalid_log_symlink(tmp_path, monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    import stat
    link = tmp_path / "archflow.db-wal"
    try:
        link.symlink_to(tmp_path / "missing")
    except OSError:
        # Windows 无创建权限时仅模拟 lstat 结果，不改开发者模式。
        real = Path.lstat
        monkeypatch.setattr(Path, "lstat", lambda path: SimpleNamespace(
            st_mode=stat.S_IFLNK, st_nlink=1) if path == link else real(path))
    with pytest.raises(ProjectError, match="INVALID_DATABASE"):
        Projects(tmp_path)
