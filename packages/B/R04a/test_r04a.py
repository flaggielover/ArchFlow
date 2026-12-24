"""R04a 与共用核验的自测。全部是自制数值和自制 PNG，没有运行 Rhino。"""
import copy
from hashlib import sha256
from io import BytesIO
import math

from PIL import Image
import pytest

from packages.B.R04a import common, fixtures as fx, rhino

SIZE = (1601, 1201)
TARGET = {"width": 1024, "height": 1024}
CROP = {"x": 13, "y": 7, "width": 1571, "height": 1180}  # letterbox.csv 的 N1


def description(view="RH-P"):
    top = 0.5 if view == "RH-P" else 9750.0
    side = top * SIZE[0] / SIZE[1]
    return {"rhino_version": None, "exporter": None, "view_name": "南侧人视", "view_type": "perspective" if view == "RH-P" else "axon",
            "source_model_sha256": None, "export_batch": "EXP-1", "variant_id": "var_house0v1",
            "image_size": {"width": SIZE[0], "height": SIZE[1]}, "projection": "perspective" if view == "RH-P" else "parallel",
            "model_unit": "Millimeters", "camera_location": [-8700, -14400, 13000], "camera_direction": [14400, 19200, -10000],
            "camera_up": [0, 0, 1], "frustum": {"left": -side, "right": side, "bottom": -top, "top": top, "near": 1.0},
            "half_vertical_angle": math.atan(0.5) if view == "RH-P" else None}


def run(view="RH-P", *, desc=None, anchors=None, image=None, orientation=None, registration="auto", asset=None,
        crop=CROP, target=TARGET, raw=None):
    anchors = fx.anchors(view) if anchors is None else anchors
    image = image or fx.drawing(SIZE, [a["source"] for a in fx.anchors(view)])
    raw = raw or fx.png(image, orientation)
    with Image.open(BytesIO(raw)) as im:
        row = {**fx.archived(raw, im.size, orientation), **(asset or {})}
    result = rhino.adapt(row, raw, {**description(view), **(desc or {})}, fx.registered(raw) if registration == "auto" else registration,
                         anchors, fx.IDS, target, crop)
    return result, row


def status(result):
    return result["source_view"]["verification"]["status"]


def codes(result):
    return [(e["code"], e["field"]) for e in result["errors"]]


def opened(result):
    return Image.open(BytesIO(result["normalized_png"]))


# ---- 共用：映射 ----

def test_fit_matches_vectors():
    for r in fx.table("letterbox.csv"):
        crop = {k: int(r[f"crop_{k[0]}"]) for k in ("x", "y", "width", "height")}
        n = common.fit(crop, {"width": int(r["target_w"]), "height": int(r["target_h"])})
        assert n["scaled_size"] == {"width": int(r["scaled_w"]), "height": int(r["scaled_h"])}, r["transform"]
        assert n["offset"] == {"x": int(r["offset_x"]), "y": int(r["offset_y"])}, r["transform"]


def test_points_match_vectors_both_ways():
    boxes = {}
    for r in fx.table("letterbox.csv"):
        crop = {k: int(r[f"crop_{k[0]}"]) for k in ("x", "y", "width", "height")}
        boxes[r["transform"]] = common.fit(crop, {"width": int(r["target_w"]), "height": int(r["target_h"])})
    for r in fx.table("letterbox-points.csv"):
        n = boxes[r["transform"]]
        source = float(r["source_x"]), float(r["source_y"])
        normal = float(r["normalized_x"]), float(r["normalized_y"])
        assert common.forward(n, source) == pytest.approx(normal, abs=1e-6)
        assert common.inverse(n, normal) == pytest.approx(source, abs=1e-6)
        assert common.inverse(n, common.forward(n, source)) == pytest.approx(source, abs=1e-9)
        # 裁切区四角的归一坐标只存 9 位小数，但都是整数，不受舍入影响
        assert (common.locate(n, normal) == "content") == (r["inside_crop"] == "1"), r


