"""R12b：线段网络与房间关系的拓扑比较。定义与局限见同目录 README.md。纯函数，只依赖 NumPy。"""
from collections import Counter

import numpy as np

from packages.B.R12b.edges import maximum_matching, positive, ratio, scores
from packages.B.R12b.lines import EPS, segments


def group(points, tolerance):
    """距离不超过容差的点归为一组，可传递。返回每点的组号和各组中心。"""
    parent = list(range(len(points)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(points)):
        for j in np.flatnonzero(np.hypot(*(points[i + 1:] - points[i]).T) <= tolerance + EPS) + i + 1:
            a, b = root(i), root(int(j))
            parent[max(a, b)] = min(a, b)
    roots = [root(i) for i in range(len(points))]
    number = {r: k for k, r in enumerate(sorted(set(roots)))}
    label = np.array([number[r] for r in roots], int)
    return label, np.array([points[label == k].mean(axis=0) for k in range(len(number))]).reshape(-1, 2)


def crossing(a, b):
    """两条线段内部或端点处的交点，平行或不相交时为 None。"""
    p, d, q, e = a[:2], a[2:] - a[:2], b[:2], b[2:] - b[:2]
    det = d[0] * e[1] - d[1] * e[0]
    if abs(det) <= 1e-12 * np.hypot(*d) * np.hypot(*e):
        return None
    w = q - p
    t, s = (w[0] * e[1] - w[1] * e[0]) / det, (w[0] * d[1] - w[1] * d[0]) / det
    return p + t * d if -EPS <= t <= 1 + EPS and -EPS <= s <= 1 + EPS else None


def build(lines, snap):
    """把线段打断成平面图。端点、交点在 snap 内合并，T 形相接处自动断开。

    返回 {"nodes": 节点坐标, "edges": 去重后的节点对, "degree": 各节点的边数}。
    """
    positive(snap, "snap", zero=True)
    s = segments(lines, "lines")
    points = [p for line in s for p in (line[:2], line[2:])]
    for i in range(len(s)):
        for j in range(i + 1, len(s)):
            p = crossing(s[i], s[j])
            if p is not None:
                points.append(p)
    label, nodes = group(np.array(points).reshape(-1, 2), snap)
    edges = set()
    for i, line in enumerate(s):
        d = line[2:] - line[:2]
        length = np.hypot(*d)
        along = (nodes - line[:2]) @ d / length
        away = np.abs((nodes - line[:2]) @ np.array([-d[1], d[0]])) / length
        on = set(np.flatnonzero((away <= snap + EPS) & (along > 0) & (along < length)).tolist())
        ends = label[2 * i], label[2 * i + 1]
        order = [ends[0], *sorted(on - set(ends), key=lambda k: along[k]), ends[1]]
        edges |= {(int(min(a, b)), int(max(a, b))) for a, b in zip(order, order[1:]) if a != b}
    degree = Counter(k for e in edges for k in e)
    return {"nodes": nodes, "edges": sorted(edges), "degree": [degree[k] for k in range(len(nodes))]}


def shape(graph):
    """图的拓扑数：连通分量、独立环（E − V + C）、悬空端点和各度数的节点数。"""
    label = list(range(len(graph["nodes"])))
    for a, b in graph["edges"]:
        old, new = label[b], label[a]
        if old != new:
            label = [new if k == old else k for k in label]
    parts = len(set(label))
    return {"nodes": len(graph["nodes"]), "edges": len(graph["edges"]), "components": parts,
            "cycles": len(graph["edges"]) - len(graph["nodes"]) + parts,
            "dangling_ends": sum(d == 1 for d in graph["degree"]),
            "degrees": {str(k): n for k, n in sorted(Counter(graph["degree"]).items())}}


def match_nodes(a, b, tolerance, same_degree):
    """节点一对一匹配的最多对数。same_degree 为真时还要求连接的边数相同。"""
    if not len(a["nodes"]) or not len(b["nodes"]):
        return 0
    right, left = [-1] * len(a["nodes"]), [-1] * len(b["nodes"])

    def neighbours(i):
        near = np.flatnonzero(np.hypot(*(b["nodes"] - a["nodes"][i]).T) <= tolerance + EPS).tolist()
        return [j for j in near if not same_degree or a["degree"][i] == b["degree"][j]]

    maximum_matching(neighbours, right, left)
    return sum(j >= 0 for j in right)


def compare_networks(reference, candidate, snap, node_tolerance):
    """比较两组线段构成的网络。snap 用于合并断点，node_tolerance 用于节点对应，都与线段同单位。"""
    positive(node_tolerance, "node_tolerance", zero=True)
    r, c = build(reference, snap), build(candidate, snap)
    sr, sc = shape(r), shape(c)
    n, m = len(r["nodes"]), len(c["nodes"])
    place, junction = match_nodes(r, c, node_tolerance, False), match_nodes(r, c, node_tolerance, True)
    return {"reference": sr, "candidate": sc,
            "difference": {k: sc[k] - sr[k] for k in ("components", "cycles", "dangling_ends")},
            "node_position": {"pairs": place, **scores(place, place, m, n)},
            "node_position_and_degree": {"pairs": junction, **scores(junction, junction, m, n)}}


def compare_relations(reference, candidate, rooms=None):
    """比较房间关系。每条关系写作 (种类, 房间, 房间)，两端不分先后，重复的按条数计。

    rooms 把待评一侧的房间编号映射到参照编号，None 表示编号相同。没有对应的房间，其关系计为多出。
    室外节点 exterior 无需映射。
    """
    def counted(items, table):
        out = Counter()
        for kind, a, b in items:
            ends = [k if table is None or k == "exterior" else table.get(k, ("未对应", k)) for k in (a, b)]
            out[kind, tuple(sorted(ends, key=str))] += 1
        return out

    if rooms is not None and len(set(rooms.values())) != len(rooms):
        raise ValueError("房间对应须一对一")
    r, c = counted(reference, None), counted(candidate, rooms)
    out = {}
    for kind in sorted({k[0] for k in r} | {k[0] for k in c}):
        n, m = sum(v for k, v in r.items() if k[0] == kind), sum(v for k, v in c.items() if k[0] == kind)
        kept = sum(min(v, c[k]) for k, v in r.items() if k[0] == kind)
        out[kind] = {"reference": n, "candidate": m, "kept": kept, "lost": n - kept, "added": m - kept,
                     "kept_ratio": ratio(kept, n), **scores(kept, kept, m, n)}
    return out
