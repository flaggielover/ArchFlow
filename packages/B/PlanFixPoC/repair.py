"""约束驱动的平面局部修正。纯函数，产出 IF 1.0.1 的 ChangeSet 提案，不提交版本。

思路：先判断每个断口该接续、挂开口还是交人，再求满足全部几何关系且端点总位移最小的一组坐标。
关系互相矛盾或位移超限时，逐条放弃修正性约束并交人，最坏退回原状。
"""
import copy
import math
from collections import namedtuple
from dataclasses import dataclass, field
from hashlib import sha256

import numpy as np
import rfc8785

from . import graph as gr
from .graph import EPS, conflict, cross, half, heading, length, unit

Row = namedtuple("Row", "kind i e j f size")  # size 为原图上的偏差，0 表示原本就满足


@dataclass
class Outcome:
    plan: dict                 # 修正后的草稿。没有改动时与输入相同
    change_set: dict | None
    decisions: list            # 每个断口一条：close、opening 或 review
    review: list               # 需人工处理的事项
    before: list               # 修正前的冲突
    after: list                # 修正后仍存在的冲突
    moved: float = 0.0         # 端点最大位移，不含接续断口的延长量
    hosted: list = field(default_factory=list)


def digest(value):
    return sha256(rfc8785.dumps(value)).hexdigest()


def repair(plan, params, change_set_id, created_at, locations=None):
    """locations 为孤立开口在平面上的两端 {opening_id: [[x, y], [x, y]]}。

    契约中孤立开口没有位置字段，所以由上游另行给出。真值标签不是输入，函数也不接受它。
    """
    if plan["rooms"] or plan["relations"]:
        raise ValueError("只处理尚未生成房间和关系的平面。移墙后它们须重建，本包不改写")
    signs = _signs(plan, locations or {})
    g = gr.build(plan, params)
    decisions = [_decide(g, params, gap, signs) for gap in g.gaps]
    while True:
        x, dropped = _solve(g, params, decisions)
        fixed, merged_into = _assemble(plan, g, decisions, x)
        hosted, unhosted = _host(fixed, g, params, decisions, signs, merged_into)
        if not _reopen_sealed(fixed, g, decisions):
            break
    review = [conflict("GAP_REVIEW", d["walls"] + d["openings"], d["width"], d["reason"])
              for d in decisions if d["action"] == "review"]
    review += dropped + unhosted
    review += [c for c in g.conflicts if c["code"] in
               ("ZERO_LENGTH", "WALL_OVERLAP", "SKEW_AMBIGUOUS", "TARGET_AMBIGUOUS", "FREE_END")]
    changes = _changes(plan, fixed, g, decisions, hosted)
    ends = [(i, e) for i in range(len(g.ids)) for e in (0, 1)]
    extended = {end for d in decisions if d["action"] != "review" for end in d["ends"]}
    moved = max([math.dist(g.x[i, e], x[i, e]) for i, e in ends if (i, e) not in extended], default=0.0)
    result = Outcome(plan, None, decisions, review, g.conflicts, g.conflicts, moved if changes else 0.0, hosted)
    if changes:
        fixed.update(version=plan["version"] + 1, parent_version=plan["version"], state="draft", created_at=created_at)
        result.plan, result.after = fixed, gr.build(fixed, params).conflicts
        result.change_set = _change_set(plan, changes, change_set_id, created_at)
    return result


def _signs(plan, locations):
    orphans = {o["opening_id"]: o for o in plan["openings"] if o["host_wall_id"] is None and o["review"] != "rejected"}
    unknown = set(locations) - set(orphans)
    if unknown:
        raise ValueError(f"只有孤立开口可以另给位置：{sorted(unknown)}")
    out = {}
    for k, o in sorted(orphans.items()):
        seg = np.array(locations[k], float) if k in locations else None
        if seg is not None and (seg.shape != (2, 2) or not np.isfinite(seg).all() or length(seg) <= EPS):
            raise ValueError(f"{k} 的位置须为两个不同的有限坐标点")
        out[k] = (o, seg)
    return out


# ---- 断口判断 ----

