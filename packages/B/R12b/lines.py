"""R12b：线段的覆盖率、偏移和方向比较。定义与局限见同目录 README.md。

线段写作 (x0, y0, x1, y1)，两端不分先后。单位由调用方决定，两组须相同。纯函数，只依赖 NumPy。
"""
import math

import numpy as np

from packages.B.R12b.edges import positive, ratio, scores

EPS = 1e-9  # 只吸收浮点误差，使恰好等于容差的线段判为通过


def segments(values, name):
    a = np.asarray(values, dtype=np.float64).reshape(-1, 4) if len(values) else np.zeros((0, 4))
    if not np.isfinite(a).all():
        raise ValueError(f"{name} 含非有限坐标")
    if len(a) and not (np.hypot(a[:, 2] - a[:, 0], a[:, 3] - a[:, 1]) > 0).all():
        raise ValueError(f"{name} 含零长线段")
    return a


def lengths(s):
    return np.hypot(s[:, 2] - s[:, 0], s[:, 3] - s[:, 1])


def directions(s):
    """无向方向角，单位度，范围 [0, 180)。"""
    return np.degrees(np.arctan2(s[:, 3] - s[:, 1], s[:, 2] - s[:, 0])) % 180.0


def angle_between(a, b):
    """两个无向方向的夹角，0 到 90 度。"""
    d = np.abs(a - b) % 180.0
    return np.minimum(d, 180.0 - d)


def weighted(values, weights):
    """按长度加权的均值、中位数、第 95 百分位和最大值。"""
    if not len(values):
        return {"mean": None, "median": None, "p95": None, "max": None}
    v, w = np.asarray(values, float), np.asarray(weights, float)
    order = np.argsort(v, kind="stable")
    share = np.cumsum(w[order]) / w.sum()

    def at(q):
        return float(v[order][min(np.searchsorted(share, q - EPS), len(v) - 1)])

    return {"mean": float((v * w).sum() / w.sum()), "median": at(0.5), "p95": at(0.95), "max": float(v.max())}


def mean_abs(a, b):
    """从 a 线性变到 b 的量，其绝对值的平均。"""
    if a * b >= 0:
        return (abs(a) + abs(b)) / 2
    return (a * a + b * b) / (2 * (abs(a) + abs(b)))


def coverage(target, others, angle_tolerance, distance_tolerance):
    """逐条求 target 被 others 覆盖的片段，返回 [(线段序号, 片段长, 平均偏移, 夹角)]。

    同一位置有多条可选时取平均偏移最小的一条，重复线不会重复计长。
    """
    pieces = []
    if not len(others):
        return pieces
    angles = directions(others)
    for i, (t, length, direction) in enumerate(zip(target, lengths(target), directions(target))):
        u = (t[2:] - t[:2]) / length
        turn = angle_between(angles, direction)
        spans = []
        for k in np.flatnonzero(turn <= angle_tolerance + EPS):
            p = others[k].reshape(2, 2) - t[:2]
            (s0, s1), (h0, h1) = p @ u, p @ np.array([-u[1], u[0]])
            slope = (h1 - h0) / (s1 - s0)  # 夹角小于 90 度，s1 不等于 s0
            low, high = max(0.0, min(s0, s1)), min(length, max(s0, s1))
            limit = distance_tolerance + EPS
            if abs(slope) > 1e-12:  # 只保留偏移不超过容差的一段
                ends = sorted((s0 + (side - h0) / slope for side in (-limit, limit)))
                low, high = max(low, ends[0]), min(high, ends[1])
            elif abs(h0) > limit:
                continue
            if high - low > EPS:
                spans.append((low, high, s0, h0, slope, turn[k]))
        cuts = sorted({x for s in spans for x in s[:2]})
        for a, b in zip(cuts, cuts[1:]):
            inside = [(mean_abs(h0 + (a - s0) * m, h0 + (b - s0) * m), angle)
                      for low, high, s0, h0, m, angle in spans if low <= a and b <= high]
            if inside:
                offset, angle = min(inside)
                pieces.append((i, b - a, offset, float(angle)))
    return pieces


