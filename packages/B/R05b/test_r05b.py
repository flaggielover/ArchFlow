"""R05b 自测。深度由本文件的虚构体块逐像素求交得出，没有运行 Rhino 或 SketchUp。"""
import copy
from functools import lru_cache
from hashlib import sha256
import importlib.util
from io import BytesIO
import json

import numpy as np
from PIL import Image
import pytest

from packages.B.R04a import common, control, fixtures as fx
from packages.B.R05b import depth

SIZE = (1601, 1201)
CROP = {"x": 13, "y": 7, "width": 1571, "height": 1180}  # letterbox.csv 的 N1
TARGET = {"width": 1024, "height": 1024}
IDS = {"control_id": "ctl_depthone0001", "asset_id": "ast_depthone0001", "created_at": "2026-12-24T05:00:00Z"}
NEAR, FAR = 5000.0, 80000.0
HOUSE = (11400, 9600, 6000)
PROBES = [{"label": n, "world": list(p)} for n, p in (("南墙左", (2000, 0, 1500)), ("南墙右", (9000, 0, 4500)), ("西墙", (0, 5000, 3000)),
                                                      ("屋顶", (6000, 5000, 6000)), ("地面", (-3000, -3000, 0)))]


def camera():
    r = next(r for r in fx.table("cameras.csv") if r["case"] == "RH-P")
    return {"unit": "mm", **{k: [float(r[f"{f}_{a}"]) for a in "xyz"] for k, f in (("position", "pos"), ("target", "target"), ("up", "up"))},
            "vertical_fov_deg": float(r["vertical_fov_deg"]), "parallel_height": None}


@lru_cache
def scene():
    """体块加地面，逐像素求交。返回（沿视线深度，直线距离），打不到物体处为 nan。"""
    cam, (w, h) = camera(), SIZE
    right, up, front = (np.array(v) for v in common.axes(cam))
    k = np.tan(np.radians(cam["vertical_fov_deg"]) / 2) * 2 / h
    x, y = (np.arange(w) + .5 - w / 2) * k, (h / 2 - np.arange(h) - .5) * k
    ray = front + x[None, :, None] * right + y[:, None, None] * up  # 沿视线分量为 1，因此参数就是沿视线深度
    eye = np.array(cam["position"])
    ground = np.where(ray[..., 2] < 0, -eye[2] / np.minimum(ray[..., 2], -1e-12), np.nan)
    ground[ground > 60000] = np.nan
    a, b = (0 - eye) / ray, (np.array(HOUSE) - eye) / ray
    enter, leave = np.minimum(a, b).max(axis=2), np.maximum(a, b).min(axis=2)
    z = np.fmin(ground, np.where((enter <= leave) & (enter > 0), enter, np.nan))
    return z, z * np.linalg.norm(ray, axis=2)


def encoded(values, near=NEAR, far=FAR, near_is="white", curve="linear", bits=16, invalid=0):
    """照说明的方式编码成 PNG。"""
    top = 2 ** bits - 1
    t = (far - values) / (far - near) if curve == "linear" else (1 / values - 1 / far) / (1 / near - 1 / far)
    t = t if near_is == "white" else 1 - t
    codes = np.where(np.isnan(t), invalid, np.rint(np.nan_to_num(t) * top))
    return fx.png(Image.fromarray(codes.astype(np.uint16 if bits == 16 else np.uint8)))


def verified_view(cam, size, anchors, crop, target, projection="perspective"):
    raw = fx.png(fx.drawing(size, [a["source"] for a in anchors]))
    asset = fx.archived(raw, size)
    given = {"host": {"kind": "rhino", "version": None, "exporter": None, "view_name": "南侧人视", "source_model_sha256": "a" * 64,
                      "export_batch": "EXP-1"}, "view_type": "perspective" if projection == "perspective" else "axon",
             "projection": projection, "camera": cam, "variant_id": None, "image_size": dict(zip(("width", "height"), size)), "unknown": []}
    r = common.adapt(asset, raw, given, fx.registered(raw), anchors, fx.IDS, target, crop)
    assert r["source_view"]["verification"]["status"] == "verified", r["errors"] + r["pending"]
    return r["source_view"], asset