def _decide(g, p, gap, signs):
    """可用证据只有断口宽度、附近的开口符号、锁定状态和墙厚。"""
    ends = [(gap.i, gap.e)] + ([(gap.j, gap.f)] if gap.f is not None else [])
    d = {"gap": gap, "walls": [g.ids[gap.i], g.ids[gap.j]], "ends": ends, "width": gap.width - gap.margin,
         "openings": [], "action": "review", "reason": ""}

    def done(action, reason):
        d.update(action=action, reason=reason)
        return d

    out = unit(heading(g.x[gap.i])) * (1 if gap.e else -1)
    start = g.x[gap.i][gap.e]
    near = []
    for k, (o, seg) in signs.items():
        if seg is None:
            continue
        lo, hi = sorted((seg - start) @ out)
        mid = (lo + hi) / 2
        # 与断口有重叠或中点落在断口内的符号都算证据，对不上的留给下面判为不符
        if abs(cross(out, seg.mean(axis=0) - start)) <= p.tol + half(g.walls[gap.i]) and \
                (-p.tol <= mid <= gap.width + p.tol or min(hi, gap.width) - max(lo, 0) > 2 * p.tol):
            near.append((k, o, seg))
    d["openings"] = [k for k, _, _ in near]
    if any(g.fixed[i] for i, _ in ends):
        return done("review", "断口一侧的墙已锁定")
    if gap.f is not None:
        if g.family[gap.i] != g.family[gap.j]:
            return done("review", "两侧墙方向不一致，无法确定是否同一道墙")
        a, b = (g.walls[k]["thickness"] for k in (gap.i, gap.j))
        if (a is None) != (b is None) or (a is not None and abs(a - b) > p.tol):
            return done("review", "两侧墙厚不同或有一侧未知")
    if len(near) > 1:
        return done("review", "同一断口有多个开口符号")
    if near:
        k, o, seg = near[0]
        along = sorted((seg - start) @ out)
        slack = 2 * p.tol
        inside = along[0] >= -slack and along[1] <= gap.width + slack
        covers = along[1] - along[0] >= d["width"] - 2 * slack
        straight = abs(cross(out, seg[1] - seg[0])) <= 2 * p.tol
        if o["locked"]:
            return done("review", "开口已锁定，不能改挂宿主")
        if not (inside and covers and straight):
            return done("review", "开口符号与断口的范围或方向不符")
        return done("opening", "断口内有一个范围相符的开口符号，墙接续并保留开口")
    if d["width"] >= p.min_opening:
        return done("review", "宽度可容纳开口，但没有开口符号，无法区分门洞与断墙")
    return done("close", "宽度小于最小开口且没有开口符号")


def _reopen_sealed(plan, g, decisions):
    """无符号接续若围出没有出入口的面，撤回接续。每轮至少撤回一处，轮数不超过断口数。"""
    from shapely.geometry import Point
    flipped = False
    for face in gr.sealed(plan):
        for d in decisions:
            if d["action"] == "close" and face.exterior.distance(Point(g.x[d["gap"].i][d["gap"].e])) <= _touch(d):
                d.update(action="review", reason="接续后会出现没有出入口的房间")
                flipped = True
    return flipped


def _touch(d):
    return d["width"] / 2 + 1e-3


# ---- 约束求解 ----

def _rows(g, decisions):
    rows = []
    for i in range(len(g.ids)):
        alone = g.family.count(g.family[i]) == 1
        off = length(g.x[i]) * abs(math.sin(math.radians(heading(g.x[i]) - g.angle[i])))
        rows.append(Row("keep" if alone else "dir", i, None, None, None, 0.0 if alone or off <= EPS else off))
    for q in g.junctions:
        if q.f is None:
            rows.append(Row("on", q.i, q.e, q.j, None, q.offset))
        elif (q.i, q.e) < (q.j, q.f) or not any((k.i, k.e, k.j, k.f) == (q.j, q.f, q.i, q.e) for k in g.junctions):
            rows.append(Row("meet", q.i, q.e, q.j, q.f, q.offset))
    for d in decisions:
        if d["action"] != "review":
            gap = d["gap"]
            rows.append(Row("on" if gap.f is None else "line", gap.i, gap.e, gap.j, gap.f, max(gap.width, 2 * EPS)))
    return rows


def _limits(g, p, decisions):
    """端点允许的位移。横向 2·tol，沿墙方向另加相接墙的半厚，或获准接续的断口宽度。"""
    along = np.full((len(g.ids), 2), 2.0 * p.tol)
    for q in g.junctions:
        along[q.i, q.e] = max(along[q.i, q.e], q.reach + 2 * p.tol)
        if q.f is not None:
            along[q.j, q.f] = max(along[q.j, q.f], q.reach + 2 * p.tol)
    for d in decisions:
        if d["action"] != "review" and d["gap"].f is None:
            along[d["gap"].i, d["gap"].e] = d["gap"].width + 2 * p.tol
    return along


