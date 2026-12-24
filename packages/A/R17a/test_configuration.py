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


@pytest.mark.parametrize("issue,expected", [
    ("pending", "APPROVAL_MISSING"), ("host", "HOST_MISSING"), ("project", "PROJECT_MISMATCH"),
    ("role", "TRANSFORM_INVALID"), ("parent", "TRANSFORM_INVALID"), ("exif", "TRANSFORM_INVALID"),
    ("aspect", "TRANSFORM_INVALID"), ("points", "TRANSFORM_INVALID")
])
def test_independent_guards(sample, issue, expected):
    c, p, b, view = sample
    if issue == "pending":
        view["verification"].update(status="pending", reason="待核验")
    elif issue == "host":
        view["host"]["kind"] = "other"
    elif issue == "project":
        view["project_id"] = "prj_other0001"
    elif issue == "aspect":
        # 仅改变纵向缩放，定位点仍精确匹配，目标边界仍合法。
        norm = view["normalization"]
        norm["scaled_size"]["height"] = 300
        for a in view["anchors"]:
            a["normalized"][1] = a["source"][1] * 300 / 1200 + norm["offset"]["y"]
    elif issue == "points":
        view["anchors"][3] = dict(view["anchors"][2], label="重复点")
    else:
        aid = view["normalization"]["asset_id"]
        with c.archive.ws.store.engine.begin() as db:
            raw = db.exec_driver_sql("SELECT record FROM assets WHERE asset_id=?", (aid,)).scalar()
            row = json.loads(raw)
            if issue == "role":
                row["role"] = "thumbnail"
            elif issue == "parent":
                row["origin"]["parent_asset_id"] = "ast_other0001"
            else:
                row["exif_orientation"] = 6
            db.exec_driver_sql("UPDATE assets SET record=? WHERE asset_id=?", (json.dumps(row), aid))
    with pytest.raises(ProjectError, match=expected):
        c.save(p, b, 1, LINE, {}, view["source_view_id"])


def test_recheck_registry(sample):
    c, p, b, view = sample
    key = c.save(p, b, 1, LINE, {}, view["source_view_id"])
    view["camera"]["vertical_fov_deg"] = 50
    with pytest.raises(ProjectError, match="VERSION_STALE"):
        c.load(p, key)
    view["verification"].update(status="pending", reason="复核")
    with pytest.raises(ProjectError, match="APPROVAL_MISSING"):
        c.load(p, key)


def test_history_does_not_enable_reuse(sample, monkeypatch):
    from packages.A.R17a import configuration
    c, p, b, _ = sample
    key = c.save(p, b, 1, LINE, {})
    snapshot = c.history(p, key)
    assert not snapshot["executable"] and "reference" not in snapshot
    monkeypatch.setattr(configuration, "profile", lambda cid: profile(BLOCK))
    with pytest.raises(ProjectError, match="VERSION_STALE"):
        c.load(p, key)
    assert c.history(p, key) == snapshot
    ws = c.archive.ws
    ws.update(p, expected=ws.open(p)["updated_at"], archive=True)
    assert c.history(p, key) == snapshot
    with pytest.raises(ProjectError, match="PROJECT_ARCHIVED"):
        c.load(p, key)


def test_invalid_keys(sample):
    c, p, b, v = sample
    for version, opts in [(2**70, {}), (1, {"": 3}), (1, [])]:
        with pytest.raises(ProjectError, match="PARAMETER_INVALID"):
            c.save(p, b, version, LINE, opts)
    v["camera"]["position"][0] = float("nan")
    with pytest.raises((ProjectError, InvalidBrief)):
        c.save(p, b, 1, LINE, {}, v["source_view_id"])


def test_copied_history_rejected(sample):
    from shutil import copyfile

    c, pid, bid, _ = sample
    ws = c.archive.ws
    key = c.save(pid, bid, 1, LINE, {})
    other = ws.create("另一项目")["project_id"]
    name = key + ".json"
    copyfile(ws.scope(pid, "tasks") / name, ws.scope(other, "tasks") / name)
    with pytest.raises(ProjectError, match="PROJECT_MISMATCH"):
        c.history(other, key)


def test_rotated_original_matches_oriented_crop(sample):
    c, pid, bid, view = sample
    raw = BytesIO()
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (1200, 1600), "black").save(raw, "PNG", exif=exif)
    image = c.archive.add(pid, raw.getvalue(), "rotate.png", "自制", "local")
    assert image["exif_orientation"] == 6
    view["asset_id"] = image["asset_id"]
    view["verification"]["registered_sha256"] = image["sha256"]
    norm = view["normalization"]
    assert norm["crop"]["width"] == 1600 and norm["crop"]["height"] == 1200
    with c.archive.ws.store.engine.begin() as db:
        record = db.exec_driver_sql("SELECT record FROM assets WHERE asset_id=?",
                                    (norm["asset_id"],)).scalar()
        derived = json.loads(record)
        derived["origin"]["parent_asset_id"] = image["asset_id"]
        db.exec_driver_sql("UPDATE assets SET record=? WHERE asset_id=?",
                           (json.dumps(derived), norm["asset_id"]))
    key = c.save(pid, bid, 1, LINE, {}, view["source_view_id"])
    assert c.load(pid, key)["reference"]["orientation"] == 6
    assert c.archive.read(pid, image["asset_id"])[1] == raw.getvalue()
