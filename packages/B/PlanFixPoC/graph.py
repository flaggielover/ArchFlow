"""平面墙网的关系识别、冲突检测与围合面。只读输入，不修改任何对象。

墙按 IF 1.0.1 解释：中心线加厚度，T 形相接不拆墙。长度单位与 Plan.unit 相同，角度用度。
"""
import math
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import LineString, Point
from shapely.ops import polygonize

EPS = 1e-6      # 与契约检查器的共线容差一致
NODE = 1e-5     # 结点归并，略大于 EPS，吸收解算舍入


@dataclass(frozen=True)
class Params:
    """全部由调用方给出，单位同 Plan.unit。本包不提供“标准值”。"""
    tol: float                # 单个端点坐标的允许误差
    max_angle: float          # 小于它的偏角才可能是误差，更大的按有意斜墙保留
    min_opening: float        # 窄于它的无符号断口才可能自动接续
    max_gap: float            # 断口搜索上限
    min_junction: float = 15  # 夹角更小的相接不处理，交点位置过于敏感

    def __post_init__(self):
        values = (self.tol, self.max_angle, self.min_opening, self.max_gap, self.min_junction)
        if not all(isinstance(v, (int, float)) and math.isfinite(v) and v > 0 for v in values):
            raise ValueError("参数须为有限正数")
        if self.max_angle >= self.min_junction or self.min_junction >= 90:
            raise ValueError("须满足 max_angle < min_junction < 90")
        if not 2 * self.tol < self.min_opening <= self.max_gap:
            raise ValueError("须满足 2·tol < min_opening ≤ max_gap")


@dataclass(frozen=True)
class Junction:
    """墙 i 的 e 端（0 起点，1 终点）接到墙 j。f 为 j 的端号，T 形相接时为 None。"""
    i: int
    e: int
    j: int
    f: int | None
    offset: float   # 端点到交点的距离，0 表示已准确相接
    reach: float    # 判为相接的距离上限


@dataclass(frozen=True)
class Gap:
    """悬空端 (i, e) 沿轴线向外遇到的断口。对面是共线墙端 (j, f)，或横墙 j（f 为 None）。"""
    i: int
    e: int
    j: int
    f: int | None
    width: float
    margin: float   # 横墙半厚在轴线上的长度，共线断口为 0


@dataclass
class Graph:
    ids: list
    walls: list
    x: np.ndarray                       # (n, 2, 2)，每道墙的起点与终点
    fixed: list                         # 锁定，或带有锁定开口
    family: list = field(default_factory=list)   # 同族墙互相平行或垂直
    angle: list = field(default_factory=list)    # 每道墙的目标方向（度）
    skewed: list = field(default_factory=list)   # 偏角过小但位移过大，无法判断是否有意
    junctions: list = field(default_factory=list)
    gaps: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)


def conflict(code, objects, value=None, detail=None):
    return {"code": code, "objects": sorted(objects), "value": value, "detail": detail}


def unit(a):
    return np.array([math.cos(math.radians(a)), math.sin(math.radians(a))])


def cross(a, b):
    return float(a[0] * b[1] - a[1] * b[0])


def heading(seg):
    d = seg[1] - seg[0]
    return math.degrees(math.atan2(d[1], d[0]))


def deviation(a, b, period):
    """两个方向按 period（180 平行，90 平行或垂直）取最小夹角。"""
    return abs((a - b + period / 2) % period - period / 2)


def length(seg):
    return math.dist(seg[0], seg[1])


def build(plan, p):
    """识别方向族、相接与断口，列出冲突。朴素两两比较，O(n²)。"""
    pinned = {o["host_wall_id"] for o in plan["openings"] if o["locked"]}
    conflicts, walls = [], []
    for w in plan["walls"]:
        if w["review"] == "rejected":
            continue
        if math.dist(w["start"], w["end"]) <= EPS:
            conflicts.append(conflict("ZERO_LENGTH", [w["wall_id"]]))
        else:
            walls.append(w)
    walls.sort(key=lambda w: w["wall_id"])
    x = np.array([[w["start"], w["end"]] for w in walls], float).reshape(-1, 2, 2)
    g = Graph([w["wall_id"] for w in walls], walls, x,
              [w["locked"] or w["wall_id"] in pinned for w in walls], conflicts=conflicts)
    _families(g, p)
    twins = _overlaps(g, p)
    _junctions(g, p, twins)
    _gaps(g, p, twins)
    return g