def _project(g, p, rows, x0, along):
    """min Σ (沿墙位移/沿墙上限)² + (横向位移/横向上限)²，且 A x = b。

    按上限归一后，墙端缺一截时优先沿墙延长，不会把另一道墙整体推过去。
    固定墙的坐标代入常数项。方向未定的墙逐轮更新法向。
    """
    free = {i: 4 * k for k, i in enumerate(i for i in range(len(g.ids)) if not g.fixed[i])}
    aimed = {r.i: unit(g.angle[r.i]) for r in rows if r.kind in ("dir", "keep")}
    scale = np.zeros((4 * len(free), 4 * len(free)))
    for i, k in free.items():
        u = unit(heading(x0[i]))
        for e in (0, 1):
            m = slice(k + 2 * e, k + 2 * e + 2)
            scale[m, m] = np.column_stack([u * along[i, e], np.array([-u[1], u[0]]) * 2 * p.tol])
    x = x0.copy()
    for _ in range(30):
        a, b = [], []

        def add(terms):  # terms: [(墙, 端, 系数向量)]，和为 0
            row, rhs = np.zeros(4 * len(free)), 0.0
            for i, e, c in terms:
                if i in free:
                    row[free[i] + 2 * e:free[i] + 2 * e + 2] += c
                else:
                    rhs -= float(c @ x0[i, e])
            a.append(row)
            b.append(rhs)

        def normal(i):
            u = aimed.get(i)
            if u is None or g.fixed[i]:
                u = (x[i, 1] - x[i, 0]) / length(x[i])
            return np.array([-u[1], u[0]])

        for r in rows:
            if r.kind in ("dir", "keep"):
                n = normal(r.i)
                if not g.fixed[r.i]:
                    add([(r.i, 1, n), (r.i, 0, -n)])
            elif r.kind == "meet":
                for c in np.eye(2):
                    add([(r.i, r.e, c), (r.j, r.f, -c)])
            else:  # on：端点落在墙 j 的直线上。line：两段墙共线，方向由各自的 dir 约束保证
                n = normal(r.j)
                add([(r.i, r.e, n), (r.j, 0, -n)])
        if not free or not a:
            return x, max([abs(v) for v in b], default=0.0)
        a, b = np.array(a), np.array(b)
        start = np.concatenate([x0[i].ravel() for i in free])
        step = scale @ np.linalg.lstsq(a @ scale, b - a @ start, rcond=1e-10)[0]
        new = x0.copy()
        for i, k in free.items():
            new[i] = (start + step)[k:k + 4].reshape(2, 2)
        left = float(np.abs(a @ (start + step) - b).max())
        shift = float(np.abs(new - x).max())
        x = new
        if min(length(s) for s in x) <= EPS:
            return x, math.inf
        if shift <= 1e-9 * max(1.0, float(np.abs(x).max())):
            break
    else:
        left = math.inf
    return x, left


def _core(g, p, rows, x0, along):
    """删除法求极小矛盾子集：逐条试删，删后仍矛盾则确实不需要它。"""
    core = list(rows)
    for r in rows:
        rest = [k for k in core if k is not r]
        if _project(g, p, rest, x0, along)[1] > 1e-6:
            core = rest
    return core


def _solve(g, p, decisions):
    dropped = []
    if not g.ids:
        return g.x.copy(), dropped
    origin = g.x.reshape(-1, 2).mean(axis=0)  # 移到原点附近，减小大坐标的舍入
    x0 = g.x - origin
    rows = _rows(g, decisions)
    while True:
        along = _limits(g, p, decisions)
        x, left = _project(g, p, rows, x0, along)
        if left > 1e-6:
            suspects = _core(g, p, rows, x0, along)
            code, text = "CONSTRAINT_CONFLICT", "几何关系互相矛盾，已放弃其中一条"
        else:
            far = _too_far(p, x0, x, along)
            if not far:
                break
            suspects = [r for r in rows if far & {r.i, r.j}]
            code, text = "MOVE_LIMIT", "满足该关系需要的位移超出容差"
        # 斜墙的原方向是期望，不是必须。先放开它，再放弃偏差最大的修正性约束
        soft = [r for r in suspects if r.kind == "keep"]
        victims = soft or [r for r in suspects if r.size > 0] or [r for r in rows if r.size > 0] or rows
        worst = max(victims, key=lambda r: (r.size, r.i, r.j or 0))
        rows = [r for r in rows if r is not worst]
        if worst.kind == "keep":
            continue
        objects = [g.ids[worst.i]] + ([g.ids[worst.j]] if worst.j is not None else [])
        gap = next((d for d in decisions if d["action"] != "review" and (d["gap"].i, d["gap"].e, d["gap"].j, d["gap"].f)
                    == (worst.i, worst.e, worst.j, worst.f)), None)
        if gap:
            gap.update(action="review", reason=text)
        else:
            dropped.append(conflict(code, objects, worst.size, text))
    return x + origin, dropped


