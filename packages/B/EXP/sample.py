"""自制住宅输入：按固定几何逐像素求交，生成标准图、边缘图、深度图和对应的 IF 记录。

全部由本文件的数字算出，不含任何真实项目、宿主导图或他人素材。运行前在 CPU 上生成一次并入库，
执行端只读成品，不需要 OpenCV。条件图沿用 R05a、R05b 的实现。
"""
import argparse
import json
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image

from packages.B.EXP.config import INPUTS, pixels_sha256
from packages.B.R04a import common, fixtures as fx
from packages.B.R05a import edge
from packages.B.R05b import depth

FAMILY = "house-demo-01"
# 编号后缀 -> 源图宽高、竖向视角、目标边长、固定编号的后缀。
# pad512 是 4:3 源图放进 512 方图，上下各留 64 像素，与 PR #54 的输入格式一致；1024 是方形全幅
VIEWS = {"pad512": ((2048, 1536), 32.0, 512, "pad512"), "1024": ((2048, 2048), 42.0, 1024, "1024")}
NEAR, FAR = 8000.0, 80000.0
RIGHTS = "SELF-MADE-HOUSE-DEMO-01"
AT = "2026-12-25T16:00:00Z"
CAMERA = {"unit": "mm", "position": [-9000.0, -17000.0, 4200.0], "target": [5600.0, 3800.0, 3000.0], "up": [0.0, 0.0, 1.0],
          "parallel_height": None}
# 最小角、最大角、颜色。单位毫米，南立面在 y=0，西立面在 x=0
BOXES = [
    ((0, 0, 0), (11000, 9000, 3300), (206, 202, 194)),            # 首层
    ((0, 1200, 3300), (8200, 9000, 6300), (226, 223, 216)),       # 二层，南侧退台
    ((-450, 750, 6300), (8650, 9450, 6620), (92, 94, 98)),        # 屋顶挑檐
    ((8200, 0, 3300), (11000, 150, 4250), (170, 172, 174)),       # 露台栏板
    ((5000, -1700, 2650), (8000, 0, 2870), (92, 94, 98)),         # 门廊雨棚
    ((5100, -1600, 0), (5320, -1380, 2650), (120, 116, 110)),     # 门廊柱
    ((7680, -1600, 0), (7900, -1380, 2650), (120, 116, 110)),
]
GLASS, DOOR = (62, 80, 98), (112, 74, 48)
# 立面名、该面的坐标、水平范围、高度范围、颜色。只改颜色，不改几何
OPENINGS = [
    ("y", 0, (900, 3900), (700, 2600), GLASS), ("y", 0, (5900, 7000), (0, 2300), DOOR), ("y", 0, (8900, 10400), (900, 2400), GLASS),
    ("y", 1200, (900, 3300), (4100, 5700), GLASS), ("y", 1200, (4700, 7300), (4100, 5700), GLASS),
    ("x", 0, (1800, 4200), (900, 2500), GLASS), ("x", 0, (6000, 7600), (900, 2500), GLASS),
    ("x", 0, (2600, 5000), (4200, 5600), GLASS), ("x", 0, (6400, 7800), (4200, 5600), GLASS),
]
SUN = np.array(common.unit((-0.35, -0.75, 0.62)))
ANCHORS = [("首层南西角", (0, 0, 0)), ("雨棚南东角", (8000, -1700, 2870)), ("屋顶南西角", (-450, 750, 6620)), ("屋顶南东角", (8650, 750, 6620)),
           ("首层南东角", (11000, 0, 0))]
PROBES = [("南墙", (4500, 0, 500)), ("西墙", (0, 5200, 2800)), ("二层南墙", (4000, 1200, 5000)), ("地面近处", (-1000, -3500, 0)),
          ("地面远处", (13000, -2000, 0)), ("栏板", (9800, 0, 3900))]


def cast(origin, ray):
    """射线与全部体块的最近交点。返回（射线参数，体块序号，法线轴）。打不到为无穷。"""
    best = np.full(ray.shape[:-1], np.inf)
    which, axis = np.full(best.shape, -1), np.zeros(best.shape, int)
    safe = np.where(np.abs(ray) < 1e-12, 1e-12, ray)
    for i, (low, high, _) in enumerate(BOXES):
        a, b = (np.array(low) - origin) / safe, (np.array(high) - origin) / safe
        enter, leave = np.minimum(a, b), np.maximum(a, b)
        t = enter.max(axis=-1)
        hit = (t <= leave.min(axis=-1)) & (t > 1e-6) & (t < best)
        best, which, axis = np.where(hit, t, best), np.where(hit, i, which), np.where(hit, enter.argmax(axis=-1), axis)
    return best, which, axis


def camera(view):
    return {**CAMERA, "vertical_fov_deg": VIEWS[view][1]}