def test_locate_tells_content_padding_and_outside():
    n = common.fit(CROP, TARGET)  # 内容占 y 127 到 896
    assert common.locate(n, (500, 127)) == "content"
    assert common.locate(n, (500, 126.9)) == "padding"
    assert common.locate(n, (500, 896.1)) == "padding"
    assert common.locate(n, (500, 1024)) == "padding"
    assert common.locate(n, (500, 1024.1)) == "outside"
    assert common.locate(n, (-0.1, 500)) == "outside"


def test_extreme_ratio_is_refused():
    r, _ = run(crop={"x": 0, "y": 0, "width": 1601, "height": 1}, target={"width": 64, "height": 64})
    assert codes(r) == [("TRANSFORM_INVALID", "/target")] and r["source_view"] is None


# ---- 共用：投影 ----

@pytest.mark.parametrize("view", ["RH-P", "RH-O"])
def test_projection_matches_vectors(view):
    camera = rhino.describe(description(view))["camera"]
    for r in fx.table("projection.csv"):
        if r["view"] == view:
            p = common.project(camera, dict(zip(("width", "height"), SIZE)), [float(r[k]) for k in ("wx", "wy", "wz")])
            assert p == pytest.approx((float(r["source_x"]), float(r["source_y"])), abs=1e-6)


# ---- 像素 ----

@pytest.mark.parametrize("view", ["RH-P", "RH-O"])
def test_verified_view_pixels_follow_the_formula(view):
    image = fx.drawing(SIZE, [a["source"] for a in fx.anchors(view)])
    r, asset = run(view, image=image)
    assert status(r) == "verified" and not r["errors"] and not r["pending"]
    n, out = r["source_view"]["normalization"], opened(r)
    assert out.size == (1024, 1024) and out.mode == "RGB"
    for a, stored in zip(fx.anchors(view), r["source_view"]["anchors"]):
        before = fx.centre(image, a["source"])
        assert fx.centre(out, stored["normalized"]) == pytest.approx(common.forward(n, before), abs=0.05)
        assert common.inverse(n, stored["normalized"]) == pytest.approx(a["source"], abs=1e-9)
    assert fx.contract_errors(asset, r) == []


def test_padding_is_white_and_crop_does_not_bleed():
    # 裁切区内全黑，区外全红。插值若越过裁切边界，边缘就会发红
    image = Image.new("RGB", SIZE, "red")
    image.paste("black", (CROP["x"], CROP["y"], CROP["x"] + CROP["width"], CROP["y"] + CROP["height"]))
    out = opened(run(image=image)[0])
    assert out.crop((0, 0, 1024, 127)).getcolors() == [(1024 * 127, (255, 255, 255))]
    assert out.crop((0, 896, 1024, 1024)).getcolors() == [(1024 * 128, (255, 255, 255))]
    assert out.crop((0, 127, 1024, 896)).getcolors() == [(1024 * 769, (0, 0, 0))]


def test_transparent_background_becomes_white():
    image = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    assert opened(run(image=image)[0]).getcolors() == [(1024 * 1024, (255, 255, 255))]


def test_original_is_untouched():
    raw = fx.png(fx.drawing(SIZE, [a["source"] for a in fx.anchors("RH-P")]))
    before = sha256(raw).hexdigest()
    r, asset = run(raw=raw)
    assert sha256(raw).hexdigest() == before == asset["sha256"] == r["source_view"]["verification"]["registered_sha256"]
    assert r["normalized_asset"]["sha256"] == sha256(r["normalized_png"]).hexdigest() != before
    assert r["normalized_asset"]["origin"]["parent_asset_id"] == asset["asset_id"]


# ---- EXIF ----

@pytest.mark.parametrize("orientation", range(1, 9))
def test_every_exif_orientation_gives_the_same_pixels(orientation):
    plain, _ = run()
    turned, asset = run(orientation=orientation)
    assert (asset["pixel_size"]["width"] == SIZE[0]) == (orientation < 5)
    assert status(turned) == "verified"
    assert opened(turned).tobytes() == opened(plain).tobytes()
    assert opened(turned).getexif().get(274) is None
    assert fx.contract_errors(asset, turned) == []


