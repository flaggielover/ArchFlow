"""R04a：把 Rhino 视口说明换算成 IF 相机，再交给共用核验。没有运行过 Rhino。"""
import math

from packages.B.R04a import common
from packages.B.R04a.common import need, need_keys, is_number, is_size, is_vector

UNITS = {"Millimeters": "mm", "Centimeters": "cm", "Meters": "m", "Inches": "in", "Feet": "ft"}
PROJECTIONS = {"parallel": "orthographic", "perspective": "perspective", "two_point": "perspective", None: "unknown"}
KEYS = ("rhino_version", "exporter", "view_name", "view_type", "source_model_sha256", "export_batch", "variant_id",
        "image_size", "projection", "model_unit", "camera_location", "camera_direction", "camera_up", "frustum",
        "half_vertical_angle")
FRUSTUM = ("left", "right", "bottom", "top", "near")


def read_camera(d):
    """返回（IF 相机或 None，不能确定的原因）。值互相矛盾或不全时不猜。"""
    if d["projection"] is None:
        return None, "投影类型未知"
    if d["projection"] == "two_point":
        return None, "两点透视无法用 IF 相机表示"
    if d["model_unit"] not in UNITS:
        return None, "模型单位未知或 IF 不支持"
    f = d["frustum"]
    if f is None or any(d[k] is None for k in ("camera_location", "camera_direction", "camera_up", "image_size")):
        return None, "视口说明缺少相机字段"
    width, height = f["right"] - f["left"], f["top"] - f["bottom"]
    need(width > 0 and height > 0, "PARAMETER_INVALID", "/view/frustum", "视锥宽高须大于 0")
    if max(abs(f["left"] + f["right"]) / width, abs(f["top"] + f["bottom"]) / height) > 1e-6:
        return None, "视锥不对称，可能有镜头偏移"
    if abs(width / height * d["image_size"]["height"] - d["image_size"]["width"]) > 1:
        return None, "视锥与导出图长宽比不同"
    fov = None
    if d["projection"] == "perspective":
        need(f["near"] > 0, "PARAMETER_INVALID", "/view/frustum/near", "近平面距离须大于 0")
        half = math.atan(height / 2 / f["near"])
        # 官方文档没写角度单位。按弧度比较，对不上就不采用
        if d["half_vertical_angle"] is None or abs(d["half_vertical_angle"] - half) > 1e-6:
            return None, "视锥与半角互相印证不了"
        fov = math.degrees(2 * half)
    camera = {"unit": UNITS[d["model_unit"]], "position": list(d["camera_location"]),
              "target": [a + b for a, b in zip(d["camera_location"], d["camera_direction"])],
              "up": list(d["camera_up"]), "vertical_fov_deg": fov, "parallel_height": None if fov else height}
    need(common.axes(camera), "PARAMETER_INVALID", "/view/camera_direction", "视线长度为零或与 up 平行")
    return camera, None


def describe(d):
    """核对视口说明的格式并换算。键须写全，未知填 null。"""
    need_keys(d, KEYS, "/view")
    need(d["projection"] is None or isinstance(d["projection"], str) and d["projection"] in PROJECTIONS,
         "SCHEMA_INVALID", "/view/projection", "须为 parallel、perspective、two_point 或 null")
    need(d["model_unit"] is None or isinstance(d["model_unit"], str), "SCHEMA_INVALID", "/view/model_unit", "须为文本或 null")
    need(d["image_size"] is None or is_size(d["image_size"]), "SCHEMA_INVALID", "/view/image_size", "须为正整数宽高或 null")
    for k in ("camera_location", "camera_direction", "camera_up"):
        need(d[k] is None or is_vector(d[k], 3), "SCHEMA_INVALID", f"/view/{k}", "须为三个有限数字或 null")
    need(d["half_vertical_angle"] is None or is_number(d["half_vertical_angle"]),
         "SCHEMA_INVALID", "/view/half_vertical_angle", "须为有限数字或 null")
    if d["frustum"] is not None:
        need_keys(d["frustum"], FRUSTUM, "/view/frustum")
        need(all(map(is_number, d["frustum"].values())), "SCHEMA_INVALID", "/view/frustum", "须为有限数字")
    camera, unknown = read_camera(d)
    return {"host": {"kind": "rhino", "version": d["rhino_version"], "exporter": d["exporter"], "view_name": d["view_name"],
                     "source_model_sha256": d["source_model_sha256"], "export_batch": d["export_batch"]},
            "view_type": d["view_type"] or "unknown", "projection": PROJECTIONS[d["projection"]], "camera": camera,
            "variant_id": d["variant_id"], "image_size": d["image_size"], "unknown": [unknown] if unknown else []}


def adapt(asset, raw, description, registration, anchors, ids, target, crop=None):
    """返回值同 common.adapt。anchors 的 world 用模型单位。"""
    try:
        view = describe(description)
    except common.Refused as exc:
        return common.refusal(exc)
    return common.adapt(asset, raw, view, registration, anchors, ids, target, crop)
