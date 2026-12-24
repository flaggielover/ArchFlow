"""R05a/R05b 共用：条件图对源视图和归一记录的核对，以及条件图记录的生成与重算比对。

纯函数，不读写文件，不联网。约定见 packages/B/R05a 与 packages/B/R05b 的 README.md。
"""
from hashlib import sha256
from io import BytesIO

import numpy as np
from PIL import Image
import rfc8785

from packages.B.R04a import common
from packages.B.R04a.common import need

ID_KEYS = ("control_id", "asset_id", "created_at")


def pixels_sha256(array):
    """像素摘要。与 PNG 压缩方式无关，可跨平台比较。"""
    return sha256(array.tobytes()).hexdigest()


def encode(array):
    data = BytesIO()
    Image.fromarray(array).save(data, "PNG")
    return data.getvalue()


def content_box(n):
    """归一图中有效内容的左、上、右、下。其余是留边。"""
    x, y = n["offset"]["x"], n["offset"]["y"]
    return x, y, x + n["scaled_size"]["width"], y + n["scaled_size"]["height"]


def check_view(view, original, at):
    """核对源视图可否用来做条件图，返回归一参数和已归正方向的原图尺寸。"""
    common.check_schema(view, "source_view")
    common.check_schema(original, "asset")
    need(view["verification"]["status"] == "verified" and view["normalization"], "STATE_INCONSISTENT",
         "/view/verification/status", "源视图未核验，不能生成条件图")
    need(view["project_id"] == original["project_id"], "PROJECT_MISMATCH", "/original/project_id", "原件不属于该项目")
    need(view["asset_id"] == original["asset_id"], "CONTROL_MISMATCH", "/original/asset_id", "原件不是该视图的导图")
    need(view["verification"]["registered_sha256"] == original["sha256"], "DIGEST_MISMATCH", "/original/sha256", "原件与登记摘要不符")
    # 归一图和深度图沿用各自记录的权限，原件之后撤回也要拦住
    common.check_rights(original, at)
    w, h = original["pixel_size"]["width"], original["pixel_size"]["height"]
    if (original["exif_orientation"] or 1) >= 5:
        w, h = h, w
    n = {k: v for k, v in view["normalization"].items() if k != "asset_id"}
    c = n["crop"]
    need(c["x"] + c["width"] <= w and c["y"] + c["height"] <= h and n == common.fit(c, n["target_size"]),
         "TRANSFORM_INVALID", "/view/normalization", "归一参数与原图尺寸或取整规则不符")
    return n, {"width": w, "height": h}


def check_input(asset, raw, view, at):
    """核对条件图所用输入文件的记录、归属、摘要和权限。"""
    common.check_schema(asset, "asset")
    need(asset["project_id"] == view["project_id"], "PROJECT_MISMATCH", "/input/project_id", "输入文件不属于该项目")
    need(sha256(raw).hexdigest() == asset["sha256"] and len(raw) == asset["byte_length"],
         "DIGEST_MISMATCH", "/raw", "文件与归档记录不符")
    common.check_rights(asset, at)


def build(kind, setting, view, source, image, mask, tool, params, ids):
    """生成条件图文件、归档记录和 IF 条件图记录。mask 为 255 处有效。"""
    params = {**params, "normalization": view["normalization"], "mask_pixels_sha256": pixels_sha256(mask)}
    png, h, w = encode(image), *image.shape
    asset = {**source, "asset_id": ids["asset_id"], "role": "control", "filename": f"{kind}.png", "media_type": "image/png",
             "sha256": sha256(png).hexdigest(), "byte_length": len(png), "pixel_size": {"width": w, "height": h},
             "exif_orientation": None, "rights": dict(source["rights"]), "created_at": ids["created_at"],
             "origin": {"type": "derived", "parent_asset_id": source["asset_id"], "tool": tool,
                        "params_sha256": sha256(rfc8785.dumps(params)).hexdigest()}}
    record = {"contract": "control", "contract_version": "1.0", "control_id": ids["control_id"], "project_id": view["project_id"],
              "source_view_id": view["source_view_id"], "kind": kind, "asset_id": ids["asset_id"],
              "input_asset_id": source["asset_id"], "processor": tool, "canny": None, "depth": None,
              "created_at": ids["created_at"], kind: setting}
    common.check_schema(asset, "asset")
    common.check_schema(record, "control")
    return {"control": record, "control_asset": asset, "control_png": png, "mask_png": encode(mask), "params": params,
            "errors": [], "pending": []}


def nothing(errors=(), pending=()):
    """没有产出条件图。errors 是矛盾或不可用，pending 是证据不全。"""
    return {"control": None, "control_asset": None, "control_png": None, "mask_png": None, "params": None,
            "errors": list(errors), "pending": list(pending)}


def compare(fresh, control, asset, png):
    """把重算结果与已存条件图比对，返回错误。比较像素，不比较 PNG 文件摘要。"""
    if fresh["control"] is None:
        return fresh["errors"] or [common.error("STATE_INCONSISTENT", None, "证据不全，无法重算")]
    errors = []

    def same(ok, field, message, code="CONTROL_MISMATCH"):
        if not ok:
            errors.append(common.error(code, field, message))

    for f in ("project_id", "source_view_id", "kind", "asset_id", "input_asset_id", "canny", "depth"):
        same(control[f] == fresh["control"][f], f"/control/{f}", "与重算所用的视图、输入或参数不符")
    same(asset["asset_id"] == control["asset_id"] and asset["role"] == "control", "/asset", "归档记录不是这张条件图")
    same(asset["origin"].get("parent_asset_id") == control["input_asset_id"], "/asset/origin", "条件图的来源不是所写输入")
    same(asset["origin"].get("params_sha256") == fresh["control_asset"]["origin"]["params_sha256"],
         "/asset/origin/params_sha256", "参数或掩膜与重算不符")
    same(sha256(png).hexdigest() == asset["sha256"], "/png", "条件图文件与归档记录不符", "DIGEST_MISMATCH")
    try:
        image, _, orientation = common.open_png(png)
    except common.Refused as exc:
        return errors + [exc.error]
    expected, _, _ = common.open_png(fresh["control_png"])
    same(orientation is None and image.mode == expected.mode and image.size == expected.size
         and image.tobytes() == expected.tobytes(), "/png", "像素与重算结果不同")
    return errors
