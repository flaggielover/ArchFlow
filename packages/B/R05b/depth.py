"""R05b：把宿主导出的深度通道核对、归一为深度条件图。约定见同目录 README.md。

只接收宿主深度。估计深度要用新模型权重，尚未批准，本包没有入口。
"""
import math

import numpy as np
import PIL
from PIL import Image

from packages.B.R04a import common, control
from packages.B.R04a.common import error, need, need_keys

TOOL = {"name": "archflow-r05b-depth", "version": f"0.1+numpy-{np.__version__}+pillow-{PIL.__version__}"}
MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "ft": 304.8}
KEYS = ("view_name", "export_batch", "source_model_sha256", "variant_id", "image_size", "scale", "unit", "near", "far",
        "near_is", "measure", "curve", "invalid_code")
MIN_PROBES = 4


def one_of(value, options, field):
    need(value is None or isinstance(value, str) and value in options, "SCHEMA_INVALID", field, "须为 " + "、".join(options) + " 或 null")


def check_description(d, camera):
    """核对深度说明，返回待补原因。自相矛盾的直接拒绝。"""
    need_keys(d, KEYS, "/depth")
    need(d["image_size"] is None or common.is_size(d["image_size"]), "SCHEMA_INVALID", "/depth/image_size", "须为正整数宽高或 null")
    for f, options in (("near_is", ("white", "black")), ("measure", ("z_depth", "ray_distance")), ("curve", ("linear", "inverse")),
                       ("scale", ("relative", "metric")), ("unit", tuple(MM))):
        one_of(d[f], options, f"/depth/{f}")
    need(d["invalid_code"] is None or type(d["invalid_code"]) is int, "SCHEMA_INVALID", "/depth/invalid_code", "须为整数或 null")
    pending = [text for f, text in (("scale", "没有说明是相对深度还是有单位的深度"), ("near_is", "近处是黑是白未知"),
                                    ("measure", "没有说明是沿视线深度还是到相机的直线距离")) if d[f] is None]
    if d["scale"] == "metric":
        need(d["unit"] and common.is_number(d["near"]) and common.is_number(d["far"]), "SCALE_UNKNOWN", "/depth",
             "有单位的深度须写明单位和黑白两端的数值，否则应标为相对深度")
        need(0 < d["near"] < d["far"], "PARAMETER_INVALID", "/depth/near", "须满足 0 < near < far")
        if d["curve"] is None:
            pending.append("灰度与深度的换算方式未知")
        if d["measure"] == "ray_distance" and camera and camera["vertical_fov_deg"] is None:
            need(False, "PARAMETER_INVALID", "/depth/measure", "平行投影须导出沿视线深度")
    elif d["scale"] == "relative":
        need(d["unit"] is None and d["near"] is None and d["far"] is None, "SCALE_UNKNOWN", "/depth",
             "相对深度不得填写单位或工程数值")
        need(d["measure"] != "ray_distance", "PARAMETER_INVALID", "/depth/measure", "相对的直线距离无法换算为沿视线深度")
    return pending


def check_source(d, asset, view, original, registration):
    """核对深度与源视图是否同批、同视图、同模型。返回（错误、待补原因）。"""
    need(asset["role"] == "original" and asset["asset_id"] != original["asset_id"], "CONTROL_MISMATCH", "/input/asset_id",
         "须为另行归档的深度通道原件")
    host = view["host"]
    errors, pending = common.check_registration(registration, asset, d)
    for f in ("export_batch", "view_name"):
        if d[f] is None or d[f] != host[f]:
            errors.append(error("CONTROL_MISMATCH", f"/depth/{f}", "深度与源视图不是同一视图同批导出"))
    for f, known in (("source_model_sha256", host["source_model_sha256"]), ("variant_id", view["variant_id"])):
        if d[f] != known:
            if d[f] is None or known is None:
                pending.append("深度与源视图只有一方写明模型或变体")
            else:
                errors.append(error("CONTROL_MISMATCH", f"/depth/{f}", "深度与源视图的模型或变体不同"))
    return errors, pending