def orientation_distance(reference, candidate):
    """两组线段方向分布的差异，单位度，0 到 90。

    以长度为权重，在周长 180 度的圆上求一阶 Wasserstein 距离：把一组方向转成另一组，平均每单位长度要转多少度。
    不需要线段对应，也不看位置。任一组为空时为 None。
    """
    if not len(reference) or not len(candidate):
        return None
    wr, wc = lengths(reference), lengths(candidate)
    angle = np.concatenate([directions(reference), directions(candidate)])
    mass = np.concatenate([wr / wr.sum(), -wc / wc.sum()])
    order = np.argsort(angle, kind="stable")
    angle, gap = angle[order], np.cumsum(mass[order])
    width = np.append(np.diff(angle), angle[0] + 180.0 - angle[-1])
    # 圆上从哪里起算不影响结果，最优起点对应累积差的加权中位数
    by = np.argsort(gap, kind="stable")
    middle = gap[by][np.searchsorted(np.cumsum(width[by]), 90.0)]
    return float((np.abs(gap - middle) * width).sum())


def compare_lines(reference, candidate, min_length, angle_tolerance_deg, distance_tolerance):
    """没有编号对应时比较两组线段。短于 min_length 的不计，两侧用同一标准。"""
    positive(min_length, "min_length", zero=True)
    positive(distance_tolerance, "distance_tolerance", zero=True)
    if positive(angle_tolerance_deg, "angle_tolerance_deg", zero=True) > 45:
        raise ValueError("角度容差不可超过 45 度")
    r, c = segments(reference, "reference"), segments(candidate, "candidate")
    r, c = r[lengths(r) >= min_length], c[lengths(c) >= min_length]
    on_r = coverage(r, c, angle_tolerance_deg, distance_tolerance)
    on_c = coverage(c, r, angle_tolerance_deg, distance_tolerance)
    total_r, total_c = float(lengths(r).sum()), float(lengths(c).sum())
    hit_r, hit_c = min(sum(p[1] for p in on_r), total_r), min(sum(p[1] for p in on_c), total_c)
    weight = [p[1] for p in on_r]
    return {"reference_lines": len(r), "candidate_lines": len(c), "reference_length": total_r, "candidate_length": total_c,
            "matched_reference_length": hit_r, "matched_candidate_length": hit_c, **scores(hit_c, hit_r, total_c, total_r),
            "reference_lines_missed": len(r) - len({p[0] for p in on_r}),
            "candidate_lines_extra": len(c) - len({p[0] for p in on_c}),
            "offset": weighted([p[2] for p in on_r], weight), "angle_deg": weighted([p[3] for p in on_r], weight),
            "orientation_distance_deg": orientation_distance(r, c)}


def compare_by_id(reference, candidate):
    """有编号对应时逐条比较，用于修正前后。两个参数都是 {编号: 线段}。

    端点位移取两种端点配法中较小的一种，再取两端的较大值，因此起止方向互换不算移动。
    """
    shared = sorted(reference.keys() & candidate.keys())
    r = segments([reference[k] for k in shared], "reference")
    c = segments([candidate[k] for k in shared], "candidate")
    straight = np.maximum(np.hypot(*(r[:, :2] - c[:, :2]).T), np.hypot(*(r[:, 2:] - c[:, 2:]).T))
    swapped = np.maximum(np.hypot(*(r[:, :2] - c[:, 2:]).T), np.hypot(*(r[:, 2:] - c[:, :2]).T))
    shift, turn, change = np.minimum(straight, swapped), angle_between(directions(r), directions(c)), lengths(c) - lengths(r)
    ones = np.ones(len(shared))
    return {"lost": sorted(reference.keys() - candidate.keys()), "added": sorted(candidate.keys() - reference.keys()),
            "retained_ratio": ratio(len(shared), len(reference)),
            "items": {k: {"endpoint_shift": float(s), "angle_deg": float(a), "length_change": float(d)}
                      for k, s, a, d in zip(shared, shift, turn, change)},
            "endpoint_shift": weighted(shift, ones), "angle_deg": weighted(turn, ones)}
