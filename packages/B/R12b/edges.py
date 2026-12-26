"""R12b：边缘图之间的容差匹配、Precision/Recall/F1 和 Chamfer 距离。定义与局限见同目录 README.md。

纯函数，只依赖 NumPy 与 OpenCV，不读写文件，不联网，不用 GPU。
"""
import math

import cv2
import numpy as np


def binary(image, name):
    """把二维边缘图或掩膜转为布尔数组。只收布尔、0/1 或 0/255，避免把灰度图误当边缘。"""
    a = np.asarray(image)
    if a.ndim != 2 or a.size == 0:
        raise ValueError(f"{name} 须为非空二维数组")
    if a.dtype != bool and not (np.isin(a, (0, 1)).all() or np.isin(a, (0, 255)).all()):
        raise ValueError(f"{name} 须为布尔、0/1 或 0/255")
    return a != 0


def positive(value, name, zero=False):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0 or (value == 0 and not zero):
        raise ValueError(f"{name} 须为有限{'非负' if zero else '正'}数")
    return value


def ratio(top, bottom):
    """零分母是缺测，不是 0 分。"""
    return top / bottom if bottom else None


def scores(matched_candidate, matched_reference, candidate, reference):
    """由匹配数得到三项分数。没有参照就无从评分，全为 None；有参照而待评为空是漏掉了全部，召回率和 F1 为 0。"""
    if not reference:
        return {"precision": None, "recall": None, "f1": None}
    p, r = ratio(matched_candidate, candidate), matched_reference / reference
    return {"precision": p, "recall": r, "f1": 2 * p * r / (p + r) if p and r else 0.0}


def distance_to(target):
    """每个像素中心到最近 target 像素中心的欧氏距离。target 不可为空。"""
    d = cv2.distanceTransform((~target).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE).astype(np.float64)
    return np.sqrt(np.rint(d * d))  # 距离平方必为整数，取整可去掉单精度误差，使等于容差的点判定稳定


def disk(tolerance):
    """容差圆内的整数位移，由近到远，次序固定。"""
    n = math.floor(tolerance)
    cells = [(dy, dx) for dy in range(-n, n + 1) for dx in range(-n, n + 1) if dy * dy + dx * dx <= tolerance * tolerance]
    return sorted(cells, key=lambda c: (c[0] ** 2 + c[1] ** 2, c))


def maximum_matching(neighbours, right_of, left_of):
    """Hopcroft–Karp 最大二部匹配。从已有匹配出发，就地补足两个列表，-1 表示未匹配。

    neighbours(i) 返回左侧第 i 点可配的右侧编号。
    """
    cache = {}

    def near(i):
        if i not in cache:
            cache[i] = neighbours(i)
        return cache[i]

    while True:
        # 分层：从未匹配的左点出发，沿交替路找最近的未匹配右点
        level = {i: 0 for i, j in enumerate(right_of) if j < 0}
        queue, found = list(level), False
        while queue and not found:
            following = []
            for i in queue:
                for j in near(i):
                    k = left_of[j]
                    if k < 0:
                        found = True
                    elif k not in level:
                        level[k] = level[i] + 1
                        following.append(k)
            queue = following
        if not found:
            return
        # 在分层图上找一组互不相交的增广路。用显式栈，长路径不会触发递归上限
        pointer = {}
        for root in [i for i, j in enumerate(right_of) if j < 0]:
            path = [root]
            while path:
                i = path[-1]
                at = pointer.get(i, 0)
                if at == len(near(i)):
                    path.pop()
                    continue
                pointer[i] = at + 1
                j = near(i)[at]
                k = left_of[j]
                if k < 0:
                    for i in reversed(path):  # 沿路翻转
                        right_of[i], j = j, right_of[i]
                        left_of[right_of[i]] = i
                    break
                if level.get(k) == level[i] + 1:
                    path.append(k)


