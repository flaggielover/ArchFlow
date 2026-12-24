"""R04b 自测。全部是自制数值和自制 PNG，没有运行 SketchUp。共用部分的测试在 R04a。"""
from io import BytesIO

from PIL import Image
import pytest

from packages.B.R04a import common, fixtures as fx
from packages.B.R04b import sketchup

SIZE = (1599, 901)
TARGET = {"width": 1024, "height": 1024}  # letterbox.csv 的 N2
HOST = {r["case"]: r for r in fx.table("host-camera.csv")}


def description(view="SU-P"):
    wide = {"width": SIZE[0], "height": SIZE[1]}
    d = {"sketchup_version": None, "exporter": None, "scene_name": "南侧人视", "view_type": None, "source_model_sha256": None,
         "export_batch": "EXP-1", "image_size": wide, "viewport_size": wide, "is_2d": False, "aspect_ratio": 0.0,
         "eye": [465, -386, 588], "target": [225, 190, 120], "up": [0, 0, 1]}
    if view == "SU-P":
        return {**d, "perspective": True, "fov": float(HOST["H3"]["native_value"]), "fov_is_height": True, "height": None}
    return {**d, "perspective": False, "fov": None, "fov_is_height": None, "height": 640}


def run(view="SU-P", change=None, move=lambda x, y: (x, y)):
    anchors = [{**a, "source": list(move(*a["source"]))} for a in fx.anchors(view)]
    raw = fx.png(fx.drawing(SIZE, [a["source"] for a in anchors]))
    asset = fx.archived(raw, SIZE)
    return sketchup.adapt(asset, raw, {**description(view), **(change or {})}, fx.registered(raw), anchors, fx.IDS, TARGET), asset


def status(result):
    return result["source_view"]["verification"]["status"]


@pytest.mark.parametrize("view,projection,used,empty", [
    ("SU-P", "perspective", "vertical_fov_deg", "parallel_height"),
    ("SU-O", "orthographic", "parallel_height", "vertical_fov_deg"),
])
def test_each_projection_keeps_its_type(view, projection, used, empty):
    r, asset = run(view)
    v = r["source_view"]
    assert status(r) == "verified" and v["projection"] == projection
    assert v["camera"]["unit"] == "in" and v["camera"][used] is not None and v["camera"][empty] is None
    assert v["variant_id"] is None and v["view_type"] == "unknown"
    assert fx.contract_errors(asset, r) == []


@pytest.mark.parametrize("view", ["SU-P", "SU-O"])
def test_projection_and_pixels_match_vectors(view):
    r, _ = run(view)
    v, out = r["source_view"], Image.open(BytesIO(r["normalized_png"]))
    image = fx.drawing(SIZE, [a["source"] for a in v["anchors"]])
    rows = [x for x in fx.table("projection.csv") if x["view"] == view]
    assert len(rows) == len(v["anchors"]) == 4
    for a, row in zip(v["anchors"], rows):
        world = [float(row[k]) for k in ("wx", "wy", "wz")]
        assert common.project(v["camera"], dict(zip(("width", "height"), SIZE)), world) == pytest.approx(a["source"], abs=1e-6)
        assert a["normalized"] == pytest.approx([float(row["normalized_x"]), float(row["normalized_y"])], abs=1e-6)
        before = fx.centre(image, a["source"])
        assert fx.centre(out, a["normalized"]) == pytest.approx(common.forward(v["normalization"], before), abs=0.05)


def test_horizontal_fov_is_converted():
    row = HOST["H4"]
    r, _ = run(change={"fov": float(row["native_value"]), "fov_is_height": False})
    assert r["source_view"]["camera"]["vertical_fov_deg"] == pytest.approx(float(row["expected"]), abs=1e-6)
    assert status(r) == "verified"


def test_wrong_fov_direction_is_caught_by_anchors():
    r, _ = run(change={"fov_is_height": False})
    assert status(r) == "rejected" and {e["code"] for e in r["errors"]} == {"TRANSFORM_INVALID"}


@pytest.mark.parametrize("view", ["SU-P", "SU-O"])
def test_mirror_is_rejected(view):
    assert status(run(view, move=lambda x, y: (SIZE[0] - x, y))[0]) == "rejected"


@pytest.mark.parametrize("view,projection", [("SU-P", "perspective"), ("SU-O", "orthographic")])
@pytest.mark.parametrize("change", [
    {"eye": None}, {"up": None}, {"is_2d": None}, {"is_2d": True}, {"aspect_ratio": None}, {"viewport_size": None},
    {"aspect_ratio": 4 / 3},  # 固定长宽比，导出图有遮幅
    {"viewport_size": {"width": 1200, "height": 901}},
])
def test_unknown_fields_stay_null_and_type_is_kept(view, projection, change):
    r, asset = run(view, change)
    v = r["source_view"]
    assert v["camera"] is None and v["projection"] == projection and status(r) == "pending"
    assert "相机未知" in v["verification"]["reason"]
    assert fx.contract_errors(asset, r) == []


@pytest.mark.parametrize("view,change", [("SU-P", {"fov": None}), ("SU-P", {"fov_is_height": None}), ("SU-O", {"height": None})])
def test_missing_view_size_is_not_guessed(view, change):
    r, _ = run(view, change)
    assert r["source_view"]["camera"] is None and status(r) == "pending"


def test_unknown_projection():
    r, asset = run(change={"perspective": None})
    assert r["source_view"]["projection"] == "unknown" and r["source_view"]["camera"] is None
    assert status(r) == "pending" and fx.contract_errors(asset, r) == []


def test_fixed_ratio_equal_to_image_is_accepted():
    r, _ = run(change={"aspect_ratio": SIZE[0] / SIZE[1], "viewport_size": {"width": 1200, "height": 901}})
    assert status(r) == "verified"


@pytest.mark.parametrize("view,change,field", [
    ("SU-P", {"height": 640}, "height"),
    ("SU-O", {"fov": 45}, "fov"),
    ("SU-P", {"fov": 180}, "fov"),
    ("SU-O", {"height": 0}, "height"),
    ("SU-P", {"target": [465, -386, 588]}, "target"),
    ("SU-P", {"aspect_ratio": -1}, "aspect_ratio"),
    ("SU-P", {"perspective": 1}, "perspective"),
    ("SU-P", {"eye": [1, 2]}, "eye"),
])
def test_contradicting_fields_are_refused(view, change, field):
    r, _ = run(view, change)
    assert r["source_view"] is None and r["errors"][0]["field"] == f"/view/{field}"


def test_missing_key_is_not_treated_as_null():
    d = description()
    del d["is_2d"]
    assert sketchup.adapt({}, b"", d, None, [], fx.IDS, TARGET)["errors"][0]["code"] == "SCHEMA_INVALID"