def test_exif_must_match_the_archive_record():
    r, _ = run(orientation=6, asset={"exif_orientation": None})
    assert codes(r) == [("ASSET_CORRUPT", "/asset")]


# ---- 预登记摘要 ----

def test_missing_registration_is_pending():
    r, asset = run(registration=None)
    assert status(r) == "pending" and "登记" in r["source_view"]["verification"]["reason"]
    assert r["normalized_png"] and fx.contract_errors(asset, r) == []


@pytest.mark.parametrize("change,code,field", [
    ({"sha256": "0" * 64}, "DIGEST_MISMATCH", "sha256"),
    ({"registered_at": "2026-12-24T03:00:00Z"}, "STATE_INCONSISTENT", "registered_at"),  # 与导入同时
    ({"registered_at": "2026-12-24T11:30:00+08:00"}, "STATE_INCONSISTENT", "registered_at"),  # 即 03:30 UTC，导入之后
    ({"view_name": "北侧人视"}, "SOURCE_MISMATCH", "view_name"),
    ({"export_batch": "EXP-2"}, "SOURCE_MISMATCH", "export_batch"),
])
def test_contradicting_registration_is_rejected(change, code, field):
    raw = fx.png(fx.drawing(SIZE, [a["source"] for a in fx.anchors("RH-P")]))
    r, asset = run(raw=raw, registration={**fx.registered(raw), **change})
    assert codes(r) == [(code, f"/registration/{field}")] and status(r) == "rejected"
    assert r["normalized_png"] is None and r["source_view"]["normalization"] is None
    assert fx.contract_errors(asset, r) == []


def test_file_must_match_archive():
    r, _ = run(asset={"sha256": "0" * 64})
    assert codes(r) == [("DIGEST_MISMATCH", "/raw")] and r["source_view"] is None


@pytest.mark.parametrize("change", [{"local_use": "unknown"}, {"revoked_at": "2026-12-24T03:59:59Z"},
                                    {"expires_at": "2026-12-24T04:00:00Z"}])
def test_rights_are_checked(change):
    rights = {**fx.archived(b"x", (1, 1))["rights"], **change}
    assert codes(run(asset={"rights": rights})[0]) == [("AUTH_DENIED", "/asset/rights")]


# ---- 定位点 ----

@pytest.mark.parametrize("view", ["RH-P", "RH-O"])
def test_turned_or_mirrored_images_are_rejected(view):
    w, h = SIZE
    for name, f in {"左右镜像": lambda x, y: (w - x, y), "上下镜像": lambda x, y: (x, h - y),
                    "旋转 180 度": lambda x, y: (w - x, h - y), "横纵互换": lambda x, y: (y, x)}.items():
        moved = [{**a, "source": list(f(*a["source"]))} for a in fx.anchors(view)]
        r, _ = run(view, anchors=moved, image=fx.drawing(SIZE, [a["source"] for a in moved]), crop=None)
        assert status(r) == "rejected", name
        assert {c for c, _ in codes(r)} == {"TRANSFORM_INVALID"}, name


def at(points):
    """在相机所见处放点：反算出落在指定像素的三维点，使投影必然相符，只留下点位分布问题。"""
    camera = rhino.describe(description("RH-O"))["camera"]
    right, up, front = common.axes(camera)
    k = camera["parallel_height"] / SIZE[1]
    return [{"label": f"P{i}", "source": list(p),
             "world": [c + 20000 * f + (p[0] - SIZE[0] / 2) * k * r - (p[1] - SIZE[1] / 2) * k * u
                       for c, f, r, u in zip(camera["position"], front, right, up)]} for i, p in enumerate(points)]


