"""R05a：从归一图提取 Canny 边缘条件图，可按记录的阈值重算，可与归一图叠显。约定见同目录 README.md。"""
import cv2
import numpy as np

from packages.B.R04a import common, control
from packages.B.R04a.common import need, need_keys

TOOL = {"name": "archflow-r05a-canny", "version": f"0.1+opencv-{cv2.__version__}"}
PX_CANNY = {"low_threshold": 100, "high_threshold": 200, "aperture": 3, "l2_gradient": False}  # PX 的三臂固定值
MAX_THRESHOLD = 32767  # OpenCV 在 L2 模式下的截断值


def check_canny(p):
    need_keys(p, PX_CANNY, "/canny")
    for f in ("low_threshold", "high_threshold"):
        need(common.is_number(p[f]) and 0 <= p[f] <= MAX_THRESHOLD, "FIELD_OUT_OF_RANGE", f"/canny/{f}", "阈值须在 0 到 32767 之间")
    # OpenCV 遇到两值颠倒会自行交换，那样记录就与实际不符
    need(p["low_threshold"] < p["high_threshold"], "PARAMETER_INVALID", "/canny/low_threshold", "低阈值须小于高阈值")
    need(type(p["aperture"]) is int and p["aperture"] in (3, 5, 7), "PARAMETER_INVALID", "/canny/aperture", "孔径须为 3、5 或 7")
    need(type(p["l2_gradient"]) is bool, "SCHEMA_INVALID", "/canny/l2_gradient", "须为布尔值")


def open_normalized(png, n):
    """读归一图，核对尺寸、留边颜色，返回 RGB 数组。"""
    image, stored, orientation = common.open_png(png)
    need(image.mode == "RGB" and orientation is None and stored == n["target_size"], "CONTROL_MISMATCH", "/normalized",
         "归一图的格式或尺寸与源视图不符")
    rgb = np.asarray(image)
    x0, y0, x1, y1 = control.content_box(n)
    outside = np.ones(rgb.shape[:2], bool)
    outside[y0:y1, x0:x1] = False
    need((rgb[outside] == common.BACKGROUND).all(), "TRANSFORM_INVALID", "/normalized", "留边位置与归一参数不符")
    return rgb


def extract(view, original, normalized, normalized_png, canny, ids):
    """生成边缘条件图。

    view 是已核验的源视图，original 和 normalized 是导图原件与归一图的归档记录。
    返回 control、control_asset、control_png、mask_png、params、errors、pending。不通过时前五项为 None。
    """
    try:
        need_keys(ids, control.ID_KEYS, "/ids")
        at = common.moment(ids["created_at"], "/ids/created_at")
        n, _ = control.check_view(view, original, at)
        check_canny(canny)
        control.check_input(normalized, normalized_png, view, at)
        need(normalized["role"] == "normalized" and normalized["asset_id"] == view["normalization"]["asset_id"]
             and normalized["origin"].get("parent_asset_id") == original["asset_id"],
             "CONTROL_MISMATCH", "/normalized/asset_id", "不是该视图的归一图")
        rgb = open_normalized(normalized_png, n)
        x0, y0, x1, y1 = control.content_box(n)
        # 只对有效内容计算。连留边一起算，会在内容边界多出一圈假边
        gray = cv2.cvtColor(np.ascontiguousarray(rgb[y0:y1, x0:x1]), cv2.COLOR_RGB2GRAY)
        edges = np.zeros(rgb.shape[:2], np.uint8)
        edges[y0:y1, x0:x1] = cv2.Canny(gray, canny["low_threshold"], canny["high_threshold"],
                                        apertureSize=canny["aperture"], L2gradient=canny["l2_gradient"])
        mask = np.zeros_like(edges)
        mask[y0:y1, x0:x1] = 255
        params = {"canny": dict(canny), "gray": "opencv-rgb2gray", "padding": 0}
        return control.build("canny", dict(canny), view, normalized, edges, mask, TOOL, params, ids)
    except common.Refused as exc:
        return control.nothing([exc.error])


def recheck(record, asset, png, view, original, normalized, normalized_png):
    """按记录中的阈值重算并比对，返回错误列表，空表示一致。"""
    try:
        common.check_schema(record, "control")
        common.check_schema(asset, "asset")
        need(record["kind"] == "canny", "CONTROL_MISMATCH", "/control/kind", "不是边缘条件图")
    except common.Refused as exc:
        return [exc.error]
    ids = {k: record[k] for k in control.ID_KEYS}
    return control.compare(extract(view, original, normalized, normalized_png, record["canny"], ids), record, asset, png)


def overlay(normalized_png, control_png):
    """把边缘涂成红色叠在调淡的归一图上，供人工核对对齐。两图尺寸须相同。"""
    base, edges = common.open_png(normalized_png)[0].convert("RGB"), common.open_png(control_png)[0]
    need(base.size == edges.size and edges.mode == "L", "CONTROL_MISMATCH", "/control_png", "条件图与归一图尺寸或格式不符")
    out = 255 - (255 - np.asarray(base)) // 2
    out[np.asarray(edges) > 0] = (255, 0, 0)
    return control.encode(out)
