"""R12b：对一对同尺寸 PNG 一次算出边缘与线段指标。约定见同目录 README.md。

生成图的提取方法与 R05a 一致。参照来自源图还是模型几何，须由调用方写明。不读写文件，不联网，不用 GPU。
"""
import cv2
import numpy as np

from packages.B.R12b.edges import binary, compare_edges
from packages.B.R12b.lines import compare_lines
from packages.B.R04a import common
from packages.B.R05a import edge

KEYS = {"reference_source", "canny", "tolerances_px", "lines"}
LINE_KEYS = {"min_length", "angle_tolerance_deg", "distance_tolerance"}
SOURCES = ("source_canny", "model_geometry")


def content(mask):
    """有效区须为实心矩形，返回左、上、右、下。"""
    ys, xs = np.nonzero(mask)
    if not len(ys):
        raise ValueError("有效区为空")
    x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    if not mask[y0:y1, x0:x1].all():
        raise ValueError("有效区须为实心矩形")
    return x0, y0, x1, y1


def gray(image, box):
    x0, y0, x1, y1 = box
    return cv2.cvtColor(np.ascontiguousarray(image[y0:y1, x0:x1]), cv2.COLOR_RGB2GRAY)


def edges(image, box, canny):
    """只对有效内容做 Canny，留边为假。与 R05a 的 extract 逐像素一致，由自测保证。"""
    x0, y0, x1, y1 = box
    out = np.zeros(image.shape[:2], bool)
    out[y0:y1, x0:x1] = cv2.Canny(gray(image, box), canny["low_threshold"], canny["high_threshold"],
                                  apertureSize=canny["aperture"], L2gradient=canny["l2_gradient"]) > 0
    return out


def straight_lines(image, box):
    """用 OpenCV 的 LSD 检出直线段，返回 N×4 数组，坐标按 IF 的像素约定（像素 i 覆盖 [i, i+1)）。"""
    found = cv2.createLineSegmentDetector().detect(gray(image, box))[0]
    if found is None:
        return np.zeros((0, 4))
    return found.reshape(-1, 4).astype(np.float64) + 0.5 + np.array([box[0], box[1]] * 2)


def load(png, name):
    try:
        image, _, orientation = common.open_png(png)
    except common.Refused as exc:
        raise ValueError(f"{name}：{exc}") from exc
    if orientation not in (None, 1):
        raise ValueError(f"{name} 不应带 EXIF 旋转")
    return image


def compare_images(reference_png, candidate_png, mask_png, settings, reference_lines=None):
    """比较参照与生成图，返回可直接写成 JSON 的字典。

    candidate_png 为与归一图同尺寸的生成图，mask_png 为 R05a 返回的 mask_png。reference_png 由 settings["reference_source"] 决定：
      source_canny    R04a/b 的归一图，边缘和线段都从图上提取。此时 reference_lines 须为 None。
      model_geometry  模型几何投影得到的边缘图，8 位灰度，只含 0 和 255。reference_lines 为同一投影的线段，
                      坐标按归一图像素；没有就传 None，结果中 lines 为 None，不会改用图上检出的线段。
    settings 须写全：reference_source、canny（同 R05a）、tolerances_px（列表）、lines（min_length、angle_tolerance_deg、distance_tolerance）。
    尺寸不同直接拒绝，不自动缩放，因为缩放会改变边缘和容差的含义。
    """
    if (not isinstance(settings, dict) or settings.keys() != KEYS
            or not isinstance(settings["lines"], dict) or settings["lines"].keys() != LINE_KEYS):
        raise ValueError("settings 的字段不符")
    projected = settings["reference_source"] == "model_geometry"
    if settings["reference_source"] not in SOURCES or (reference_lines is not None and not projected):
        raise ValueError("参照来源无效，或与 reference_lines 不符")
    try:
        edge.check_canny(settings["canny"])
    except common.Refused as exc:
        raise ValueError(str(exc)) from exc
    r, c, m = load(reference_png, "参照图"), load(candidate_png, "生成图"), load(mask_png, "掩膜")
    if r.mode != ("L" if projected else "RGB") or c.mode != "RGB" or m.mode != "L":
        raise ValueError("归一图和生成图须为 RGB，几何边缘图和掩膜须为 8 位灰度")
    if not r.size == c.size == m.size:
        raise ValueError("三张图的尺寸须相同")
    mask = binary(np.asarray(m), "掩膜")
    box, r, c = content(mask), np.asarray(r), np.asarray(c)
    if projected:
        reference_edges = binary(r, "几何边缘图")
    else:
        reference_edges, reference_lines = edges(r, box, settings["canny"]), straight_lines(r, box)
    lines = settings["lines"]
    return {"metrics_version": "0.1", "opencv": cv2.__version__, "settings": settings, "content_box": list(box),
            "edges": compare_edges(reference_edges, edges(c, box, settings["canny"]), mask, settings["tolerances_px"]),
            "lines": None if reference_lines is None else compare_lines(
                reference_lines, straight_lines(c, box), lines["min_length"], lines["angle_tolerance_deg"], lines["distance_tolerance"])}