def open_depth(raw, asset):
    """读深度 PNG，返回（整数编码数组、编码最大值）。只收 8 或 16 位灰度，或三通道相等的 RGB。"""
    need(raw.startswith(b"\x89PNG\r\n\x1a\n"), "MEDIA_UNSUPPORTED", "/raw", "只接收 PNG")
    try:
        with Image.open(common.BytesIO(raw), formats=["PNG"]) as im:
            need(im.width * im.height <= common.MAX_PIXELS, "MEDIA_UNSUPPORTED", "/raw", "像素总数超过上限")
            need(not getattr(im, "is_animated", False), "MEDIA_UNSUPPORTED", "/raw", "不接收动画")
            need(im.mode in ("L", "I;16", "RGB") and "transparency" not in im.info, "MEDIA_UNSUPPORTED", "/raw",
                 "只接收 8 或 16 位灰度，或三通道相等的 RGB")
            im.load()
            need(im.getexif().get(274) in (None, 1), "MEDIA_UNSUPPORTED", "/raw", "深度图不应带旋转标记")
            codes, top = np.asarray(im), 65535 if im.mode == "I;16" else 255
    except (Image.DecompressionBombError, OSError, SyntaxError, ValueError, TypeError, IndexError, OverflowError) as exc:
        raise common.Refused("ASSET_CORRUPT", "/raw", "PNG 无法完整解码") from exc
    need(asset["pixel_size"] == {"width": codes.shape[1], "height": codes.shape[0]} and asset["exif_orientation"] in (None, 1),
         "ASSET_CORRUPT", "/input", "尺寸或方向与归档记录不符")
    if codes.ndim == 3:
        need((codes == codes[..., :1]).all(), "MEDIA_UNSUPPORTED", "/raw", "三个通道不相等，不是灰度深度")
        codes = codes[..., 0]
    return codes, top


# ---- 换算。nearness 为 0 到 1，1 是近端 ----

def to_nearness(value, d):
    if d["curve"] == "linear":
        return (d["far"] - value) / (d["far"] - d["near"])
    return (1 / value - 1 / d["far"]) / (1 / d["near"] - 1 / d["far"])


def from_nearness(t, d):
    if d["curve"] == "linear":
        return d["far"] - t * (d["far"] - d["near"])
    return 1 / (1 / d["far"] + t * (1 / d["near"] - 1 / d["far"]))


def ray_to_z(distance, camera):
    """透视下把到相机的直线距离换成沿视线深度，按像素中心计算。"""
    h, w = distance.shape
    scale = h / 2 / math.tan(math.radians(camera["vertical_fov_deg"]) / 2)
    x = (np.arange(w) + .5 - w / 2) / scale
    y = (np.arange(h) + .5 - h / 2) / scale
    return distance / np.sqrt(1 + x[None, :] ** 2 + y[:, None] ** 2)


# ---- 探针 ----

def measure(camera, point):
    """三维点的（沿视线深度，直线距离），单位同相机。"""
    d = [a - b for a, b in zip(point, camera["position"])]
    return common.dot(d, common.axes(camera)[2]), math.hypot(*d)


def around(t, cell):
    """探针所在像素及其 3×3 邻域的最小、最大值。中心无效时返回 None。"""
    x, y = cell
    if np.isnan(t[y, x]):
        return None
    part = t[max(y - 1, 0):y + 2, max(x - 1, 0):x + 2]
    return np.nanmin(part), np.nanmax(part)


