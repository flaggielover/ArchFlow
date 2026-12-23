from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
from pathlib import Path

from PIL import Image
import pytest

from packages.A.R16b.projects import Projects, ProjectError
from packages.A.R16c.archive import Archive, MIGRATIONS as FILES
from packages.A.R16e.jobs import Jobs, failure, MIGRATIONS


@pytest.fixture
def jobs(tmp_path):
    store = Projects(tmp_path)
    store.migrate(extensions=[FILES])
    ex = [FILES, MIGRATIONS]
    store.migrate(extensions=ex)
    store.migrate(extensions=ex, rollback=True, target="0002")
    store.migrate(extensions=ex)
    ws = store.for_owner("local")
    request = next(x for x in json.loads((Path(__file__).resolve().parents[3] /
                   "contracts/v1/examples/valid.json").read_text("utf8"))["records"]
                   if x["contract"] == "run")["request"]
    request.update(task="text_to_image", source_view_id=None, input_asset_id=None,
                   capability_id="cap_localtest01", brief=None, settings=[])
    return Jobs(ws), ws.create("一")["project_id"], request


def picture():
    data = BytesIO()
    Image.new("RGB", (5, 8)).save(data, "PNG")
    return data.getvalue()


def test_race(jobs):
    j, p, q = jobs
    with ThreadPoolExecutor(4) as pool:
        replies = list(pool.map(lambda _: j.submit(p, "once", q), range(4)))
    assert sum(first for _, first in replies) == 1
    rid = replies[0][0]["run"]["run_id"]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda n: j.receive(p, rid, 1, str(n), png=picture()), range(4)))
    item = j.read(p, rid)
    assert len(item["run"]["attempts"][0]["late_receipt_ids"]) == 3
    assert len(Archive(j.ws).list(p)) == 1
    assert Archive(j.ws).read(p, item["result"]["asset_id"])[1] == picture()
    assert j.submit(p, "once", q) == (item, False)
    with pytest.raises(ProjectError, match="IDEMPOTENCY_CONFLICT"):
        j.submit(p, "once", dict(q, capability_id="cap_changed01"))
    with pytest.raises(ProjectError, match="STATE_INCONSISTENT"):
        j.retry(p, rid, 1)


def test_late(jobs):
    j, p, q = jobs
    rid = j.submit(p, "key", q)[0]["run"]["run_id"]
    j.receive(p, rid, 1, "fail", error=failure())
    j.retry(p, rid, 1)
    with pytest.raises(ProjectError, match="DUPLICATE_RECEIPT"):
        j.receive(p, rid, 2, "fail", png=picture())
    j.receive(p, rid, 1, "old", png=picture())
    winner = j.receive(p, rid, 2, "ok", png=picture())
    for _ in range(2):
        j.receive(p, rid, 2, "ok", png=picture())
    other = j.ws.create("二")["project_id"]
    j = Jobs(Projects(j.ws.store.root).for_owner("local"))
    item = j.read(p, rid)
    assert item["result"] == winner["result"]
    run = item["run"]
    assert run["effective_attempt_no"] == 2
    assert run["attempts"][0]["error"]["code"] == "TIMEOUT"
    assert [a["late_receipt_ids"] for a in run["attempts"]] == [["old"], ["ok"]]
    with pytest.raises(ProjectError, match="REF_MISSING"):
        j.read(other, rid)
    assert not j.list(other)
    assert j.submit(other, "key", q)[1]
