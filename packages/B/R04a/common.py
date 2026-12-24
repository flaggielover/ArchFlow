"""R04a/R04b 共用：离线核验一张导图，并归一到指定尺寸。

纯函数，不读写文件，不连接宿主。宿主字段怎样换算由各自的适配模块负责。约定见同目录 README.md。
"""
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path

from jsonschema import Draft202012Validator
import PIL
from PIL import Image, ImageOps
from referencing import Registry, Resource
import rfc8785

SCHEMAS = {p.name.split(".")[0]: json.loads(p.read_text("utf8"))
           for p in (Path(__file__).resolve().parents[3] / "contracts" / "v1" / "schemas").glob("*.schema.json")}
REGISTRY = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in SCHEMAS.values())
MAX_PIXELS = 24_000_000  # 与 R16c 的上传上限相同
TOLERANCE = 1.0  # 归一图像素。IF 暂定值，待 Q07 确认
MIN_SPREAD = 4.0  # 归一图像素，理由见 README“定位点”
BACKGROUND = (255, 255, 255)
VIEW_KEYS = {"host", "view_type", "projection", "camera", "variant_id", "image_size", "unknown"}


class Refused(Exception):
    """输入本身不可用，不产出任何记录。"""

    def __init__(self, code, field, message, stage="validate"):
        super().__init__(message)
        self.error = error(code, field, message, stage)


def error(code, field, message, stage="validate"):
    """IF 统一错误。消息不回显输入值。"""
    return {"code": code, "field": field, "message": message, "stage": stage, "retryable": False}


def need(ok, code, field, message):
    if not ok:
        raise Refused(code, field, message)


def need_keys(value, keys, field):
    need(isinstance(value, dict) and value.keys() == set(keys), "SCHEMA_INVALID", field,
         "须且只能包含 " + "、".join(sorted(keys)) + "，未知填 null")


def is_number(x):
    return type(x) in (int, float) and math.isfinite(x)


def is_vector(value, n):
    return isinstance(value, (list, tuple)) and len(value) == n and all(map(is_number, value))


def is_size(value):
    return (isinstance(value, dict) and value.keys() == {"width", "height"}
            and all(type(v) is int and v >= 1 for v in value.values()))


def moment(text, field):
    try:
        t = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        t = None
    need(t and t.tzinfo, "SCHEMA_INVALID", field, "须为带时区的时间")
    return t


# ---- 图像 ----

def open_png(raw):
    """读 PNG。返回（已归正方向的图、存储栅格尺寸、EXIF 方向或 None）。"""
    need(raw.startswith(b"\x89PNG\r\n\x1a\n"), "MEDIA_UNSUPPORTED", "/raw", "只接收 PNG")
    try:
        with Image.open(BytesIO(raw), formats=["PNG"]) as im:
            need(im.width * im.height <= MAX_PIXELS, "MEDIA_UNSUPPORTED", "/raw", "像素总数超过上限")
            need(not getattr(im, "is_animated", False), "MEDIA_UNSUPPORTED", "/raw", "不接收动画")
            # 16 位灰度多为深度图，转成 8 位会丢数据，留给 R05b
            need(im.mode in ("1", "L", "LA", "P", "RGB", "RGBA"), "MEDIA_UNSUPPORTED", "/raw", "不接收 16 位灰度图")
            im.load()
            orientation = im.getexif().get(274)
            need(orientation is None or orientation in range(1, 9), "ASSET_CORRUPT", "/raw", "EXIF 方向无效")
            stored = {"width": im.width, "height": im.height}
            return ImageOps.exif_transpose(im), stored, orientation
    except (Image.DecompressionBombError, OSError, SyntaxError, ValueError, TypeError, IndexError, OverflowError) as exc:
        raise Refused("ASSET_CORRUPT", "/raw", "PNG 无法完整解码") from exc


def render(image, n):
    """按归一参数生成标准图。先裁切再缩放，免得插值混入裁切区以外的像素。"""
    c, s, o, t = n["crop"], n["scaled_size"], n["offset"], n["target_size"]
    part = image.crop((c["x"], c["y"], c["x"] + c["width"], c["y"] + c["height"]))
    if "A" in part.getbands() or "transparency" in image.info:
        part = part.convert("RGBA")
        part = Image.alpha_composite(Image.new("RGBA", part.size, BACKGROUND + (255,)), part)
    part = part.convert("RGB").resize((s["width"], s["height"]), Image.Resampling.LANCZOS)
    out = Image.new("RGB", (t["width"], t["height"]), BACKGROUND)
    out.paste(part, (o["x"], o["y"]))
    data = BytesIO()
    out.save(data, "PNG")
    return data.getvalue()