def misfits(t, cells, truth, step):
    """与已知深度不符的探针序号。

    truth 是（应有的 nearness 或 None，沿视线深度）。有单位时逐点比数值，允许差一级灰度；相对深度只比先后次序。
    """
    seen = [around(t, c) for c in cells]
    bad = {i for i, s in enumerate(seen) if s is None}
    for i, (s, (expected, z)) in enumerate(zip(seen, truth)):
        if s is None:
            continue
        if expected is not None:
            if not s[0] - step <= expected <= s[1] + step:
                bad.add(i)
            continue
        for j, (other, (_, far_z)) in enumerate(zip(seen, truth)):
            if other and z < far_z and s[1] < other[0]:
                bad |= {i, j}
    return sorted(bad)


def check_probes(t, step, probes, d, view, size):
    """用已知三维点核对深度的方向、单位和对位。返回（错误、待补原因）。"""
    need(isinstance(probes, list), "SCHEMA_INVALID", "/probes", "须为数组")
    camera, c = view["camera"], view["normalization"]["crop"]
    cells, truth, errors = [], [], []
    for i, p in enumerate(probes):
        need_keys(p, ("label", "world"), f"/probes/{i}")
        need(common.is_vector(p["world"], 3), "SCHEMA_INVALID", f"/probes/{i}/world", "须为三个有限数字")
        at = common.project(camera, size, p["world"])
        z, ray = measure(camera, p["world"])
        if z <= 0 or at is None or not (c["x"] <= at[0] < c["x"] + c["width"] and c["y"] <= at[1] < c["y"] + c["height"]):
            errors.append(error("PARAMETER_INVALID", f"/probes/{i}/world", "探针不在画面的有效内容内"))
            continue
        cells.append((int(at[0]), int(at[1])))
        value = None
        if d["scale"] == "metric":
            value = to_nearness((z if d["measure"] == "z_depth" else ray) * MM[camera["unit"]] / MM[d["unit"]], d)
        truth.append((value, z))
    if errors:
        return errors, []
    if len(set(cells)) < MIN_PROBES:
        return [], [f"不同位置的深度探针不足 {MIN_PROBES} 个"]
    bad = misfits(t, cells, truth, step)
    if bad:
        return [error("CONTROL_MISMATCH", f"/probes/{i}", "图上深度与该点的已知远近不符") for i in bad], []
    # 探针若连翻转后的图也认可，就证明不了方向
    wrong = {"左右镜像": t[:, ::-1], "上下镜像": t[::-1], "旋转 180 度": t[::-1, ::-1], "黑白近远颠倒": 1 - t}
    return [], [f"探针分辨不出{name}，请换位置" for name, x in wrong.items() if not misfits(x, cells, truth, step)]


# ---- 归一 ----

def sample(array, n):
    """按归一参数取最近像素。深度不能插值，否则前后物体之间会出现不存在的中间深度。"""
    c, s = n["crop"], n["scaled_size"]
    x = c["x"] + (2 * np.arange(s["width"], dtype=np.int64) + 1) * c["width"] // (2 * s["width"])
    y = c["y"] + (2 * np.arange(s["height"], dtype=np.int64) + 1) * c["height"] // (2 * s["height"])
    return array[y[:, None], x[None, :]]


def bounds(values, span):
    """有效内容的取值范围。给出 span 时须覆盖全部有效像素，不静默截断。"""
    need(not np.isnan(values).all(), "CONTROL_MISMATCH", "/raw", "有效内容里没有深度")
    low, high = float(np.nanmin(values)), float(np.nanmax(values))
    if span is not None:
        need(common.is_vector(span, 2) and 0 < span[0] < span[1], "PARAMETER_INVALID", "/span", "须为 0 < near < far 的两个数字")
        need(span[0] <= low and high <= span[1], "FIELD_OUT_OF_RANGE", "/span", "归一范围没有覆盖全部有效深度")
        low, high = float(span[0]), float(span[1])
    need(low < high, "NUMERIC_ANOMALY", "/raw", "深度没有变化，无法归一")
    return low, high