@lru_cache
def base_view():
    return verified_view(camera(), SIZE, fx.anchors("RH-P"), CROP, TARGET)


def described(size=SIZE, **change):
    return {"view_name": "南侧人视", "export_batch": "EXP-1", "source_model_sha256": "a" * 64, "variant_id": None,
            "image_size": dict(zip(("width", "height"), size)), "scale": "metric", "unit": "mm", "near": NEAR, "far": FAR,
            "near_is": "white", "measure": "z_depth", "curve": "linear", "invalid_code": 0, **change}


RELATIVE = {"scale": "relative", "unit": None, "near": None, "far": None}


def inputs(raw=None, desc=None, view=None, size=SIZE, probes=PROBES, registration="auto", asset=None):
    view, original = copy.deepcopy(view or base_view())
    raw = raw or encoded(scene()[0])
    source = {**fx.archived(raw, size), "asset_id": "ast_depthraw0001", **(asset or {})}
    return {"view": view, "original": original, "source": source, "raw": raw, "description": described(size, **(desc or {})),
            "registration": fx.registered(raw) if registration == "auto" else registration, "probes": probes}


def run(given, span=None, ids=IDS):
    return depth.prepare(**given, ids=ids, span=span)


def codes(result):
    return [(e["code"], e["field"]) for e in (result if isinstance(result, list) else result["errors"])]


def array(png):
    return np.asarray(Image.open(BytesIO(png)))


def recheck(given, r, **change):
    return depth.recheck(r["control"], r["control_asset"], r["control_png"], **{**given, **change})


def contract_errors(given, r):
    spec = importlib.util.spec_from_file_location("archflow_contract_check", fx.CONTRACTS / "check.py")
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    records = json.loads((fx.CONTRACTS / "examples" / "valid.json").read_text("utf8"))["records"]
    n = given["view"]["normalization"]
    normalized = {**given["original"], "asset_id": n["asset_id"], "role": "normalized", "pixel_size": n["target_size"],
                  "origin": {"type": "derived", "parent_asset_id": given["original"]["asset_id"], "tool": depth.TOOL, "params_sha256": "0" * 64}}
    return check.validate([x for x in records if x["contract"] == "project"]
                          + [given["original"], normalized, given["view"], given["source"], r["control_asset"], r["control"]], IDS["created_at"])


def expected_image(z, near, far):
    """另写一遍 PX 的换算：逐像素取倒数，近白远黑。用来核对产物。"""
    out = np.zeros((1024, 1024))
    n = base_view()[0]["normalization"]
    for y in range(0, 1024, 37):
        for x in range(0, 1024, 41):
            sx, sy = common.inverse(n, (x + .5, y + .5))
            inside = common.locate(n, (x + .5, y + .5)) == "content"
            value = z[int(sy), int(sx)] if inside else np.nan
            out[y, x] = 0 if np.isnan(value) else 255 * (1 / value - 1 / far) / (1 / near - 1 / far)
    return out[::37, ::41]


# ---- 换算 ----

def test_measure_matches_vectors():
    for r in fx.table("projection.csv"):
        if r["view"] == "RH-P":
            z, ray = depth.measure(camera(), [float(r[k]) for k in ("wx", "wy", "wz")])
            assert z == pytest.approx(float(r["z_depth"]), abs=1e-6) and ray == pytest.approx(float(r["ray_distance"]), abs=2e-6)