def _too_far(p, x0, x, along):
    far = set()
    for i, e in np.ndindex(along.shape):
        u, move = unit(heading(x0[i])), x[i, e] - x0[i, e]
        if abs(cross(u, move)) > 2 * p.tol + EPS or abs(move @ u) > along[i, e] + EPS or (x[i, 1] - x[i, 0]) @ u <= 0:
            far.add(i)
    return far


# ---- 写回 ----

def _assemble(plan, g, decisions, x):
    """按新坐标写墙，合并接续的共线墙，并重算受影响开口的区间。原对象不变。"""
    new = copy.deepcopy(plan)
    walls = {w["wall_id"]: w for w in new["walls"]}
    place = {o["opening_id"]: gr.opening_segment(plan, o) for o in plan["openings"] if o["host_wall_id"]}
    touched = set()
    for i, k in enumerate(g.ids):
        for e, name in enumerate(("start", "end")):
            if math.dist(x[i, e], g.x[i, e]) > EPS:
                walls[k][name] = [float(v) for v in x[i, e]]
                touched.add(k)
    root = {i: i for i in range(len(g.ids))}

    def find(i):
        while root[i] != i:
            i = root[i]
        return i

    for d in decisions:
        if d["action"] != "review" and d["gap"].f is not None:
            root[find(d["gap"].i)] = find(d["gap"].j)
    groups = {}
    for i in root:
        groups.setdefault(find(i), []).append(i)
    into = {}
    for group in groups.values():
        if len(group) == 1:
            continue
        keep = max(group, key=lambda i: (length(g.x[i]), g.ids[i]))  # 保留最长一段的编号
        w = walls[g.ids[keep]]
        base = np.array(w["start"], float)
        u = np.array(w["end"], float) - base
        points = [np.array(walls[g.ids[i]][n], float) for i in group for n in ("start", "end")]
        points.sort(key=lambda q: float((q - base) @ u))
        w["start"], w["end"] = ([float(v) for v in q] for q in (points[0], points[-1]))
        into |= {g.ids[i]: g.ids[keep] for i in group}
        touched |= {g.ids[i] for i in group}
    new["walls"] = [w for w in new["walls"] if into.get(w["wall_id"], w["wall_id"]) == w["wall_id"]]
    for o in new["openings"]:
        if o["host_wall_id"] in touched:
            o["host_wall_id"] = into.get(o["host_wall_id"], o["host_wall_id"])
            o["interval"] = _interval(walls[o["host_wall_id"]], place[o["opening_id"]], keep_width=True)
    return new, into


def _interval(wall, seg, keep_width=False):
    a, b = np.array(wall["start"], float), np.array(wall["end"], float)
    size = math.dist(a, b)
    u = (b - a) / size
    lo, hi = sorted(float((q - a) @ u) for q in seg)
    if keep_width:  # 移墙只平移开口，不改变宽度
        mid, wide = (lo + hi) / 2, length(seg)
        lo, hi = mid - wide / 2, mid + wide / 2
    if -EPS <= lo < 0:
        lo = 0.0
    if size < hi <= size + EPS:
        hi = size
    return {"from": lo, "to": hi}


