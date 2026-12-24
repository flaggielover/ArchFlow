"""固定相机比对的自测。相机取自 W710-Prep，图是自制空白图，没有运行宿主。"""
import copy
from functools import lru_cache
import math

from PIL import Image
import pytest

from packages.B.R04a import common, fixtures as fx, pair

CROP = {"x": 13, "y": 7, "width": 1571, "height": 1180}  # letterbox.csv 的 N1
TARGET = {"width": 1024, "height": 1024}
ROWS = {r["case"]: r for r in fx.table("cameras.csv")}
CASES = [c for c, r in ROWS.items() if r["base"]]
# 拒绝的用例应报的全部位置。cameras.csv 只写了接受或拒绝
WHERE = {
    "C06": ["/camera/position", "/camera/direction"],  # 目标点没动，视线也略微转了
    "C07": ["/camera/position"], "C08": ["/camera/direction"], "C09": ["/camera/vertical_fov_deg"], "C10": ["/camera/direction"],
    "C11": ["/projection"], "C12": ["/original/pixel_size"], "C13": ["/b/verification/status"],
    "C14": ["/camera/position"], "C15": ["/camera/position"], "C16": ["/camera/parallel_height"],
}


def camera(row):
    if not row["unit"]:
        return None
    number = {k: float(v) for k, v in row.items() if k.startswith(("pos_", "target_", "up_"))}
    return {"unit": row["unit"], **{k: [number[f"{f}_{a}"] for a in "xyz"] for k, f in (("position", "pos"), ("target", "target"), ("up", "up"))},
            **{k: float(row[k]) if row[k] else None for k in ("vertical_fov_deg", "parallel_height")}}


def anchors(cam, size):
    """反算出必然落在指定像素的三维点，使任何相机都能通过 R04a 的核验。"""
    right, up, front = common.axes(cam)
    depth = 20000
    span = cam["parallel_height"] or 2 * depth * math.tan(math.radians(cam["vertical_fov_deg"]) / 2)
    k = span / size[1]
    return [{"label": f"P{i}", "source": [x, y],
             "world": [p + depth * f + (x - size[0] / 2) * k * r - (y - size[1] / 2) * k * u
                       for p, f, r, u in zip(cam["position"], front, right, up)]}
            for i, (x, y) in enumerate([(100, 100), (1500, 100), (100, 800), (1500, 800)])]


def adapted(cam, size=(1601, 1201), projection="perspective", crop=CROP, orientation=None):
    """经 common.adapt 得到（源视图、原件记录），不手写已核验状态。"""
    raw = fx.png(Image.new("RGB", size, "white"), orientation)
    stored = size[::-1] if (orientation or 1) >= 5 else size
    asset = fx.archived(raw, stored, orientation)
    given = {"host": {"kind": "rhino", "version": None, "exporter": None, "view_name": "南侧人视", "source_model_sha256": None,
                      "export_batch": "EXP-1"}, "view_type": "perspective" if projection == "perspective" else "axon",
             "projection": projection, "camera": cam, "variant_id": None, "image_size": dict(zip(("width", "height"), size)),
             "unknown": [] if cam else ["相机未知"]}
    marks = anchors(cam or camera(ROWS["RH-P"]), size)
    r = common.adapt(asset, raw, given, fx.registered(raw), marks, fx.IDS, TARGET, crop)
    assert r["source_view"]["verification"]["status"] == ("verified" if cam else "pending"), r["errors"] + r["pending"]
    return r["source_view"], asset


@lru_cache
def cached(case):
    r = ROWS[case]
    # C13 整行为空，尺寸与裁切沿用基准，这样只差相机
    size = (int(r["source_w"]), int(r["source_h"])) if r["source_w"] else (1601, 1201)
    small = size[1] < CROP["y"] + CROP["height"]  # SketchUp 图较矮，用整幅
    return adapted(camera(r), size, r["projection"] or "perspective", None if small else CROP)


