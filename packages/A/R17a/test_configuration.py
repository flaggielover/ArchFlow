from io import BytesIO
import json
from pathlib import Path

from PIL import Image
import pytest

from packages.A.R02b.compiler import InvalidBrief
from packages.A.R16b.projects import Projects, ProjectError
from packages.A.R16c.archive import Archive, MIGRATIONS as FILES
from packages.A.R16e.jobs import MIGRATIONS as RUNS
from packages.A.R16f.adapters import LINE, BLOCK, profile
from packages.A.R16g.templates import Templates, MIGRATIONS
from packages.A.R16g.test_templates import FIELDS
from packages.A.R17a.configuration import Configurations


@pytest.fixture
def sample(tmp_path):
    db = Projects(tmp_path)
    db.migrate(extensions=[FILES, RUNS, MIGRATIONS])
    ws = db.for_owner("local")
    pid = ws.create("住宅")["project_id"]
    book = Templates(ws, [profile(LINE), profile(BLOCK)])
    bid = book.save(pid, FIELDS)["brief"]["design_brief_id"]
    archive = Archive(ws)
    buf = BytesIO()
    Image.new("RGB", (1600, 1200)).save(buf, "PNG")
    original = archive.add(pid, buf.getvalue(), "test.png", "自制", "local")
    example = Path(__file__).resolve().parents[3] / "contracts/v1/examples/valid.json"
    view = next(r for r in json.loads(example.read_text("utf8"))["records"]
                if r["contract"] == "source_view")
    view.update(project_id=pid, asset_id=original["asset_id"], variant_id=None)
    buf = BytesIO()
    Image.new("RGB", (512, 512)).save(buf, "PNG")
    norm = archive.add(pid, buf.getvalue(), "small.png", "测试衍生夹具", "local")
    norm.update(role="normalized", origin=dict(type="derived", parent_asset_id=original["asset_id"],
                tool=dict(name="fixture", version="1"), params_sha256="a" * 64))
    with db.engine.begin() as conn:
        conn.exec_driver_sql("UPDATE assets SET record=? WHERE asset_id=?",
                             (json.dumps(norm), norm["asset_id"]))
    view["normalization"]["asset_id"] = norm["asset_id"]
    view["verification"]["registered_sha256"] = original["sha256"]
    return Configurations(archive, book, lambda p, v: view), pid, bid, view


def test_replay(sample):
    c, p, b, v = sample
    key = c.save(p, b, 1, LINE, {"seed": 13})
    assert key == c.save(p, b, 1, LINE, {"seed": 13})
    c.templates.save(p, dict(FIELDS, style="素描"), b, 1)
    req = c.load(p, key)["request"]
    assert "写实" in req["prompt"]["positive"]
    assert [s["source"] for s in req["settings"]] == ["default", "explicit"]
    with pytest.raises(InvalidBrief):
        c.save(p, b, 1, BLOCK, {"seed": 13})
    with pytest.raises(InvalidBrief):
        c.save(p, b, 1, LINE, {"width": 1})
    with pytest.raises(ProjectError, match="REF_MISSING"):
        c.load(c.archive.ws.create("其他")["project_id"], key)
    (c.archive.ws.scope(p, "tasks") / (key + ".json")).write_bytes(b"{}")
    with pytest.raises(ProjectError, match="DIGEST_MISMATCH"):
        c.load(p, key)


@pytest.mark.parametrize("host", ["rhino", "sketchup"])
def test_reference(sample, host):
    c, p, b, v = sample
    v["host"]["kind"] = host
    key = c.save(p, b, 1, LINE, {}, v["source_view_id"])
    item = c.load(p, key)
    assert not item["reference"]["executable"] and item["request"]["input_asset_id"] is None
    c.archive.revoke(p, v["asset_id"])
    with pytest.raises(ProjectError, match="AUTH_DENIED"):
        c.load(p, key)


@pytest.mark.parametrize("issue", ["camera", "projection", "digest", "project", "missing", "anchor", "offset"])
def test_reject(sample, issue):
    c, p, b, v = sample
    if issue == "camera":
        v["camera"]["position"] = v["camera"]["target"]
    if issue == "projection":
        v["projection"] = "orthographic"
    if issue == "digest":
        v["verification"]["registered_sha256"] = "f" * 64
    if issue == "project":
        v["project_id"] = "prj_other0001"
    if issue == "anchor":
        v["anchors"][0]["normalized"][0] += 10
    if issue == "offset":
        v["normalization"]["offset"]["y"] = 200
    if issue == "missing":
        c.registry = None
    with pytest.raises((InvalidBrief, ProjectError)):
        c.save(p, b, 1, LINE, {}, v["source_view_id"])