def render(view, width, height):
    """返回（RGB 图，沿视线深度，面编号）。天空的深度为 nan。同一平面上的洞口另有编号。"""
    right, up, front = (np.array(v) for v in common.axes(camera(view)))
    k = 2 * np.tan(np.radians(VIEWS[view][1]) / 2) / height
    x, y = (np.arange(width) + .5 - width / 2) * k, (height / 2 - np.arange(height) - .5) * k
    ray = front + x[None, :, None] * right + y[:, None, None] * up  # 沿视线分量为 1，参数即沿视线深度
    eye = np.array(CAMERA["position"])
    z, which, axis = cast(eye, ray)
    ground = np.where(ray[..., 2] < -1e-9, -eye[2] / np.minimum(ray[..., 2], -1e-9), np.inf)
    ground[ground > 75000] = np.inf
    on_ground = ground < z
    z = np.minimum(z, ground)
    seen = np.isfinite(z)
    point = eye + np.where(seen, z, 0)[..., None] * ray

    base = np.array([c for *_, c in BOXES], float)[which]
    base[on_ground] = (150, 158, 138)
    normal = np.zeros(ray.shape)
    np.put_along_axis(normal, axis[..., None], -np.sign(np.take_along_axis(ray, axis[..., None], -1)), -1)
    normal[on_ground] = (0, 0, 1)
    face = np.where(seen, np.where(on_ground, 1, 2 + which * 3 + axis), 0)
    for i, (name, at, (u0, u1), (v0, v1), colour) in enumerate(OPENINGS):
        n, u = (1, 0) if name == "y" else (0, 1)
        on = seen & ~on_ground & (np.abs(point[..., n] - at) < 1) & (point[..., u] >= u0) & (point[..., u] <= u1)
        on &= (point[..., 2] >= v0) & (point[..., 2] <= v1)
        base[on], face[on] = colour, 100 + i
    lit = np.clip(normal @ SUN, 0, None)
    blocked = np.isfinite(cast(point + normal * 5, np.broadcast_to(SUN, ray.shape))[0])
    rgb = base * (0.55 + 0.5 * np.where(blocked, 0, lit))[..., None]
    sky = np.linspace(0, 1, height)[:, None, None] * np.array([40, 26, 10]) + np.array([176, 200, 226])
    rgb = np.where(seen[..., None], rgb, sky)
    return np.clip(np.floor(rgb + .5), 0, 255).astype(np.uint8), np.where(seen, z, np.nan), face


def structure(view, normalization):
    """参照边：相邻像素分属不同的面即为边。来自几何，不经过 Canny，也不含阴影，供评价用，不送给模型。留边为 0。"""
    scaled, offset, target = (normalization[k] for k in ("scaled_size", "offset", "target_size"))
    face = render(view, scaled["width"], scaled["height"])[2]
    line = np.zeros(face.shape, np.uint8)
    line[:, :-1][face[:, :-1] != face[:, 1:]] = 255
    line[:-1][face[:-1] != face[1:]] = 255
    out = np.zeros((target["height"], target["width"]), np.uint8)
    out[offset["y"]:offset["y"] + line.shape[0], offset["x"]:offset["x"] + line.shape[1]] = line
    return out


def record(raw, asset_id, size):
    """自制图可以外传：没有第三方内容，也不来自真实项目。"""
    asset = fx.archived(raw, size)
    return {**asset, "asset_id": asset_id, "project_id": "prj_expdemo0001",
            "origin": {"type": "upload", "declared_source": "packages/B/EXP/sample.py 自制"},
            "rights": {**asset["rights"], "external_processing": "allowed", "authorization_ref": RIGHTS}}


def sample_id(name):
    return f"{FAMILY}-{name}"