def test_metric_depth_becomes_inverse_near_white():
    given = inputs()
    r = run(given)
    assert r["errors"] == [] and r["pending"] == [] and contract_errors(given, r) == []
    d = r["control"]["depth"]
    assert (d["origin"], d["scale"], d["unit"], d["near_is"], d["estimator_weight"]) == ("host_channel", "metric", "mm", "white", None)
    z = scene()[0]
    inside = z[CROP["y"]:CROP["y"] + CROP["height"], CROP["x"]:CROP["x"] + CROP["width"]]
    assert d["near"] == pytest.approx(np.nanmin(inside), abs=2) and d["far"] == pytest.approx(np.nanmax(inside), abs=2)
    out = array(r["control_png"])
    assert out.shape == (1024, 1024) and out.max() == 255
    assert np.abs(out[::37, ::41] - expected_image(z, d["near"], d["far"])).max() <= 1
    assert r["control"]["input_asset_id"] == "ast_depthraw0001" and r["params"]["transform"] == "inverse-depth"


@pytest.mark.parametrize("change", [{"near_is": "black"}, {"curve": "inverse"}, {"bits": 8}])
def test_encodings_give_the_same_picture(change):
    reference = array(run(inputs())["control_png"]).astype(int)
    desc = {k: v for k, v in change.items() if k != "bits"}
    invalid = 65535 if change.get("near_is") == "black" else 0
    given = inputs(encoded(scene()[0], **change, invalid=invalid), {**desc, "invalid_code": invalid})
    r = run(given)
    assert r["errors"] == [] and r["pending"] == []
    assert np.abs(array(r["control_png"]) - reference).max() <= (8 if "bits" in change else 1)


def test_ray_distance_is_converted_to_z_depth():
    z, ray = scene()
    good = run(inputs(encoded(ray), {"measure": "ray_distance"}))
    assert good["errors"] == [] and np.abs(array(good["control_png"]).astype(int) - array(run(inputs())["control_png"])).max() <= 1
    assert {c for c, _ in codes(run(inputs(encoded(ray))))} == {"CONTROL_MISMATCH"}  # 直线距离冒充沿视线深度


def test_unit_of_depth_may_differ_from_camera():
    r = run(inputs(encoded(scene()[0] / 1000, 5, 80), {"unit": "m", "near": 5, "far": 80}))
    assert r["errors"] == [] and r["control"]["depth"]["unit"] == "m" and 5 < r["control"]["depth"]["near"] < 40
    assert (array(r["control_png"]) == array(run(inputs())["control_png"])).mean() > 0.99


def test_equal_rgb_channels_are_accepted_and_colour_is_not():
    raw = encoded(scene()[0], bits=8)
    image = Image.open(BytesIO(raw)).convert("RGB")
    assert run(inputs(fx.png(image)))["control_png"] == run(inputs(raw))["control_png"]
    image.putpixel((5, 5), (1, 2, 3))
    assert codes(run(inputs(fx.png(image)))) == [("MEDIA_UNSUPPORTED", "/raw")]


# ---- 相对深度 ----

def test_relative_depth_has_no_engineering_values():
    given = inputs(desc=RELATIVE)
    r = run(given)
    d = r["control"]["depth"]
    assert (d["scale"], d["unit"], d["near"], d["far"]) == ("relative", None, None, None) and contract_errors(given, r) == []
    assert r["params"]["transform"] == "linear-code"
    assert recheck(given, r) == []
    # 次序不变：较近处不会更黑
    n, out = given["view"]["normalization"], array(r["control_png"])
    points = [common.forward(n, common.project(camera(), given["description"]["image_size"], p["world"])) for p in PROBES]
    pairs = sorted((depth.measure(camera(), p["world"])[0], -int(out[int(y), int(x)])) for p, (x, y) in zip(PROBES, points))
    assert [v for _, v in pairs] == sorted(v for _, v in pairs)


@pytest.mark.parametrize("change", [{"unit": "mm"}, {"near": 1}, {"far": 9}])
def test_relative_depth_with_units_is_refused(change):
    assert codes(run(inputs(desc={**RELATIVE, **change}))) == [("SCALE_UNKNOWN", "/depth")]


def test_metric_depth_without_unit_is_refused():
    assert codes(run(inputs(desc={"unit": None}))) == [("SCALE_UNKNOWN", "/depth")]
    assert codes(run(inputs(desc=RELATIVE), span=[1, 2])) == [("SCALE_UNKNOWN", "/span")]


