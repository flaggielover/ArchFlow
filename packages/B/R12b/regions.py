"""R12b：轮廓与房间区域的变化统计。定义与局限见同目录 README.md。纯函数。"""
import cv2
import numpy as np
from shapely import Polygon, hausdorff_distance

from packages.B.R12b.edges import binary, ratio


def mask_shape(m):
    """一个二值区域的面积、周长、重心、块数和孔数。"""
    p = np.pad(m, 1)
    ys, xs = np.nonzero(m)
    # 前景用 8 邻接、背景用 4 邻接，才不会同时断开又连通。背景里有一块是外部
    pieces = cv2.connectedComponents(p.astype(np.uint8), connectivity=8)[0] - 1
    holes = cv2.connectedComponents((~p).astype(np.uint8), connectivity=4)[0] - 2
    return {"area": int(m.sum()), "perimeter": int((p[1:] != p[:-1]).sum() + (p[:, 1:] != p[:, :-1]).sum()),
            "centroid": [float(xs.mean() + 0.5), float(ys.mean() + 0.5)] if len(xs) else None,  # 像素 i 覆盖 [i, i+1)
            "pieces": pieces, "holes": holes}


def change(r, c, overlap, union):
    """两个区域共有的变化量。"""
    shift = None if not r["centroid"] or not c["centroid"] else float(np.hypot(*np.subtract(c["centroid"], r["centroid"])))
    return {"reference": r, "candidate": c, "iou": ratio(overlap, union),
            "area_ratio": ratio(c["area"], r["area"]), "perimeter_ratio": ratio(c["perimeter"], r["perimeter"]),
            "centroid_shift": shift}


def compare_masks(reference, candidate, valid=None):
    """比较两张同尺寸的实心区域掩膜，如建筑外轮廓。掩膜须由人工标注或获准的分割得到，不能用边缘图代替。"""
    r, c = binary(reference, "reference"), binary(candidate, "candidate")
    v = np.ones_like(r) if valid is None else binary(valid, "valid")
    if not r.shape == c.shape == v.shape:
        raise ValueError("参照、待评和掩膜的尺寸须相同")
    r, c = r & v, c & v
    return change(mask_shape(r), mask_shape(c), int((r & c).sum()), int((r | c).sum()))


def polygon(rings, name):
    """rings 为 [外环, 孔, 孔, ...]，每环是点列。"""
    try:
        p = Polygon(rings[0], rings[1:])
    except (IndexError, TypeError, ValueError) as exc:
        raise ValueError(f"{name} 不是有效的环") from exc
    if not np.isfinite(p.bounds).all() or not p.is_valid or p.area <= 0:
        raise ValueError(f"{name} 自交、重叠或面积为零")
    return p


def compare_polygons(reference, candidate):
    """比较两个矢量区域，如同一房间修正前后的边界。另给边界的 Hausdorff 距离。"""
    r, c = polygon(reference, "reference"), polygon(candidate, "candidate")

    def describe(p):
        return {"area": p.area, "perimeter": p.length, "centroid": [p.centroid.x, p.centroid.y], "pieces": 1, "holes": len(p.interiors)}

    overlap = r.intersection(c).area
    out = change(describe(r), describe(c), overlap, r.area + c.area - overlap)
    # 最大偏离未必在顶点处，每条边再等分 200 段取样
    out["boundary_hausdorff"] = hausdorff_distance(r.boundary, c.boundary, densify=1 / 200)
    return out


def compare_rooms(reference, candidate):
    """按编号比较房间，两个参数都是 {编号: 环}。漏房和多房单列，不并入交并比的平均。"""
    shared = sorted(reference.keys() & candidate.keys())
    items = {k: compare_polygons(reference[k], candidate[k]) for k in shared}
    return {"lost": sorted(reference.keys() - candidate.keys()), "added": sorted(candidate.keys() - reference.keys()),
            "mean_iou_of_matched": ratio(sum(i["iou"] for i in items.values()), len(items)), "items": items}
