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
