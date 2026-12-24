"""R05a 自测。全部是自制数值和自制 PNG，没有运行 Rhino 或 SketchUp。"""
import copy
from hashlib import sha256
import importlib.util
from io import BytesIO
import json

import cv2
import numpy as np
from PIL import Image, ImageDraw
import pytest

from packages.B.R04a import common, control, fixtures as fx
from packages.B.R05a import edge

SIZE = (1601, 1201)
CROP = {"x": 13, "y": 7, "width": 1571, "height": 1180}  # letterbox.csv 的 N1，内容占归一图 y 127 到 895
TARGET = {"width": 1024, "height": 1024}
IDS = {"control_id": "ctl_cannyone0001", "asset_id": "ast_edgeone0001", "created_at": "2026-12-24T05:00:00Z"}
BOX = (300, 250, 1100, 900)  # 自制矩形在原图中的左、上、右、下


def prepared(image=None, ids=fx.IDS, asset_id="ast_rhinoone0001"):
    """用 R04a 归一一张自制图，返回条件图所需的四项输入。"""
    if image is None:
        image = Image.new("RGB", SIZE, (200, 200, 200))
        pen = ImageDraw.Draw(image)
        pen.rectangle((BOX[0], BOX[1], BOX[2] - 1, BOX[3] - 1), fill=(60, 60, 60))
        pen.rectangle((500, 400, 699, 599), fill=(85, 85, 85))  # 弱边，只有低阈值能检出
    raw = fx.png(image)
    asset = {**fx.archived(raw, SIZE), "asset_id": asset_id}
    row = next(r for r in fx.table("cameras.csv") if r["case"] == "RH-P")
    camera = {"unit": "mm", **{k: [float(row[f"{f}_{a}"]) for a in "xyz"] for k, f in (("position", "pos"), ("target", "target"), ("up", "up"))},
              "vertical_fov_deg": float(row["vertical_fov_deg"]), "parallel_height": None}
    view = {"host": {"kind": "rhino", "version": None, "exporter": None, "view_name": "南侧人视", "source_model_sha256": None,
                     "export_batch": "EXP-1"}, "view_type": "perspective", "projection": "perspective", "camera": camera,
            "variant_id": None, "image_size": dict(zip(("width", "height"), SIZE)), "unknown": []}
    r = common.adapt(asset, raw, view, fx.registered(raw), fx.anchors("RH-P"), ids, TARGET, CROP)
    assert r["source_view"]["verification"]["status"] == "verified", r["errors"] + r["pending"]
    return {"view": r["source_view"], "original": asset, "normalized": r["normalized_asset"], "normalized_png": r["normalized_png"]}


@pytest.fixture(scope="module")
def base():
    return prepared()


def run(inputs, canny=None, ids=IDS):
    return edge.extract(**inputs, canny={**edge.PX_CANNY, **(canny or {})}, ids=ids)


def codes(result):
    return [(e["code"], e["field"]) for e in (result if isinstance(result, list) else result["errors"])]


def array(png):
    return np.asarray(Image.open(BytesIO(png)))


def contract_errors(inputs, result):
    """连同示例项目交给冻结的 IF 检查器。"""
    records = json.loads((fx.CONTRACTS / "examples" / "valid.json").read_text("utf8"))["records"]
    spec = importlib.util.spec_from_file_location("archflow_contract_check", fx.CONTRACTS / "check.py")
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    rows = [r for r in records if r["contract"] == "project"]
    return check.validate(rows + [inputs["original"], inputs["normalized"], inputs["view"], result["control_asset"], result["control"]],
                          IDS["created_at"])


# ---- 产物 ----

def test_records_follow_the_contract(base):
    r = run(base)
    assert r["errors"] == [] and r["pending"] == [] and contract_errors(base, r) == []
    assert r["control"]["kind"] == "canny" and r["control"]["canny"] == edge.PX_CANNY and r["control"]["depth"] is None
    assert r["control"]["input_asset_id"] == base["normalized"]["asset_id"]
    assert r["control_asset"]["pixel_size"] == TARGET and r["control_asset"]["rights"] == base["normalized"]["rights"]
    assert r["control_asset"]["sha256"] == sha256(r["control_png"]).hexdigest()
    assert Image.open(BytesIO(r["control_png"])).mode == "L" and set(np.unique(array(r["control_png"]))) == {0, 255}