def _families(g, p):
    n = len(g.ids)
    own = [heading(s) for s in g.x]
    size = [length(s) for s in g.x]
    g.family, g.angle = [None] * n, list(own)
    members = []
    for i in sorted(range(n), key=lambda i: (not g.fixed[i], -size[i])):
        near = min(members, key=lambda m: deviation(own[i], own[m[0]], 90), default=None)
        d = deviation(own[i], own[near[0]], 90) if near else 90
        chord = size[i] * math.sin(math.radians(d))
        # 两端各偏 tol 时，首尾横向差最多为 2·tol。超过它就不能只用误差解释
        if d <= p.max_angle and chord <= 2 * p.tol:
            near.append(i)
            continue
        if d <= p.max_angle:
            g.skewed.append(i)
            g.conflicts.append(conflict("SKEW_AMBIGUOUS", [g.ids[i]], d, "偏角小但端点位移超出容差，可能是有意斜墙"))
        members.append([i])
    for k, m in enumerate(members):
        if g.fixed[m[0]]:
            base = own[m[0]]
        else:  # 四倍角平均，使相差 90° 的墙可以合并估计
            total = sum(size[i] ** 2 * unit(4 * own[i]) for i in m)
            base = math.degrees(math.atan2(total[1], total[0])) / 4
        for i in m:
            g.family[i] = k
            if len(m) > 1:
                g.angle[i] = base + 90 * round((own[i] - base) / 90)
                off = size[i] * math.sin(math.radians(deviation(own[i], base, 90)))
                if off > EPS:
                    g.conflicts.append(conflict("SKEW", [g.ids[i]], off))


def half(w):
    return (w["thickness"] or 0) / 2


def _overlaps(g, p):
    """平行且墙体相叠的墙。保留哪一道没有依据，只报告，并从自动相接中排除。"""
    bad = set()
    for i in range(len(g.ids)):
        u = unit(heading(g.x[i]))
        for j in range(i + 1, len(g.ids)):
            if deviation(heading(g.x[i]), heading(g.x[j]), 180) > p.max_angle:
                continue
            rel = g.x[j] - g.x[i][0]
            along, side = rel @ u, max(abs(cross(u, r)) for r in rel)
            shared = min(length(g.x[i]), max(along)) - max(0, min(along))
            if shared > 2 * p.tol and side < max(p.tol, half(g.walls[i]) + half(g.walls[j])) - EPS:
                bad |= {i, j}
                g.conflicts.append(conflict("WALL_OVERLAP", [g.ids[i], g.ids[j]], shared))
    return bad


def _meet(g, p, i, e, j):
    """墙 i 的 e 端向外到墙 j 轴线的距离、交点在 j 上的位置、夹角正弦。近平行时为 None。"""
    u, v = unit(heading(g.x[i])), unit(heading(g.x[j]))
    s = cross(u, v)
    if abs(s) < math.sin(math.radians(p.min_junction)):
        return None
    rel = g.x[j][0] - g.x[i][e]
    ext = cross(rel, v) / s * (1 if e else -1)
    return ext, cross(rel, u) / s, abs(s)


def _junctions(g, p, skip):
    n = len(g.ids)
    for i in range(n):
        if i in skip:
            continue
        for e in (0, 1):
            found = []
            for j in range(n):
                if j == i or j in skip:
                    continue
                m = _meet(g, p, i, e, j)
                if m is None:
                    for f in (0, 1):  # 共线墙端已重合，视为相接
                        if math.dist(g.x[i][e], g.x[j][f]) <= NODE:
                            found.append(Junction(i, e, j, f, 0.0, 0.0))
                    continue
                ext, pos, s = m
                reach = p.tol + half(g.walls[j]) / s
                slack = p.tol + half(g.walls[i]) / s
                size = length(g.x[j])
                if abs(ext) > reach or not -slack <= pos <= size + slack:
                    continue
                if abs(ext) <= EPS and NODE < pos < size - NODE:
                    f = None  # 已准确落在墙身上，不再吸到墙端
                else:
                    f = 0 if abs(pos) <= min(slack, abs(size - pos)) else 1 if abs(size - pos) <= slack else None
                gap = math.dist(g.x[i][e], g.x[j][f]) if f is not None else abs(ext)
                found.append(Junction(i, e, j, f, gap if gap > EPS else 0.0, reach))
            found = _nearest_parallel(g, p, found)
            g.junctions += found
            for q in found:
                if q.offset and (q.f is None or i < q.j):
                    g.conflicts.append(conflict("JUNCTION_OFFSET", [g.ids[i], g.ids[q.j]], q.offset))


def _nearest_parallel(g, p, found):
    """同一端附近有几道互相平行的墙时只取最近的。距离分不出先后就都不取。"""
    keep = []
    for q in sorted(found, key=lambda q: q.offset):
        rivals = [k for k in keep if deviation(heading(g.x[k.j]), heading(g.x[q.j]), 180) <= p.max_angle
                  and abs(cross(unit(heading(g.x[k.j])), g.x[q.j][0] - g.x[k.j][0])) > 2 * p.tol]
        if not rivals:
            keep.append(q)
        elif rivals[0].offset and q.offset - rivals[0].offset <= p.tol:
            keep = [k for k in keep if k not in rivals]
            g.conflicts.append(conflict("TARGET_AMBIGUOUS", [g.ids[q.i], g.ids[q.j], *(g.ids[k.j] for k in rivals)],
                                        q.offset - rivals[0].offset, "端点到两道平行墙的距离相近"))
    return keep


