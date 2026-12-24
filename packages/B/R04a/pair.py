"""R04a/R04b 共用：离线比较两张已核验视图是否用了同一固定相机和同一归一参数。

纯函数，不读写文件，不连接宿主。容差只适合离线数值，约定见同目录 README.md“固定相机比对”。
"""
from fractions import Fraction
import math

from packages.B.R04a import common
from packages.B.R04a.common import error, need

MM = {"mm": Fraction(1), "cm": Fraction(10), "m": Fraction(1000), "in": Fraction("25.4"), "ft": Fraction("304.8")}
# 三个容差都含边界。来自 W710-Prep，不是真实宿主的容差
LENGTH_MM = Fraction("0.001")
ANGLE_DEG = Fraction("1e-9")
DIRECTION = 1e-9


def exact(x):
    """按十进制写法取精确值。浮点相减会让恰好等于容差的数时过时不过。"""
    return Fraction(repr(x))


def usable(view, original, side):
    """核对一侧可否参与比较，返回（归正 EXIF 后的原图宽高、相机三个方向）。"""
    common.check_schema(view, "source_view")
    common.check_schema(original, "asset")
    need(view["project_id"] == original["project_id"], "PROJECT_MISMATCH", f"/{side}/project_id", "视图与原件不属于同一项目")
    need(view["asset_id"] == original["asset_id"], "SOURCE_MISMATCH", f"/{side}/asset_id", "原件不是该视图的导图")
    need(view["verification"]["status"] == "verified", "COMPARISON_INVALID", f"/{side}/verification/status", "视图未核验，不能对照")
    need(view["verification"]["registered_sha256"] == original["sha256"], "DIGEST_MISMATCH", f"/{side}/verification/registered_sha256",
         "原件与登记摘要不符")
    camera = view["camera"]
    need(camera is not None, "COMPARISON_INVALID", f"/{side}/camera", "相机未知，不能当作相同")
    need(view["projection"] != "unknown", "COMPARISON_INVALID", f"/{side}/projection", "投影类型未知，不能当作相同")
    values = [*camera["position"], *camera["target"], *camera["up"]]
    values += [camera[f] for f in ("vertical_fov_deg", "parallel_height") if camera[f] is not None]
    need(all(map(common.is_number, values)), "PARAMETER_INVALID", f"/{side}/camera", "相机数值须为有限数字")
    directions = common.axes(camera)
    need(directions is not None and all(math.isfinite(x) for v in directions for x in v), "PARAMETER_INVALID", f"/{side}/camera",
         "视线长度为零，或与 up 平行")
    w, h = original["pixel_size"]["width"], original["pixel_size"]["height"]
    return ((h, w) if (original["exif_orientation"] or 1) >= 5 else (w, h)), directions


def compare_views(view_a, original_a, view_b, original_b):
    """比较两张视图，返回 IF 错误列表，空表示可作固定相机对照。

    original 是各自导图原件的归档记录，用来取归正方向后的尺寸。
    任一侧不可用时只报该侧问题，位置以 /a 或 /b 开头。都可用时列出全部不同之处，位置相对视图记录。
    """
    sides, errors = [], []
    for side, view, original in (("a", view_a, original_a), ("b", view_b, original_b)):
        try:
            sides.append(usable(view, original, side))
        except common.Refused as exc:
            errors.append(exc.error)
    if errors:
        return errors
    if view_a["project_id"] != view_b["project_id"]:
        return [error("PROJECT_MISMATCH", "/project_id", "两张视图不属于同一项目")]
    (size_a, axes_a), (size_b, axes_b) = sides
    a, b = view_a["camera"], view_b["camera"]

    def same(ok, field, message):
        if not ok:
            errors.append(error("COMPARISON_INVALID", field, message))

    def near(x, y):
        return abs(exact(x) * MM[a["unit"]] - exact(y) * MM[b["unit"]]) <= LENGTH_MM

    same(size_a == size_b, "/original/pixel_size", "归正方向后的原图尺寸不同")
    same(all(map(near, a["position"], b["position"])), "/camera/position", "相机位置不同")
    same(all(abs(x - y) <= DIRECTION for u, v in zip(axes_a, axes_b) for x, y in zip(u, v)), "/camera/direction",
         "视线方向或画面朝上的方向不同")
    if view_a["projection"] != view_b["projection"]:
        same(False, "/projection", "投影类型不同")
    elif view_a["projection"] == "perspective":
        same(abs(exact(a["vertical_fov_deg"]) - exact(b["vertical_fov_deg"])) <= ANGLE_DEG, "/camera/vertical_fov_deg", "纵向视角不同")
    else:
        same(near(a["parallel_height"], b["parallel_height"]), "/camera/parallel_height", "平行投影高度不同")
    for f in ("crop", "scaled_size", "offset", "target_size"):
        same(view_a["normalization"][f] == view_b["normalization"][f], f"/normalization/{f}", "归一参数不同，两图不能逐像素对照")
    return errors