# ---- 方向、单位、对位的探针 ----

@pytest.mark.parametrize("scale", [{}, RELATIVE])
@pytest.mark.parametrize("name,change", [
    ("左右镜像", lambda c: c[:, ::-1]), ("上下镜像", lambda c: c[::-1]), ("旋转 180 度", lambda c: c[::-1, ::-1]),
    ("近远颠倒", lambda c: np.where(c == 0, 0, 65535 - c))])
def test_wrong_direction_is_rejected(scale, name, change):
    raw = fx.png(Image.fromarray(change(array(encoded(scene()[0]))).astype(np.uint16)))
    r = run(inputs(raw, scale))
    assert codes(r) and {c for c, _ in codes(r)} == {"CONTROL_MISMATCH"} and r["control"] is None, name


@pytest.mark.parametrize("change", [{"near_is": "black"}, {"unit": "cm"}, {"unit": "in"}, {"curve": "inverse"},
                                    {"near": 5100.0}, {"far": 81000.0}, {"measure": "ray_distance"}])
def test_wrong_description_is_rejected(change):
    r = run(inputs(desc=change))
    assert codes(r) and all(c == "CONTROL_MISMATCH" and f.startswith("/probes/") for c, f in codes(r))


@pytest.mark.parametrize("column,ok", [("depth", True), ("depth_mirrored", False), ("depth_shifted", False)])
def test_edge_depth_vectors(column, ok):
    """W710-Prep 的 6 行 8 列深度，每格放大为 40 像素，用平行相机和原定的四个探针核对。"""
    cells = np.zeros((6, 8))
    for r in fx.table("pixels.csv"):
        cells[int(r["row"]), int(r["col"])] = float(r[column])
    size = (320, 240)
    cam = {"unit": "m", "position": [0, 0, 0], "target": [0, 1, 0], "up": [0, 0, 1], "vertical_fov_deg": None, "parallel_height": 6}

    def world(x, y, z):
        return [(x - 160) / 40, z, (120 - y) / 40]
    anchors = [{"label": f"P{i}", "source": list(p), "world": world(*p, 5)} for i, p in enumerate([(20, 20), (300, 20), (20, 220), (300, 220)])]
    view = verified_view(cam, size, anchors, None, {"width": 320, "height": 240}, "orthographic")
    truth = {(0, 1): 5, (1, 7): 9, (4, 2): 8, (3, 7): 12}
    probes = [{"label": f"{r},{c}", "world": world(c * 40 + 20, r * 40 + 20, z)} for (r, c), z in truth.items()]
    given = inputs(encoded(cells.repeat(40, 0).repeat(40, 1), 1, 20), {"unit": "m", "near": 1, "far": 20, "invalid_code": None},
                   view, size, probes)
    r = run(given)
    if ok:
        assert r["errors"] == [] and r["pending"] == [] and contract_errors(given, r) == []
        assert (r["control"]["depth"]["near"], r["control"]["depth"]["far"]) == pytest.approx((5, 12), abs=1e-3)
    else:
        # depth_mirrored 和 depth_shifted 各有两个探针不符，与 edge-depth.csv 的 probe_mismatches 相同
        row = next(x for x in fx.table("edge-depth.csv") if x["depth_column"] == column)
        assert len(codes(r)) == int(row["probe_mismatches"]) and {c for c, _ in codes(r)} == {"CONTROL_MISMATCH"}


def test_probes_that_cannot_tell_direction_are_pending():
    # 地面上与相机等深的四点：左右镜像不变，相对深度下近远颠倒也看不出
    level = [{"label": str(i), "world": [-3000 - 300 * i, -3000 + 225 * i, 0]} for i in range(4)]
    for desc, names in (({}, ["左右镜像"]), (RELATIVE, ["左右镜像", "黑白近远颠倒"])):
        r = run(inputs(desc=desc, probes=level))
        assert r["control"] is None and r["errors"] == [] and r["pending"] == [f"探针分辨不出{x}，请换位置" for x in names]
    r = run(inputs(probes=PROBES[:3]))
    assert r["control"] is None and "不足" in r["pending"][0]