def build(name):
    """返回 {文件名: 字节}、IF 记录和条件图参数。"""
    source_size, _, target, tag = VIEWS[name]
    rgb, z, _ = render(name, *source_size)
    size = {"width": source_size[0], "height": source_size[1]}
    source_png = fx.png(Image.fromarray(rgb))
    codes = np.where(np.isnan(z), 0, np.rint((FAR - np.nan_to_num(z, nan=FAR)) / (FAR - NEAR) * 65535)).astype(np.uint16)
    depth_raw = fx.png(Image.fromarray(codes))
    original = record(source_png, f"ast_expdemosource{tag}", source_size)
    host = {"kind": "other", "version": None, "exporter": None, "view_name": "自制南西透视", "source_model_sha256": None,
            "export_batch": "SELF-MADE-01"}
    view = {"host": host, "view_type": "perspective", "projection": "perspective", "camera": camera(name), "variant_id": None,
            "image_size": size, "unknown": []}
    points = [{"label": n, "source": list(common.project(camera(name), size, p)), "world": list(map(float, p))} for n, p in ANCHORS]
    register = lambda raw: {**fx.registered(raw), "view_name": host["view_name"], "export_batch": host["export_batch"]}
    ids = {"source_view_id": f"viw_expdemo{tag}", "normalized_asset_id": f"ast_expdemonorm{tag}", "created_at": AT}
    made = common.adapt(original, source_png, view, register(source_png), points, ids, {"width": target, "height": target})
    if made["errors"] or made["pending"]:
        raise SystemExit(f"自制导图未通过 R04a 核对：{made['errors'] or made['pending']}")
    view, norm, norm_png = made["source_view"], made["normalized_asset"], made["normalized_png"]
    canny = edge.extract(view, original, norm, norm_png, edge.PX_CANNY,
                         {"control_id": f"ctl_expdemocanny{tag}", "asset_id": f"ast_expdemocanny{tag}", "created_at": AT})
    source = record(depth_raw, f"ast_expdemodepraw{tag}", source_size)
    said = {"view_name": host["view_name"], "export_batch": host["export_batch"], "source_model_sha256": None, "variant_id": None,
            "image_size": size, "scale": "metric", "unit": "mm", "near": NEAR, "far": FAR, "near_is": "white", "measure": "z_depth",
            "curve": "linear", "invalid_code": 0}
    near = depth.prepare(view, original, source, depth_raw, said, register(depth_raw),
                         [{"label": n, "world": list(map(float, p))} for n, p in PROBES],
                         {"control_id": f"ctl_expdemodepth{tag}", "asset_id": f"ast_expdemodepth{tag}", "created_at": AT})
    for title, r in (("边缘", canny), ("深度", near)):
        if r["errors"] or r["pending"]:
            raise SystemExit(f"{title}条件图未通过核对：{r['errors'] or r['pending']}")
    project = {"contract": "project", "contract_version": "1.0", "project_id": "prj_expdemo0001", "name": "自制住宅（实验框架）",
               "status": "active", "created_at": AT, "updated_at": AT}
    brief = {"contract": "design_brief", "contract_version": "1.0", "design_brief_id": f"brf_expdemo{tag}", "version": 1,
             "project_id": "prj_expdemo0001", "template": {"template_id": "residential", "version": 1}, "subject": "两层住宅",
             "site": "平整场地", "view": "perspective", "projection": "perspective",
             "camera": {"mode": "source", "azimuth": None, "elevation": None, "focal35": None}, "source_view_id": f"viw_expdemo{tag}",
             "materials": [{"part": "外墙", "finish": "浅灰砖"}], "light": "diffuse", "weather": "overcast", "style": "建筑写实",
             "preserve": ["门窗位置", "屋顶轮廓"], "height": {"value": 6.62, "unit": "m"}, "avoid": None, "created_at": AT}
    sample = {"contract": "experiment_sample", "contract_version": "1.0", "sample_id": sample_id(name), "family_id": FAMILY,
              "split": "development", "source_sha256": original["sha256"], "standard_sha256": norm["sha256"],
              "source_view_ref": f"viw_expdemo{tag}", "rights_ref": RIGHTS, "external_allowed": True, "expires_at": None,
              "withdrawn_at": None}
    records = [project, original, source, norm, canny["control_asset"], near["control_asset"], view, brief, canny["control"],
               near["control"], sample]
    files = {"normalized.png": norm_png, "mask.png": canny["mask_png"], "canny.png": canny["control_png"], "depth.png": near["control_png"],
             "structure.png": fx.png(Image.fromarray(structure(name, view["normalization"])))}
    return files, records, {"canny": canny["params"], "depth": near["params"]}


def manifest(name, files, records, params):
    pick = {r["contract"]: r for r in records}
    controls = {r["kind"]: r["control_id"] for r in records if r["contract"] == "control"}
    entries = {}
    target = VIEWS[name][2]
    for filename, raw in files.items():
        entries[filename] = {"sha256": sha256(raw).hexdigest(), "bytes": len(raw), "pixels_sha256": pixels_sha256(raw)}
    return {"schema": "exp-sample 0.1", "sample_id": sample_id(name), "size": [target, target], "synthetic_geometry": True,
            "project_id": "prj_expdemo0001", "source_view_id": pick["source_view"]["source_view_id"], "input_asset_id": pick["source_view"]["normalization"]["asset_id"],
            "brief_ref": {"design_brief_id": pick["design_brief"]["design_brief_id"], "version": 1}, "external_allowed": True, "rights_ref": RIGHTS,
            "files": entries, "controls": controls, "control_params": params, "records": records}


def main():
    argparse.ArgumentParser(description="重新生成自制输入，覆盖仓库中的样本目录").parse_args()
    for name in VIEWS:
        files, records, params = build(name)
        folder = INPUTS / sample_id(name)
        folder.mkdir(parents=True, exist_ok=True)
        for filename, raw in files.items():
            (folder / filename).write_bytes(raw)
        text = json.dumps(manifest(name, files, records, params), ensure_ascii=False, indent=1, sort_keys=True) + "\n"
        (folder / "sample.json").write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