def prepare(view, original, source, raw, description, registration, probes, ids, span=None):
    """生成深度条件图。

    source 和 raw 是深度通道原件的归档记录与字节。span 是归一范围，单位同深度，缺省取有效内容的最小、最大值。
    返回值同 R05a。errors 是矛盾，pending 是证据不全，两种情况都不产出条件图。
    """
    try:
        need_keys(ids, control.ID_KEYS, "/ids")
        at = common.moment(ids["created_at"], "/ids/created_at")
        n, size = control.check_view(view, original, at)
        control.check_input(source, raw, view, at)
        camera, d = view["camera"], description
        pending = check_description(d, camera)
        errors, missing = check_source(d, source, view, original, registration)
        pending += missing
        codes, top = open_depth(raw, source)
        actual = {"width": codes.shape[1], "height": codes.shape[0]}
        if actual != size or d["image_size"] not in (None, actual):
            errors.append(error("CONTROL_MISMATCH", "/depth/image_size", "深度图、说明与源视图的尺寸不同"))
        if d["image_size"] is None:
            pending.append("说明中没有深度图尺寸")
        if camera is None:
            pending.append("相机未知，无法核对深度")
        need(d["scale"] != "relative" or span is None, "SCALE_UNKNOWN", "/span", "相对深度没有工程范围")
        if errors or pending:
            return control.nothing(errors, pending)

        t = codes / top
        t = t if d["near_is"] == "white" else 1 - t
        if d["invalid_code"] is not None:
            t = np.where(codes == d["invalid_code"], np.nan, t)
        errors, pending = check_probes(t, 1 / top, probes, d, view, size)
        if errors or pending:
            return control.nothing(errors, pending)

        c = n["crop"]
        window = slice(c["y"], c["y"] + c["height"]), slice(c["x"], c["x"] + c["width"])
        if d["scale"] == "metric":
            z = from_nearness(t, d)
            if d["measure"] == "ray_distance":
                z = ray_to_z(z, camera)
            near, far = bounds(z[window], span)
            shade = (1 / sample(z, n) - 1 / far) / (1 / near - 1 / far)
            transform = "inverse-depth"
        else:
            low, high = bounds(t[window], None)
            near = far = None
            shade = (sample(t, n) - low) / (high - low)
            transform = "linear-code"
        h, w = n["target_size"]["height"], n["target_size"]["width"]
        x0, y0, x1, y1 = control.content_box(n)
        valid = ~np.isnan(shade)
        image, mask = np.zeros((h, w), np.uint8), np.zeros((h, w), np.uint8)
        image[y0:y1, x0:x1] = np.floor(np.where(valid, shade, 0) * 255 + .5).astype(np.uint8)
        mask[y0:y1, x0:x1] = np.where(valid, 255, 0)
        setting = {"origin": "host_channel", "scale": d["scale"], "unit": d["unit"], "near_is": "white", "near": near, "far": far,
                   "export_batch": d["export_batch"], "estimator_weight": None}
        params = {"depth": setting, "transform": transform, "resample": "nearest", "invalid": 0, "padding": 0,
                  "source": {k: d[k] for k in ("near_is", "measure", "curve", "near", "far", "invalid_code")}}
        return control.build("depth", setting, view, source, image, mask, TOOL, params, ids)
    except common.Refused as exc:
        return control.nothing([exc.error])


def recheck(record, asset, png, view, original, source, raw, description, registration, probes):
    """按记录中的归一范围重算并比对，返回错误列表，空表示一致。"""
    try:
        common.check_schema(record, "control")
        common.check_schema(asset, "asset")
        need(record["kind"] == "depth", "CONTROL_MISMATCH", "/control/kind", "不是深度条件图")
        need(record["depth"]["origin"] == "host_channel", "FIELD_UNSUPPORTED", "/control/depth/origin", "本包不处理估计深度")
    except common.Refused as exc:
        return [exc.error]
    ids, s = {k: record[k] for k in control.ID_KEYS}, record["depth"]
    span = [s["near"], s["far"]] if s["scale"] == "metric" else None
    return control.compare(prepare(view, original, source, raw, description, registration, probes, ids, span), record, asset, png)