def test_bad_probes_are_located():
    def one(world):
        return codes(run(inputs(probes=PROBES[:4] + [{"label": "坏", "world": world}])))
    assert one([-20000, -30000, 20000]) == [("PARAMETER_INVALID", "/probes/4/world")]  # 相机背后
    assert one([90000, 0, 0]) == [("PARAMETER_INVALID", "/probes/4/world")]  # 画面外
    assert one([11400, 9600, 0]) == [("CONTROL_MISMATCH", "/probes/4")]  # 被房屋挡住
    assert one([1, 2]) == [("SCHEMA_INVALID", "/probes/4/world")]


# ---- 证据不全 ----

@pytest.mark.parametrize("change", [{"near_is": None}, {"measure": None}, {"curve": None}, {"scale": None}, {"image_size": None},
                                    {"source_model_sha256": None}])
def test_unknown_description_is_pending(change):
    r = run(inputs(desc=change))
    assert r["control"] is None and r["control_png"] is None and r["errors"] == [] and r["pending"]


def test_missing_registration_is_pending():
    r = run(inputs(registration=None))
    assert r["control"] is None and r["errors"] == [] and "登记" in r["pending"][0]


# ---- 掩膜与范围 ----

def test_invalid_pixels_and_padding_are_black_and_masked():
    r = run(inputs())
    out, mask = array(r["control_png"]), array(r["mask_png"])
    n, z = base_view()[0]["normalization"], scene()[0]
    assert set(np.unique(mask)) == {0, 255} and not out[mask == 0].any()
    assert not mask[:127].any() and not mask[896:].any()
    for y in range(127, 896, 13):
        for x in range(0, 1024, 17):
            sx, sy = common.inverse(n, (x + .5, y + .5))
            assert (mask[y, x] == 0) == np.isnan(z[int(sy), int(sx)])
    assert (mask[127:896] == 0).any()  # 天空确实存在


def test_no_depth_is_invented_between_objects():
    z = np.full((SIZE[1], SIZE[0]), 60000.0)
    z[:, ::3] = 10000.0
    assert set(np.unique(depth.sample(z, {k: v for k, v in base_view()[0]["normalization"].items() if k != "asset_id"}))) == {10000.0, 60000.0}


def test_span_makes_two_exports_comparable():
    r = run(inputs(), span=[10000, 70000])
    assert (r["control"]["depth"]["near"], r["control"]["depth"]["far"]) == (10000, 70000)
    assert np.abs(array(r["control_png"])[::37, ::41] - expected_image(scene()[0], 10000, 70000)).max() <= 1
    assert codes(run(inputs(), span=[30000, 70000])) == [("FIELD_OUT_OF_RANGE", "/span")]
    assert codes(run(inputs(), span=[0, 70000])) == [("PARAMETER_INVALID", "/span")]


def test_range_ignores_pixels_outside_the_crop():
    z = scene()[0].copy()
    z[:, :CROP["x"]] = 6000
    assert run(inputs(encoded(z)))["control"]["depth"] == run(inputs())["control"]["depth"]


# ---- 错配 ----

@pytest.mark.parametrize("change,field", [
    ({"export_batch": "EXP-2"}, "export_batch"), ({"view_name": "北侧人视"}, "view_name"),
    ({"source_model_sha256": "b" * 64}, "source_model_sha256"), ({"image_size": {"width": 1201, "height": 1601}}, "image_size")])
def test_other_batch_view_or_model_is_rejected(change, field):
    r = run(inputs(desc=change))
    assert ("CONTROL_MISMATCH", f"/depth/{field}") in codes(r) and r["control"] is None


