"""R04b：把 SketchUp 场景说明换算成 IF 相机，再交给共用核验。没有运行过 SketchUp。"""
import math

from packages.B.R04a import common
from packages.B.R04a.common import need, need_keys, is_number, is_size, is_vector

KEYS = ("sketchup_version", "exporter", "scene_name", "view_type", "source_model_sha256", "export_batch", "image_size",
        "viewport_size", "perspective", "is_2d", "aspect_ratio", "eye", "target", "up", "fov", "fov_is_height", "height")
PROJECTIONS = {True: "perspective", False: "orthographic", None: "unknown"}


def read_camera(d):
    """返回（IF 相机或 None，不能确定的原因）。值不全或 IF 表示不了时不猜。"""
    if d["perspective"] is None:
        return None, "投影类型未知"
    if d["perspective"]:
        need(d["height"] is None, "PARAMETER_INVALID", "/view/height", "透视相机不能填平行高度")
        need(d["fov"] is None or 0 < d["fov"] < 180, "PARAMETER_INVALID", "/view/fov", "须在 0 到 180 度之间")
    else:
        need(d["fov"] is None and d["fov_is_height"] is None, "PARAMETER_INVALID", "/view/fov", "平行投影不能填视角")
        need(d["height"] is None or d["height"] > 0, "PARAMETER_INVALID", "/view/height", "须大于 0")
    if d["is_2d"] is None:
        return None, "不知道是否为两点透视或照片匹配"
    if d["is_2d"]:
        return None, "两点透视或照片匹配无法用 IF 相机表示"
    size = ("fov", "fov_is_height") if d["perspective"] else ("height",)
    if any(d[k] is None for k in ("eye", "target", "up", "aspect_ratio", "image_size", "viewport_size", *size)):
        return None, "场景说明缺少相机字段"
    image, port = d["image_size"], d["viewport_size"]
    ratio = d["aspect_ratio"] or port["width"] / port["height"]  # 0 表示跟随视口
    if abs(ratio * image["height"] - image["width"]) > 1:
        return None, "相机与导出图长宽比不同，可能有遮幅"
    fov = d["fov"]
    if d["perspective"] and not d["fov_is_height"]:
        fov = math.degrees(2 * math.atan(math.tan(math.radians(fov) / 2) * image["height"] / image["width"]))
    camera = {"unit": "in", "position": list(d["eye"]), "target": list(d["target"]), "up": list(d["up"]),
              "vertical_fov_deg": fov, "parallel_height": d["height"]}
    need(common.axes(camera), "PARAMETER_INVALID", "/view/target", "视线长度为零或与 up 平行")
    return camera, None


def describe(d):
    """核对场景说明的格式并换算。键须写全，未知填 null。"""
    need_keys(d, KEYS, "/view")
    for k in ("perspective", "is_2d", "fov_is_height"):
        need(d[k] is None or type(d[k]) is bool, "SCHEMA_INVALID", f"/view/{k}", "须为 true、false 或 null")
    for k in ("image_size", "viewport_size"):
        need(d[k] is None or is_size(d[k]), "SCHEMA_INVALID", f"/view/{k}", "须为正整数宽高或 null")
    for k in ("eye", "target", "up"):
        need(d[k] is None or is_vector(d[k], 3), "SCHEMA_INVALID", f"/view/{k}", "须为三个有限数字或 null")
    for k in ("fov", "height", "aspect_ratio"):
        need(d[k] is None or is_number(d[k]), "SCHEMA_INVALID", f"/view/{k}", "须为有限数字或 null")
    need(d["aspect_ratio"] is None or d["aspect_ratio"] >= 0, "PARAMETER_INVALID", "/view/aspect_ratio", "不能为负")
    camera, unknown = read_camera(d)
    return {"host": {"kind": "sketchup", "version": d["sketchup_version"], "exporter": d["exporter"], "view_name": d["scene_name"],
                     "source_model_sha256": d["source_model_sha256"], "export_batch": d["export_batch"]},
            "view_type": d["view_type"] or "unknown", "projection": PROJECTIONS[d["perspective"]], "camera": camera,
            "variant_id": None, "image_size": d["image_size"], "unknown": [unknown] if unknown else []}


def adapt(asset, raw, description, registration, anchors, ids, target, crop=None):
    """返回值同 common.adapt。anchors 的 world 用英寸。"""
    try:
        view = describe(description)
    except common.Refused as exc:
        return common.refusal(exc)
    return common.adapt(asset, raw, view, registration, anchors, ids, target, crop)