def test_edges_sit_on_the_drawn_lines(base):
    edges = array(run(base)["control_png"]) > 0
    n = base["view"]["normalization"]
    (left, top), (right, bottom) = common.forward(n, BOX[:2]), common.forward(n, BOX[2:])
    ys, xs = np.nonzero(edges)
    centre = xs + .5, ys + .5
    # 每个边缘像素都贴着某条已知边线，四条边线都检出
    distance = np.min([abs(centre[0] - left), abs(centre[0] - right), abs(centre[1] - top), abs(centre[1] - bottom)], axis=0)
    assert distance.max() <= 1.5
    for found, line in ((xs.min(), left), (xs.max() + 1, right), (ys.min(), top), (ys.max() + 1, bottom)):
        assert abs(found - line) <= 1.5


def test_padding_gives_no_edges_and_is_masked(base):
    flat = prepared(Image.new("RGB", SIZE, (90, 90, 90)))
    r = run(flat)
    assert not array(r["control_png"]).any()
    # 对照：连留边一起算就会出现假边
    assert cv2.Canny(cv2.cvtColor(array(flat["normalized_png"]), cv2.COLOR_RGB2GRAY), 100, 200).any()
    mask = array(r["mask_png"])
    assert (mask[127:896] == 255).all() and not mask[:127].any() and not mask[896:].any()


def test_input_files_are_untouched(base):
    before = copy.deepcopy(base)
    run(base)
    assert base == before


# ---- 阈值重算 ----

def test_thresholds_change_the_result_and_can_be_recomputed(base):
    strict, loose = run(base), run(base, {"low_threshold": 20, "high_threshold": 60})
    a, b = (array(r["control_png"]) > 0 for r in (strict, loose))
    assert b.sum() > a.sum() and (b | a == b).all()  # 降低阈值只增不减，弱边这时才出现
    x, y = (round(v) for v in common.forward(base["view"]["normalization"], (500, 500)))
    assert b[y, x - 3:x + 3].any() and not a[y, x - 3:x + 3].any()
    assert strict["control_asset"]["origin"]["params_sha256"] != loose["control_asset"]["origin"]["params_sha256"]
    for r in (strict, loose):
        assert edge.recheck(r["control"], r["control_asset"], r["control_png"], **base) == []


@pytest.mark.parametrize("change", [{"aperture": 5}, {"aperture": 7}, {"l2_gradient": True}, {"low_threshold": 0, "high_threshold": 0.5}])
def test_other_settings_recompute(base, change):
    r = run(base, change)
    assert edge.recheck(r["control"], r["control_asset"], r["control_png"], **base) == [] and contract_errors(base, r) == []


def test_recompute_ignores_png_compression(base):
    r = run(base)
    data = BytesIO()
    Image.open(BytesIO(r["control_png"])).save(data, "PNG", compress_level=0)
    png = data.getvalue()
    asset = {**r["control_asset"], "sha256": sha256(png).hexdigest(), "byte_length": len(png)}
    assert png != r["control_png"] and edge.recheck(r["control"], asset, png, **base) == []


def test_recompute_finds_wrong_threshold_and_changed_pixels(base):
    r, loose = run(base), run(base, {"low_threshold": 20, "high_threshold": 60})
    lied = {**r["control"], "canny": loose["control"]["canny"]}
    assert ("CONTROL_MISMATCH", "/png") in codes(edge.recheck(lied, r["control_asset"], r["control_png"], **base))
    dirty = array(r["control_png"]).copy()
    dirty[500, 500] ^= 255
    png = control.encode(dirty)
    asset = {**r["control_asset"], "sha256": sha256(png).hexdigest(), "byte_length": len(png)}
    assert codes(edge.recheck(r["control"], asset, png, **base)) == [("CONTROL_MISMATCH", "/png")]
    assert codes(edge.recheck(r["control"], r["control_asset"], png, **base))[0] == ("DIGEST_MISMATCH", "/png")
    assert codes(edge.recheck(r["control"], r["control_asset"], r["control_png"][:50], **base))[-1] == ("ASSET_CORRUPT", "/raw")


@pytest.mark.parametrize("change,code,field", [
    ({"low_threshold": 200}, "PARAMETER_INVALID", "low_threshold"),
    ({"low_threshold": 300}, "PARAMETER_INVALID", "low_threshold"),
    ({"low_threshold": -1}, "FIELD_OUT_OF_RANGE", "low_threshold"),
    ({"high_threshold": float("nan")}, "FIELD_OUT_OF_RANGE", "high_threshold"),
    ({"high_threshold": 40000}, "FIELD_OUT_OF_RANGE", "high_threshold"),
    ({"low_threshold": None}, "FIELD_OUT_OF_RANGE", "low_threshold"),
    ({"aperture": 4}, "PARAMETER_INVALID", "aperture"),
    ({"l2_gradient": 1}, "SCHEMA_INVALID", "l2_gradient"),
])
def test_bad_settings_are_refused(base, change, code, field):
    r = run(base, change)
    assert codes(r) == [(code, f"/canny/{field}")] and r["control"] is None and r["control_png"] is None