def test_other_variant_is_rejected():
    view, original = copy.deepcopy(base_view())
    view["variant_id"] = "var_house0v1"
    assert codes(run(inputs(desc={"variant_id": "var_house0v2"}, view=(view, original)))) == [("CONTROL_MISMATCH", "/depth/variant_id")]


def test_other_size_is_rejected():
    raw = fx.png(Image.fromarray(array(encoded(scene()[0]))[:1200]))
    r = run(inputs(raw, {"image_size": {"width": 1601, "height": 1200}}, asset={"pixel_size": {"width": 1601, "height": 1200}}))
    assert codes(r) == [("CONTROL_MISMATCH", "/depth/image_size")]


@pytest.mark.parametrize("asset,expected", [
    ({"project_id": "prj_other0001"}, ("PROJECT_MISMATCH", "/input/project_id")),
    ({"asset_id": "ast_rhinoone0001"}, ("CONTROL_MISMATCH", "/input/asset_id")),
    ({"sha256": "0" * 64}, ("DIGEST_MISMATCH", "/raw")),
    ({"exif_orientation": 6}, ("ASSET_CORRUPT", "/input")),
    ({"rights": {"local_use": "allowed", "external_processing": "denied", "authorization_ref": "AUTH-DEMO-01", "expires_at": None,
                 "revoked_at": "2026-12-24T04:59:59Z"}}, ("AUTH_DENIED", "/asset/rights")),
])
def test_wrong_depth_file_is_refused(asset, expected):
    assert codes(run(inputs(asset=asset))) == [expected]


def test_registration_and_view_are_checked():
    raw = encoded(scene()[0])
    r = run(inputs(raw, registration={**fx.registered(raw), "sha256": "0" * 64}))
    assert codes(r) == [("DIGEST_MISMATCH", "/registration/sha256")]
    view, original = copy.deepcopy(base_view())
    view["verification"].update(status="pending", reason="相机未知")
    assert codes(run(inputs(view=(view, original)))) == [("STATE_INCONSISTENT", "/view/verification/status")]


def test_bad_files_are_refused():
    good = encoded(scene()[0])
    for raw, code in ((good[:-60], "ASSET_CORRUPT"), (b"\xff\xd8\xff", "MEDIA_UNSUPPORTED"),
                      (fx.png(Image.new("RGBA", SIZE)), "MEDIA_UNSUPPORTED")):
        assert codes(run(inputs(raw))) == [(code, "/raw")]


@pytest.mark.parametrize("change,expected", [
    ({"near": 0}, ("PARAMETER_INVALID", "/depth/near")), ({"near": 90000}, ("PARAMETER_INVALID", "/depth/near")),
    ({"near_is": "gray"}, ("SCHEMA_INVALID", "/depth/near_is")), ({"invalid_code": 1.5}, ("SCHEMA_INVALID", "/depth/invalid_code")),
    ({**RELATIVE, "measure": "ray_distance"}, ("PARAMETER_INVALID", "/depth/measure"))])
def test_contradicting_description_is_refused(change, expected):
    assert codes(run(inputs(desc=change))) == [expected]


# ---- 重算 ----

def test_recheck_accepts_its_own_output_and_finds_changes():
    given = inputs()
    before = copy.deepcopy(given)
    for span in (None, [10000, 70000]):
        r = run(given, span)
        assert recheck(given, r) == []
    assert given == before
    lied = copy.deepcopy(r)
    lied["control"]["depth"]["far"] = 75000
    assert ("CONTROL_MISMATCH", "/png") in codes(recheck(given, lied))
    lied = copy.deepcopy(r)
    lied["control"]["depth"]["unit"] = "m"
    assert ("CONTROL_MISMATCH", "/control/depth") in codes(recheck(given, lied))
    lied = copy.deepcopy(r)
    lied["control_png"] = control.encode(255 - array(r["control_png"]))
    lied["control_asset"].update(sha256=sha256(lied["control_png"]).hexdigest(), byte_length=len(lied["control_png"]))
    assert codes(recheck(given, lied)) == [("CONTROL_MISMATCH", "/png")]