def one_to_one(reference, candidate, tolerance):
    """距离不超过容差、每个像素至多用一次时，最多能配成的对数。"""
    r_points, c_points = np.argwhere(reference), np.argwhere(candidate)
    if not len(r_points) or not len(c_points):
        return 0
    n = math.floor(tolerance)
    shape = (reference.shape[0] + 2 * n, reference.shape[1] + 2 * n)
    r_id, c_id = np.full(shape, -1, np.int64), np.full(shape, -1, np.int64)  # 四周留边，位移后不越界
    r_id[tuple((r_points + n).T)] = np.arange(len(r_points))
    c_id[tuple((c_points + n).T)] = np.arange(len(c_points))
    right_of, left_of = np.full(len(r_points), -1, np.int64), np.full(len(c_points), -1, np.int64)
    offsets = disk(tolerance)
    # 先由近到远贪心。同一位移下各对互不冲突，可以整批处理
    for dy, dx in offsets:
        free = np.flatnonzero(right_of < 0)
        j = c_id[r_points[free, 0] + n + dy, r_points[free, 1] + n + dx]
        ok = j >= 0
        ok[ok] = left_of[j[ok]] < 0
        right_of[free[ok]], left_of[j[ok]] = j[ok], free[ok]
    right_of, left_of = right_of.tolist(), left_of.tolist()
    dy, dx = np.array(offsets).T

    def neighbours(i):
        y, x = r_points[i] + n
        j = c_id[y + dy, x + dx]
        return j[j >= 0].tolist()

    maximum_matching(neighbours, right_of, left_of)
    return sum(j >= 0 for j in right_of)


def summary(distances):
    """一组单向距离的均值、第 95 百分位和最大值。"""
    if not len(distances):
        return {"mean": None, "p95": None, "max": None}
    return {"mean": float(distances.mean()), "p95": float(np.percentile(distances, 95)), "max": float(distances.max())}


def compare_edges(reference, candidate, valid, tolerances):
    """比较两张同尺寸边缘图，返回可直接写成 JSON 的字典。

    reference 是参照边缘，candidate 是待评边缘，valid 是有效区掩膜（None 表示全图），三者为布尔、0/1 或 0/255。
    tolerances 是一个或多个容差，单位为像素，含边界。没有默认值，须由实验配置写明。
    """
    r, c = binary(reference, "reference"), binary(candidate, "candidate")
    v = np.ones_like(r) if valid is None else binary(valid, "valid")
    if not r.shape == c.shape == v.shape:
        raise ValueError("参照、待评和掩膜的尺寸须相同")
    if not v.any():
        raise ValueError("有效区为空")
    tolerances = [positive(t, "容差", zero=True) for t in tolerances]
    if not tolerances or len(set(tolerances)) != len(tolerances):
        raise ValueError("容差须至少一个且不重复")
    r, c = r & v, c & v
    nr, nc, area = int(r.sum()), int(c.sum()), int(v.sum())
    to_c = distance_to(c) if nc else None
    to_r = distance_to(r) if nr else None
    both = nr and nc
    status = "ok" if both else "candidate_empty" if nr else "reference_empty" if nc else "both_empty"
    out = {"status": status, "reference_pixels": nr, "candidate_pixels": nc, "valid_pixels": area, "by_tolerance": []}
    for t in tolerances:
        hit_c, hit_r = (int((to_r[c] <= t).sum()), int((to_c[r] <= t).sum())) if both else (0, 0)
        pairs = one_to_one(r, c, t)
        out["by_tolerance"].append({
            "tolerance_px": t,
            "nearest": {"matched_candidate": hit_c, "matched_reference": hit_r, **scores(hit_c, hit_r, nc, nr)},
            "one_to_one": {"pairs": pairs, **scores(pairs, pairs, nc, nr)},
            # 把像素均匀随机撒在有效区时，最近距离口径能得到的分数。实际分数须明显高于它才有意义
            "chance": {"precision": float((to_r[v] <= t).mean()) if nr else None,
                       "recall": float((to_c[v] <= t).mean()) if nc else None}})
    rc, cr = summary(to_c[r] if both else ()), summary(to_r[c] if both else ())
    out["chamfer_px"] = {"reference_to_candidate": rc, "candidate_to_reference": cr,
                         "symmetric_mean": (rc["mean"] + cr["mean"]) / 2 if both else None}
    return out