# ---- 错配 ----

@pytest.fixture(scope="module")
def other():
    """同项目的另一张视图，像素不同。"""
    image = Image.new("RGB", SIZE, "white")
    ImageDraw.Draw(image).ellipse((400, 300, 900, 800), fill="black")
    return prepared(image, {**fx.IDS, "source_view_id": "viw_viewtwo0001", "normalized_asset_id": "ast_normrhinotwo0001"}, "ast_rhinotwo0001")


@pytest.mark.parametrize("keys,expected", [
    (("normalized", "normalized_png"), ("CONTROL_MISMATCH", "/normalized/asset_id")),
    (("original",), ("CONTROL_MISMATCH", "/original/asset_id")),
    (("view",), ("CONTROL_MISMATCH", "/original/asset_id")),
    (("normalized_png",), ("DIGEST_MISMATCH", "/raw")),
])
def test_mixed_views_are_refused(base, other, keys, expected):
    r = run({**base, **{k: other[k] for k in keys}})
    assert codes(r) == [expected] and r["control"] is None


def test_control_of_another_view_fails_recheck(base, other):
    r = run(base)
    found = codes(edge.recheck(r["control"], r["control_asset"], r["control_png"], **other))
    assert ("CONTROL_MISMATCH", "/control/source_view_id") in found and ("CONTROL_MISMATCH", "/png") in found


@pytest.mark.parametrize("status", ["pending", "rejected"])
def test_unverified_view_is_refused(base, status):
    view = copy.deepcopy(base["view"])
    view["verification"].update(status=status, reason="相机未知")
    assert codes(run({**base, "view": view})) == [("STATE_INCONSISTENT", "/view/verification/status")]


@pytest.mark.parametrize("path,value,expected", [
    (("normalization", "offset", "y"), 128, ("TRANSFORM_INVALID", "/view/normalization")),
    (("normalization", "scaled_size", "height"), 768, ("TRANSFORM_INVALID", "/view/normalization")),
    (("normalization", "crop", "x"), 40, ("TRANSFORM_INVALID", "/view/normalization")),  # 裁切越出原图
    (("verification", "registered_sha256"), "0" * 64, ("DIGEST_MISMATCH", "/original/sha256")),
    (("project_id",), "prj_other0001", ("PROJECT_MISMATCH", "/original/project_id")),
])
def test_tampered_view_is_refused(base, path, value, expected):
    view = copy.deepcopy(base["view"])
    at = view
    for k in path[:-1]:
        at = at[k]
    at[path[-1]] = value
    assert codes(run({**base, "view": view})) == [expected]


def replaced(base, image):
    """换掉归一图文件并同步改记录，只留下内容问题。"""
    png = fx.png(image)
    return {**base, "normalized_png": png, "normalized": {**base["normalized"], "sha256": sha256(png).hexdigest(), "byte_length": len(png)}}


def test_normalized_file_must_match_its_geometry(base):
    image = Image.open(BytesIO(base["normalized_png"]))
    shifted = Image.new("RGB", image.size, "white")
    shifted.paste(image, (0, 1))
    assert codes(run(replaced(base, shifted))) == [("TRANSFORM_INVALID", "/normalized")]
    assert codes(run(replaced(base, image.resize((512, 512))))) == [("CONTROL_MISMATCH", "/normalized")]
    assert codes(run(replaced(base, image.convert("L")))) == [("CONTROL_MISMATCH", "/normalized")]


@pytest.mark.parametrize("which", ["original", "normalized"])
def test_revoked_rights_stop_new_controls_but_not_old_checks(base, which):
    old = run(base)
    asset = {**base[which], "rights": {**base[which]["rights"], "revoked_at": "2026-12-24T06:00:00Z"}}
    inputs = {**base, which: asset}
    assert codes(run(inputs, ids={**IDS, "created_at": "2026-12-24T06:00:00Z"})) == [("AUTH_DENIED", "/asset/rights")]
    assert edge.recheck(old["control"], old["control_asset"], old["control_png"], **inputs) == []


# ---- 叠显 ----

def test_overlay_marks_exactly_the_edge_pixels(base):
    r = run(base)
    out, edges = array(edge.overlay(base["normalized_png"], r["control_png"])), array(r["control_png"]) > 0
    assert out.shape == (1024, 1024, 3)
    assert ((out == (255, 0, 0)).all(axis=2) == edges).all()
    with pytest.raises(common.Refused):
        edge.overlay(base["normalized_png"], fx.png(Image.new("L", (512, 512))))