@pytest.mark.parametrize("points,expected", [
    ([(100, 100), (1500, 100), (100, 1100), (1500, 1100)], "verified"),
    ([(100, 100), (800, 100), (1500, 100), (100, 1100)], "verified"),  # 三点共线、一点在外，仍能定出方向
    ([(400, 100), (400, 300), (400, 700), (400, 1100)], "rejected"),  # 竖线
    ([(100, 100), (300, 300), (700, 700), (1100, 1100)], "rejected"),  # 斜线，IF 1.0.1 放行
    ([(100, 100), (300, 303), (700, 700), (1100, 1100)], "rejected"),  # 几乎共线
    ([(100, 100), (1100, 900), (100, 100), (1100, 900)], "rejected"),  # 只有两个位置，IF 1.0.1 放行
    ([(100, 100), (1500, 100), (100, 1100), (101, 1101)], "rejected"),  # 两点挨在一起
    ([(100, 100), (1500, 100), (100, 1100)], "pending"),
])
def test_anchor_layout(points, expected):
    r, _ = run("RH-O", anchors=at(points), crop=None)
    assert status(r) == expected
    assert all(c == ("TRANSFORM_INVALID", "/anchors") for c in codes(r))


@pytest.mark.parametrize("x,message", [(-50, "原图之外"), (1602, "原图之外"), (5, "裁切区之外"), (1590, "裁切区之外")])
def test_out_of_range_anchor_is_named(x, message):
    r, _ = run("RH-O", anchors=at([(x, 600), (1500, 100), (100, 1100), (1500, 1100)]))
    assert codes(r) == [("TRANSFORM_INVALID", "/anchors/0/source")] and message in r["errors"][0]["message"]


@pytest.mark.parametrize("shift,expected", [(0.99, "verified"), (1.01, "rejected")])
def test_tolerance_is_one_normalized_pixel(shift, expected):
    anchors = at([(100, 100), (1500, 100), (100, 1100), (1500, 1100)])
    anchors[2]["source"][0] += shift * CROP["width"] / 1024
    assert status(run("RH-O", anchors=anchors)[0]) == expected


def test_min_spread_is_enough_to_catch_a_mirror():
    # 四点只有 4.2 像素宽，沿最不利的轴镜像，且每点再偏 1 像素，仍有一点超差
    h = 2.1
    points = [(100, 600 - h), (900, 600 - h), (500, 600 + h), (1300, 600 + h)]
    assert common.spread(points) == pytest.approx(2 * h) and 2 * h > common.MIN_SPREAD
    mirrored = [(x, 1200 - y) for x, y in points]
    assert max(abs(a[1] - b[1]) for a, b in zip(points, mirrored)) > 2 * common.TOLERANCE


def test_missing_world_point_is_pending():
    anchors = fx.anchors("RH-P")
    anchors[1]["world"] = None
    assert status(run(anchors=anchors)[0]) == "pending"


def test_point_behind_camera_is_rejected():
    anchors = fx.anchors("RH-P")
    anchors[0]["world"] = [-20000, -30000, 20000]
    assert codes(run(anchors=anchors)[0]) == [("TRANSFORM_INVALID", "/anchors/0/world")]


# ---- Rhino 相机 ----

def test_camera_fields():
    p, o = (rhino.describe(description(v)) for v in ("RH-P", "RH-O"))
    row = fx.table("host-camera.csv")
    assert p["projection"] == "perspective" and p["camera"]["parallel_height"] is None
    assert p["camera"]["vertical_fov_deg"] == pytest.approx(float(row[0]["expected"]), abs=1e-6)
    assert p["camera"]["target"] == [5700, 4800, 3000]
    assert o["projection"] == "orthographic" and o["camera"]["vertical_fov_deg"] is None
    assert o["camera"]["parallel_height"] == float(row[1]["expected"])


FRUSTUM = description()["frustum"]