def _gaps(g, p, skip):
    joined = {(q.i, q.e) for q in g.junctions} | {(q.j, q.f) for q in g.junctions if q.f is not None}
    unclear = {c for x in g.conflicts if x["code"] == "TARGET_AMBIGUOUS" for c in x["objects"]}
    seen = set()
    for i in range(len(g.ids)):
        for e in (0, 1):
            if i in skip or (i, e) in joined or g.ids[i] in unclear:
                continue
            out = unit(heading(g.x[i])) * (1 if e else -1)
            axis = unit(g.angle[i]) * (1 if e else -1)  # 同族墙共用方向，从哪一侧量断口都得同一宽度
            hits = []
            for j in range(len(g.ids)):
                if j == i or j in skip:
                    continue
                m = _meet(g, p, i, e, j)
                if m:
                    ext, pos, s = m
                    slack = p.tol + half(g.walls[i]) / s
                    if 0 < ext <= p.max_gap + half(g.walls[j]) / s and -slack <= pos <= length(g.x[j]) + slack:
                        # 横墙优先于同一位置的共线墙端：接到横墙即可，不必跨过去合并
                        hits.append((ext - slack, Gap(i, e, j, None, ext, half(g.walls[j]) / s)))
                elif deviation(heading(g.x[i]), heading(g.x[j]), 180) <= p.max_angle:
                    rel = (g.x[j] - g.x[i][e]) @ out
                    f = int(np.argmin(rel))
                    side = abs(cross(out, g.x[j][f] - g.x[i][e]))
                    if side <= 2 * p.tol and -2 * p.tol <= rel[f] <= p.max_gap and rel[1 - f] > 0:
                        hits.append((rel[f], Gap(i, e, j, f, max(float((g.x[j][f] - g.x[i][e]) @ axis), 0.0), 0.0)))
            if not hits:
                g.conflicts.append(conflict("FREE_END", [g.ids[i]], None, "起点" if e == 0 else "终点"))
                continue
            gap = min(hits, key=lambda h: h[0])[1]
            key = frozenset([(gap.i, gap.e), (gap.j, gap.f)])
            if key not in seen:
                seen.add(key)
                g.gaps.append(gap)
                g.conflicts.append(conflict("WALL_GAP", [g.ids[i], g.ids[gap.j]], gap.width))


def faces(plan):
    """墙中心线围成的面。相交处自行切分后交给 Shapely 多边形化，悬边不强行闭合。"""
    segs = [np.array([w["start"], w["end"]], float) for w in plan["walls"]
            if w["review"] != "rejected" and math.dist(w["start"], w["end"]) > EPS]
    nodes = []

    def node(q):
        for k in nodes:
            if math.dist(k, q) <= NODE:
                return k
        nodes.append(tuple(map(float, q)))
        return nodes[-1]

    lines = set()
    for i, a in enumerate(segs):
        u, size = (a[1] - a[0]) / length(a), length(a)
        cuts = [0.0, size]
        for j, b in enumerate(segs):
            if i == j:
                continue
            v, r = (b[1] - b[0]) / length(b), b[0] - a[0]
            s = cross(u, v)
            if abs(s) > 1e-9:
                t, w = cross(r, v) / s, cross(r, u) / s
                if -NODE <= t <= size + NODE and -NODE <= w <= length(b) + NODE:
                    cuts.append(t)
            else:
                cuts += [float((q - a[0]) @ u) for q in b
                         if abs(cross(u, q - a[0])) <= NODE and 0 < (q - a[0]) @ u < size]
        points = [node(a[0] + t * u) for t in sorted(cuts)]
        lines |= {tuple(sorted(s)) for s in zip(points, points[1:]) if s[0] != s[1]}
    return list(polygonize([LineString(s) for s in sorted(lines)]))


def opening_segment(plan, o):
    """已挂接开口在平面上的两端。"""
    w = next(w for w in plan["walls"] if w["wall_id"] == o["host_wall_id"])
    a, b = np.array(w["start"], float), np.array(w["end"], float)
    u = (b - a) / math.dist(a, b)
    return np.array([a + u * o["interval"]["from"], a + u * o["interval"]["to"]])


def sealed(plan):
    """没有任何可通行开口的面。类型未知的开口不能证明不可通行，按可通行计。"""
    doors = [Point(opening_segment(plan, o).mean(axis=0)) for o in plan["openings"]
             if o["host_wall_id"] and o["kind"] != "window" and o["review"] != "rejected"]
    return [f for f in faces(plan) if not any(f.exterior.distance(d) <= 1e-3 for d in doors)]