# ---- 归一映射 ----

def fit(crop, target):
    """等比放入目标尺寸。用整数算，0.5 进位；留边的单数像素放右侧或下侧。"""
    cw, ch, tw, th = crop["width"], crop["height"], target["width"], target["height"]
    if tw * ch <= th * cw:
        sw, sh = tw, (2 * ch * tw + cw) // (2 * cw)
    else:
        sw, sh = (2 * cw * th + ch) // (2 * ch), th
    need(sw and sh, "TRANSFORM_INVALID", "/target", "长宽比过大，缩放后不足 1 像素")
    return {"crop": dict(crop), "scaled_size": {"width": sw, "height": sh},
            "offset": {"x": (tw - sw) // 2, "y": (th - sh) // 2}, "target_size": dict(target)}


def forward(n, p):
    """原图坐标到归一图坐标。原图指已归正 EXIF 方向的图。"""
    c, s, o = n["crop"], n["scaled_size"], n["offset"]
    return ((p[0] - c["x"]) * s["width"] / c["width"] + o["x"],
            (p[1] - c["y"]) * s["height"] / c["height"] + o["y"])


def inverse(n, p):
    """归一图坐标到原图坐标。留边里的点也会算出数值，使用前先用 locate 判断。"""
    c, s, o = n["crop"], n["scaled_size"], n["offset"]
    return ((p[0] - o["x"]) * c["width"] / s["width"] + c["x"],
            (p[1] - o["y"]) * c["height"] / s["height"] + c["y"])


def locate(n, p):
    """归一图上的点在哪：content 有对应原图，padding 是留边，outside 在画布外。边界算在内。"""
    s, o, t = n["scaled_size"], n["offset"], n["target_size"]
    if not (0 <= p[0] <= t["width"] and 0 <= p[1] <= t["height"]):
        return "outside"
    inside = o["x"] <= p[0] <= o["x"] + s["width"] and o["y"] <= p[1] <= o["y"] + s["height"]
    return "content" if inside else "padding"


# ---- 投影 ----

def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def unit(v):
    length = math.hypot(*v)
    return tuple(x / length for x in v) if length else None


def axes(camera):
    """相机的右、上、前三个单位向量。视线长度为零或与 up 平行时返回 None。"""
    front = unit([t - p for t, p in zip(camera["target"], camera["position"])])
    up = unit(camera["up"])
    side = front and up and cross(front, up)
    if not side or math.hypot(*side) < 1e-9:
        return None
    right = unit(side)
    return right, cross(right, front), front


def project(camera, size, point):
    """三维点到原图坐标，单位同 camera.unit。透视下在相机背后时返回 None。"""
    right, up, front = axes(camera)
    d = [a - b for a, b in zip(point, camera["position"])]
    if camera["vertical_fov_deg"] is None:
        scale = size["height"] / camera["parallel_height"]
    else:
        depth = dot(d, front)
        if depth <= 0:
            return None
        scale = size["height"] / 2 / math.tan(math.radians(camera["vertical_fov_deg"]) / 2) / depth
    return size["width"] / 2 + scale * dot(d, right), size["height"] / 2 - scale * dot(d, up)


# ---- 核验 ----

def spread(points):
    """点集在最窄方向上的宽度。共线时为 0。"""
    widths = []
    for i, a in enumerate(points):
        for b in points[i + 1:]:
            along = unit((b[0] - a[0], b[1] - a[1]))
            if along:
                offsets = [along[0] * p[1] - along[1] * p[0] for p in points]
                widths.append(max(offsets) - min(offsets))
    return min(widths, default=0.0)


def distinct(points):
    kept = []
    for p in points:
        if all(math.dist(p, q) >= MIN_SPREAD for q in kept):
            kept.append(p)
    return len(kept)


def check_anchors(anchors, n, size, camera):
    """返回（IF 定位点数组、错误、待补原因）。anchors 的坐标格式已核过。"""
    c = n["crop"]
    out, errors, pending = [], [], []
    for i, a in enumerate(anchors):
        x, y = a["source"]
        if not (0 <= x <= size["width"] and 0 <= y <= size["height"]):
            errors.append(error("TRANSFORM_INVALID", f"/anchors/{i}/source", "定位点在原图之外"))
        elif not (c["x"] <= x <= c["x"] + c["width"] and c["y"] <= y <= c["y"] + c["height"]):
            errors.append(error("TRANSFORM_INVALID", f"/anchors/{i}/source", "定位点在裁切区之外"))
        out.append({"label": a["label"], "source": [x, y], "normalized": list(forward(n, (x, y)))})
    points = [a["normalized"] for a in out]
    if len(out) < 4:
        pending.append("定位点不足 4 个")
    elif distinct(points) < 4:
        errors.append(error("TRANSFORM_INVALID", "/anchors", "不同位置的定位点不足 4 个"))
    elif spread(points) < MIN_SPREAD:
        errors.append(error("TRANSFORM_INVALID", "/anchors", "定位点几乎在一条直线上，无法判断镜像"))
    if camera is None:
        pending.append("相机未知，未核对方向")
        return out, errors, pending
    for i, a in enumerate(anchors):
        if a["world"] is None:
            pending.append(f"第 {i + 1} 个定位点没有三维坐标，未核对方向")
            continue
        p = project(camera, size, a["world"])
        if p is None:
            errors.append(error("TRANSFORM_INVALID", f"/anchors/{i}/world", "定位点在相机背后"))
        elif max(abs(u - v) for u, v in zip(forward(n, p), points[i])) > TOLERANCE:
            errors.append(error("TRANSFORM_INVALID", f"/anchors/{i}/source", "图上位置与相机投影不符"))
    return out, errors, pending


def check_registration(registration, asset, host):
    """核对导出时的登记。返回（错误、待补原因）。"""
    if registration is None:
        return [], ["缺少导出时的摘要登记"]
    need_keys(registration, ("ref", "sha256", "registered_at", "view_name", "export_batch"), "/registration")
    errors = []
    if registration["sha256"] != asset["sha256"]:
        errors.append(error("DIGEST_MISMATCH", "/registration/sha256", "原件与登记摘要不符"))
    if moment(registration["registered_at"], "/registration/registered_at") >= moment(asset["created_at"], "/asset/created_at"):
        errors.append(error("STATE_INCONSISTENT", "/registration/registered_at", "登记不早于导入，不能作为预登记"))
    for f in ("view_name", "export_batch"):
        if registration[f] is None or registration[f] != host[f]:
            errors.append(error("SOURCE_MISMATCH", f"/registration/{f}", "登记的视图或批次与说明不符"))
    return errors, []


def check_rights(asset, at):
    r = asset["rights"]
    ends = [moment(r[f], f"/asset/rights/{f}") for f in ("expires_at", "revoked_at") if r[f]]
    need(r["local_use"] == "allowed" and all(at < e for e in ends), "AUTH_DENIED", "/asset/rights", "没有本地使用许可，或已到期、撤回")


def check_schema(record, name):
    """用冻结的 IF Schema 核对产出的记录。"""
    for e in Draft202012Validator(SCHEMAS[name], registry=REGISTRY).iter_errors(record):
        raise Refused("SCHEMA_INVALID", f"/{name}" + "".join(f"/{p}" for p in e.absolute_path), "不符合 IF 1.0.1")


def refusal(exc):
    return {"source_view": None, "normalized_asset": None, "normalized_png": None, "errors": [exc.error], "pending": []}


def adapt(asset, raw, view, registration, anchors, ids, target, crop=None):
    """核验并归一一张导图。

    返回 source_view、normalized_asset、normalized_png、errors、pending。
    输入不可用时三个产物都为 None。证据矛盾为 rejected，证据不全为 pending，都齐才是 verified。
    """
    try:
        return _adapt(asset, raw, view, registration, anchors, ids, target, crop)
    except Refused as exc:
        return refusal(exc)


def _adapt(asset, raw, view, registration, anchors, ids, target, crop):
    check_schema(asset, "asset")
    need_keys(view, VIEW_KEYS, "/view")
    need_keys(ids, ("source_view_id", "normalized_asset_id", "created_at"), "/ids")
    check_rights(asset, moment(ids["created_at"], "/ids/created_at"))
    need(asset["role"] == "original", "SOURCE_MISMATCH", "/asset/role", "须为原件")
    need(sha256(raw).hexdigest() == asset["sha256"] and len(raw) == asset["byte_length"],
         "DIGEST_MISMATCH", "/raw", "文件与归档记录不符")
    image, stored, orientation = open_png(raw)
    need(stored == asset["pixel_size"] and orientation == asset["exif_orientation"],
         "ASSET_CORRUPT", "/asset", "尺寸或 EXIF 方向与归档记录不符")
    size = {"width": image.width, "height": image.height}

    crop = {"x": 0, "y": 0, **size} if crop is None else crop
    need(isinstance(crop, dict) and crop.keys() == {"x", "y", "width", "height"} and all(type(v) is int for v in crop.values()),
         "SCHEMA_INVALID", "/crop", "须为整数 x、y、width、height")
    need(crop["x"] >= 0 and crop["y"] >= 0 and crop["width"] >= 1 and crop["height"] >= 1
         and crop["x"] + crop["width"] <= size["width"] and crop["y"] + crop["height"] <= size["height"],
         "TRANSFORM_INVALID", "/crop", "裁切区超出原图")
    need(is_size(target) and target["width"] * target["height"] <= MAX_PIXELS, "SCHEMA_INVALID", "/target", "目标尺寸无效")
    need(isinstance(anchors, list), "SCHEMA_INVALID", "/anchors", "须为数组")
    for i, a in enumerate(anchors):
        need_keys(a, ("label", "source", "world"), f"/anchors/{i}")
        need(is_vector(a["source"], 2), "SCHEMA_INVALID", f"/anchors/{i}/source", "须为两个有限数字")
        need(a["world"] is None or is_vector(a["world"], 3), "SCHEMA_INVALID", f"/anchors/{i}/world", "须为三个有限数字或 null")

    errors, pending = check_registration(registration, asset, view["host"])
    pending += view["unknown"]
    camera = view["camera"]
    if view["image_size"] is None:
        pending.append("说明中没有导出尺寸")
    elif view["image_size"] != size:
        errors.append(error("SOURCE_MISMATCH", "/view/image_size", "图像尺寸与导出说明不符"))
    n = fit(crop, target)
    points, bad, missing = check_anchors(anchors, n, size, camera)
    errors += bad
    pending += missing

    png = derived = None
    if not errors:
        png = render(image, n)
        params = {**n, "exif_orientation": orientation, "background": list(BACKGROUND), "resample": "lanczos"}
        derived = {**asset, "asset_id": ids["normalized_asset_id"], "role": "normalized", "filename": "normalized.png",
                   "media_type": "image/png", "sha256": sha256(png).hexdigest(), "byte_length": len(png),
                   "pixel_size": dict(target), "exif_orientation": None, "created_at": ids["created_at"],
                   "rights": dict(asset["rights"]),
                   "origin": {"type": "derived", "parent_asset_id": asset["asset_id"],
                              "tool": {"name": "archflow-r04-normalize", "version": f"0.1+pillow-{PIL.__version__}"},
                              "params_sha256": sha256(rfc8785.dumps(params)).hexdigest()}}
        check_schema(derived, "asset")
    status = "rejected" if errors else "pending" if pending else "verified"
    reasons = [e["message"] for e in errors] or pending
    record = {"contract": "source_view", "contract_version": "1.0", "source_view_id": ids["source_view_id"],
              "project_id": asset["project_id"], "asset_id": asset["asset_id"], "view_type": view["view_type"],
              "projection": view["projection"], "host": view["host"], "variant_id": view["variant_id"], "camera": camera,
              # 被拒时不留变换和定位点，避免下游误用
              "normalization": None if errors else {"asset_id": ids["normalized_asset_id"], **n},
              "anchors": [] if errors else points,
              "verification": {"status": status, "registered_sha256": registration and registration["sha256"],
                               "registration_ref": registration and registration["ref"],
                               "reason": "；".join(dict.fromkeys(reasons))[:4000] or None},
              "created_at": ids["created_at"]}
    check_schema(record, "source_view")
    return {"source_view": record, "normalized_asset": derived, "normalized_png": png, "errors": errors, "pending": pending}