@pytest.mark.parametrize("change,projection", [
    ({"projection": None}, "unknown"),
    ({"projection": "two_point"}, "perspective"),
    ({"model_unit": None}, "perspective"),
    ({"model_unit": "Microns"}, "perspective"),
    ({"camera_up": None}, "perspective"),
    ({"frustum": None}, "perspective"),
    ({"frustum": {**FRUSTUM, "top": 0.6}}, "perspective"),  # 不对称
    ({"frustum": {**FRUSTUM, "left": -0.5, "right": 0.5}}, "perspective"),  # 长宽比不同
    ({"half_vertical_angle": None}, "perspective"),
    ({"half_vertical_angle": math.degrees(math.atan(0.5))}, "perspective"),  # 宿主若返回度，不会被误用
])
def test_unknown_camera_is_null_and_pending(change, projection):
    r, asset = run(desc=change)
    view = r["source_view"]
    assert view["camera"] is None and view["projection"] == projection and status(r) == "pending"
    assert "相机未知" in view["verification"]["reason"] and r["normalized_png"]
    assert fx.contract_errors(asset, r) == []


def test_wrong_camera_is_rejected_not_unknown():
    r, _ = run(desc={"camera_location": [-8600, -14400, 13000]})
    assert status(r) == "rejected" and {c for c, _ in codes(r)} == {"TRANSFORM_INVALID"}


@pytest.mark.parametrize("change,field", [
    ({"camera_direction": [0, 0, 0]}, "camera_direction"),
    ({"camera_direction": [0, 0, -5]}, "camera_direction"),
    ({"frustum": {**FRUSTUM, "near": 0}}, "frustum/near"),
    ({"frustum": {**FRUSTUM, "right": -9}}, "frustum"),
])
def test_impossible_camera_is_refused(change, field):
    assert codes(run(desc=change)[0]) == [("PARAMETER_INVALID", f"/view/{field}")]


def test_missing_key_is_not_treated_as_null():
    d = description()
    del d["model_unit"]
    assert rhino.adapt({}, b"", d, None, [], fx.IDS, TARGET)["errors"][0]["code"] == "SCHEMA_INVALID"


def test_declared_size_must_match():
    r, _ = run(desc={"image_size": {"width": 1201, "height": 1601}, "projection": None})
    assert ("SOURCE_MISMATCH", "/view/image_size") in codes(r) and status(r) == "rejected"


# ---- 坏输入 ----

def test_bad_files_are_refused():
    good = fx.png(fx.drawing((64, 48), []))
    size = (64, 48)
    jpeg = BytesIO()
    Image.new("RGB", size).save(jpeg, "JPEG")
    frames = BytesIO()
    Image.new("RGB", size).save(frames, "PNG", save_all=True, append_images=[Image.new("RGB", size, "red")])
    for raw, code in ((jpeg.getvalue(), "MEDIA_UNSUPPORTED"), (frames.getvalue(), "MEDIA_UNSUPPORTED"),
                      (fx.png(Image.new("I;16", size)), "MEDIA_UNSUPPORTED"), (good[:-40], "ASSET_CORRUPT"),
                      (good[:20], "ASSET_CORRUPT")):
        r = rhino.adapt(fx.archived(raw, size), raw, description(), fx.registered(raw), [], fx.IDS, TARGET)
        assert codes(r) == [(code, "/raw")] and r["source_view"] is None


@pytest.mark.parametrize("change,field", [
    ({"crop": {"x": 13, "y": 7, "width": 1589, "height": 1180}}, "/crop"),
    ({"crop": {"x": -1, "y": 0, "width": 10, "height": 10}}, "/crop"),
    ({"crop": {"x": 0.5, "y": 0, "width": 10, "height": 10}}, "/crop"),
    ({"target": {"width": 0, "height": 10}}, "/target"),
    ({"target": {"width": 100000, "height": 100000}}, "/target"),
    ({"anchors": [{"label": "A", "source": [1, float("nan")], "world": None}]}, "/anchors/0/source"),
    ({"anchors": [{"label": "", "source": [100, 100], "world": None}]}, "/source_view/anchors/0/label"),
    ({"desc": {"view_type": "鸟瞰"}}, "/source_view/view_type"),
])
def test_bad_parameters_are_located(change, field):
    assert codes(run(**change)[0])[0][1] == field


def test_inputs_are_not_modified():
    d, a = description(), fx.anchors("RH-P")
    keep = copy.deepcopy((d, a))
    run(desc=d, anchors=a)
    assert (d, a) == keep