def made(case="RH-P"):
    return copy.deepcopy(cached(case))


def changed(**change):
    """已核验的基准视图，只改相机字段。用于极小的数值差。"""
    view, asset = made()
    view["camera"].update(change)
    return view, asset


def places(errors):
    return [(e["code"], e["field"]) for e in errors]


def both(first, second):
    """正反两个次序各比一次。结论须相同，/a 与 /b 互换。返回正序结果。"""
    keep = copy.deepcopy((first, second))
    one, two = places(pair.compare_views(*first, *second)), places(pair.compare_views(*second, *first))
    assert (first, second) == keep  # 不改动输入
    swap = {"/a/": "/b/", "/b/": "/a/"}
    assert sorted((c, swap.get(f[:3], f[:3]) + f[3:]) for c, f in two) == sorted(one)
    return one


# ---- W710-Prep 的 17 例 ----

def test_all_vectors_are_used():
    assert CASES == [f"C{i:02}" for i in range(1, 18)]
    assert sorted(WHERE) == [c for c in CASES if ROWS[c]["expected"] == "reject"]


@pytest.mark.parametrize("case", CASES)
def test_camera_vectors(case):
    found = both(made(ROWS[case]["base"]), made(case))
    assert found == [("COMPARISON_INVALID", f) for f in WHERE.get(case, [])], ROWS[case]["note"]


# ---- 相机 ----

def test_two_unknown_cameras_are_not_the_same():
    a = made("C13")
    assert both(a, a) == [("COMPARISON_INVALID", "/a/verification/status"), ("COMPARISON_INVALID", "/b/verification/status")]
    # IF 允许相机未知的单图标为已核验，也不能算相同
    a[0]["verification"].update(status="verified", reason=None)
    assert both(a, a) == [("COMPARISON_INVALID", "/a/camera"), ("COMPARISON_INVALID", "/b/camera")]
    assert both(made(), a) == [("COMPARISON_INVALID", "/b/camera")]


def test_unknown_projection_is_not_the_same():
    a = made()
    a[0]["projection"] = "unknown"
    assert both(a, a) == [("COMPARISON_INVALID", "/a/projection"), ("COMPARISON_INVALID", "/b/projection")]


def test_reversed_up_is_rejected():
    turned = adapted({**camera(ROWS["RH-P"]), "up": [0, 0, -1]})
    assert both(made(), turned) == [("COMPARISON_INVALID", "/camera/direction")]


@pytest.mark.parametrize("change", [{"target": [-8700, -14400, 13000]}, {"up": [14400, 19200, -10000]}, {"up": [0, 0, 0]},
                                    {"position": [float("nan"), 0, 0]}, {"position": [1e308, 0, 0], "target": [-1e308, 0, 0]}])
def test_impossible_camera_is_located(change):
    assert both(made(), changed(**change)) == [("PARAMETER_INVALID", "/b/camera")]


# ---- 容差边界：含边界，长度和角度按十进制精确比较 ----

def moved(d, unit="mm"):
    """相机与目标一起平移 d 毫米，视线方向不变。"""
    k = {"mm": 1, "m": 1000}[unit]
    x = {"0": -8700, "0.001": -8699.999, "-0.001": -8700.001, "0.0010001": -8699.9989999}[d]
    t = {"0": 5700, "0.001": 5700.001, "-0.001": 5699.999, "0.0010001": 5700.0010001}[d]
    return changed(unit=unit, position=[round(x / k, 13), -14400 / k, 13000 / k],
                   target=[round(t / k, 13), 4800 / k, 3000 / k])


@pytest.mark.parametrize("unit", ["mm", "m"])
@pytest.mark.parametrize("d,ok", [("0", True), ("0.001", True), ("-0.001", True), ("0.0010001", False)])
def test_length_boundary(d, ok, unit):
    assert both(changed(), moved(d, unit)) == ([] if ok else [("COMPARISON_INVALID", "/camera/position")])