def _host(plan, g, p, decisions, signs, into):
    """断口内的开口挂到接续后的墙。其余孤立开口找唯一合适的墙，分不出就交人。"""
    walls = {w["wall_id"]: w for w in plan["walls"]}
    openings = {o["opening_id"]: o for o in plan["openings"]}
    hosted, review = [], []

    def put(k, wall_id, seg):
        iv = _interval(walls[wall_id], seg)
        size = math.dist(walls[wall_id]["start"], walls[wall_id]["end"])
        iv = {"from": max(iv["from"], 0.0) if iv["from"] > -2 * p.tol else iv["from"],
              "to": min(iv["to"], size) if iv["to"] < size + 2 * p.tol else iv["to"]}
        taken = [o["interval"] for o in plan["openings"] if o["host_wall_id"] == wall_id and o["opening_id"] != k]
        if iv["from"] < 0 or iv["to"] > size or iv["from"] >= iv["to"] or \
                any(iv["from"] < t["to"] and t["from"] < iv["to"] for t in taken):
            return False
        openings[k].update(host_wall_id=wall_id, interval=iv)
        hosted.append(k)
        return True

    handled = set()
    for d in decisions:
        handled |= set(d["openings"])
        if d["action"] == "opening":
            wall_id = into.get(d["walls"][0], d["walls"][0])
            if not put(d["openings"][0], wall_id, signs[d["openings"][0]][1]):
                review.append(conflict("HOST_CONFLICT", [d["openings"][0], wall_id], None, "区间越界或与已有开口重叠"))
    for k, (o, seg) in signs.items():
        if k in handled:
            continue
        if seg is None or o["locked"]:
            review.append(conflict("HOST_UNKNOWN", [k], None, "没有位置信息" if seg is None else "开口已锁定"))
            continue
        fits = []
        for w in plan["walls"]:
            if w["review"] == "rejected" or w["wall_id"] not in g.ids:
                continue
            a, b = np.array(w["start"], float), np.array(w["end"], float)
            u = (b - a) / math.dist(a, b)
            side = abs(cross(u, seg.mean(axis=0) - a))
            lo, hi = sorted((seg - a) @ u)
            if side <= p.tol + half(w) and abs(cross(u, seg[1] - seg[0])) <= 2 * p.tol \
                    and lo >= -2 * p.tol and hi <= math.dist(a, b) + 2 * p.tol:
                fits.append((side, w["wall_id"]))
        fits.sort()
        if not fits:
            review.append(conflict("HOST_UNKNOWN", [k], None, "附近没有方向和范围都合适的墙"))
        elif len(fits) > 1 and fits[1][0] - fits[0][0] <= 2 * p.tol:
            review.append(conflict("HOST_AMBIGUOUS", [k, fits[0][1], fits[1][1]], fits[1][0] - fits[0][0], "两道墙的距离相近"))
        elif not put(k, fits[0][1], seg):
            review.append(conflict("HOST_CONFLICT", [k, fits[0][1]], None, "区间越界或与已有开口重叠"))
    return hosted, review


def _changes(plan, new, g, decisions, hosted):
    why = {}
    for d in decisions:
        if d["action"] != "review":
            for k in d["walls"] if d["gap"].f is not None else d["walls"][:1]:
                why.setdefault(k, d["reason"])
    out = []
    for kind, name in (("wall", "walls"), ("opening", "openings")):
        after = {o[f"{kind}_id"]: o for o in new[name]}
        for old in plan[name]:
            k = old[f"{kind}_id"]
            if after.get(k) == old:
                continue
            reason = why.get(k, "对齐相接与方向，端点总位移最小") if kind == "wall" else \
                "孤立开口挂接到唯一合适的墙" if k in hosted else "宿主墙改变，开口随墙平移，宽度不变"
            out.append({"kind": kind, "target_id": k, "before": copy.deepcopy(old),
                        "after": copy.deepcopy(after.get(k)), "reason": reason})
    return out


def _change_set(plan, changes, change_set_id, created_at):
    locked = sorted(o[k] for name, k in (("walls", "wall_id"), ("openings", "opening_id")) for o in plan[name] if o["locked"])
    if {c["target_id"] for c in changes} & set(locked):
        raise AssertionError("内部错误：提案触及锁定对象")
    return {"contract": "change_set", "contract_version": "1.0", "change_set_id": change_set_id,
            "project_id": plan["project_id"], "plan_id": plan["plan_id"], "base_version": plan["version"],
            "base_sha256": digest(plan), "changes": changes, "protected_ids": locked,
            "checks": [{"rule": "锁定对象未改动", "rule_version": "poc-0.1", "outcome": "pass", "detail": None}],
            "status": "proposed", "approval": None, "result_version": None, "created_at": created_at}