@pytest.mark.parametrize("height,ok", [(19500.001, True), (19499.999, True), (19500.0010001, False)])
def test_parallel_height_boundary(height, ok):
    b = made("RH-O")
    b[0]["camera"]["parallel_height"] = height
    assert both(made("RH-O"), b) == ([] if ok else [("COMPARISON_INVALID", "/camera/parallel_height")])


@pytest.mark.parametrize("fov,ok", [(45.000000001, True), (44.999999999, True), (45.0000000011, False)])
def test_angle_boundary(fov, ok):
    assert both(changed(vertical_fov_deg=45), changed(vertical_fov_deg=fov)) == ([] if ok else [("COMPARISON_INVALID", "/camera/vertical_fov_deg")])


@pytest.mark.parametrize("tilt,ok", [(0.9e-9, True), (-0.9e-9, True), (1.1e-9, False)])
def test_direction_boundary(tilt, ok):
    # 沿 Y 看，目标沿 X 偏移 tilt，方向分量恰好约为 tilt。方向含开方，只能测边界两侧
    level = {"position": [0, 0, 0], "up": [0, 0, 1]}
    found = both(changed(**level, target=[0, 1, 0]), changed(**level, target=[tilt, 1, 0]))
    assert found == ([] if ok else [("COMPARISON_INVALID", "/camera/direction")])


def test_length_and_direction_are_checked_separately():
    # 位置只移 0.0005 mm，长度合格。目标点没动，视线转了约 2e-8，方向仍超差
    assert both(changed(), changed(position=[-8699.9995, -14400, 13000])) == [("COMPARISON_INVALID", "/camera/direction")]


# ---- 归一与 EXIF ----

@pytest.mark.parametrize("change,fields", [
    ({"x": 14}, ["crop"]), ({"y": 8}, ["crop"]), ({"height": 1100}, ["crop", "scaled_size", "offset"])])
def test_other_crop_is_rejected(change, fields):
    other = adapted(camera(ROWS["RH-P"]), crop={**CROP, **change})
    assert both(made(), other) == [("COMPARISON_INVALID", f"/normalization/{f}") for f in fields]


@pytest.mark.parametrize("orientation", range(1, 9))
def test_exif_is_normalized_before_comparing_size(orientation):
    assert both(made(), adapted(camera(ROWS["RH-P"]), orientation=orientation)) == []


def test_same_stored_size_with_other_orientation_is_rejected():
    # 存储尺寸同为 1601×1201，但一张要转 90 度，归正后是竖图
    turned = made()
    turned[1]["exif_orientation"] = 6
    assert both(made(), turned) == [("COMPARISON_INVALID", "/original/pixel_size")]


# ---- 输入 ----

def test_wrong_original_is_located():
    for change, expected in (({"asset_id": "ast_other00001"}, ("SOURCE_MISMATCH", "/b/asset_id")),
                             ({"sha256": "0" * 64}, ("DIGEST_MISMATCH", "/b/verification/registered_sha256")),
                             ({"project_id": "prj_other0001"}, ("PROJECT_MISMATCH", "/b/project_id"))):
        view, asset = made()
        assert both(made(), (view, {**asset, **change})) == [expected]


def test_other_project_is_rejected():
    view, asset = made()
    view["project_id"] = asset["project_id"] = "prj_other0001"
    assert both(made(), (view, asset)) == [("PROJECT_MISMATCH", "/project_id")]


def test_malformed_record_is_refused():
    view, asset = made()
    del view["camera"]["up"]
    assert [c for c, _ in places(pair.compare_views(*made(), view, asset))] == ["SCHEMA_INVALID"]


def test_all_differences_are_listed():
    a = made()
    b = adapted({**camera(ROWS["RH-P"]), "vertical_fov_deg": 54.0}, crop={**CROP, "x": 14})
    assert both(a, b) == [("COMPARISON_INVALID", "/camera/vertical_fov_deg"), ("COMPARISON_INVALID", "/normalization/crop")]
