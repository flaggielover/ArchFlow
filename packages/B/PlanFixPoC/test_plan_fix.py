"""PlanFixPoC 自测。平面全部由程序合成，不含真实建筑。"""
import ast
import copy
import csv
import importlib.util
import json
import math
from pathlib import Path
import random

import numpy as np
import pytest

from packages.B.PlanFixPoC import fixtures as fx, graph, repair as rp, study

HERE = Path(__file__).resolve().parent
CONTRACTS = HERE.parents[2] / "contracts" / "v1"
P = graph.Params(tol=20, max_angle=5, min_opening=600, max_gap=1500)
spec = importlib.util.spec_from_file_location("archflow_contract_check", CONTRACTS / "check.py")
contract = importlib.util.module_from_spec(spec)
spec.loader.exec_module(contract)


def fix(walls, openings=(), places=None, params=P):
    return rp.repair(fx.plan(walls, openings), params, "chg_synthetic", fx.CREATED,
                     {f"opn_{k:0>8}": v for k, v in (places or {}).items()})


def walls_of(out):
    return {w["wall_id"].removeprefix("wal_").lstrip("0"): w for w in out.plan["walls"]}


def ends(w):
    return np.array([w["start"], w["end"]])


def codes(items):
    return [c["code"] for c in items]


def box(w=8000, h=6000):
    """四面外墙，西墙上有一个已挂接的入户门。"""
    return [fx.wall("s", (0, 0), (w, 0)), fx.wall("e", (w, 0), (w, h)), fx.wall("n", (w, h), (0, h)),
            fx.wall("w", (0, h), (0, 0))], [fx.opening("entry", "door", "w", (2000, 2900))]


def split_box(lo, hi):
    """南墙在 [lo, hi] 断开的外框。"""
    walls, openings = box()
    return [fx.wall("s1", (0, 0), (lo, 0)), fx.wall("s2", (hi, 0), (8000, 0)), *walls[1:]], openings


def contract_errors(base, out):
    records = [base, out.change_set] + ([out.plan] if out.change_set else [])
    problems = list(contract.schema_errors(records))
    bad = lambda code, i, path: problems.append((code, i, path))
    contract.check_plan(1, out.plan, bad)
    c = out.change_set
    idx = {("plan", (base["plan_id"], base["version"])): 0}
    contract.check_change(1, c, idx, lambda kind, key, i, path: base, bad)
    return problems


# ---- 正确输入保持原样 ----

def test_clean_plan_is_untouched():
    walls, openings = box()
    out = fix(walls + [fx.wall("t", (3000, 0), (3000, 6000)), fx.wall("d", (3000, 1000), (8000, 4000))],
              openings + [fx.opening("in", "door", "t", (2000, 2900))])
    assert out.change_set is None and out.before == [] and out.review == [] and out.moved == 0


def test_contract_example_is_untouched():
    records = json.loads((CONTRACTS / "examples" / "valid.json").read_text("utf8"))["records"]
    plan = next(r for r in records if r["contract"] == "plan") | {"rooms": [], "relations": []}
    out = rp.repair(plan, P, "chg_synthetic", fx.CREATED)
    assert out.change_set is None and out.plan is plan and len(graph.faces(plan)) == 2


# ---- 几何求解 ----

def test_short_corner_extends_along_the_wall():
    out = fix([fx.wall("a", (0, 0), (4900, 0)), fx.wall("b", (5000, 100), (5000, 4000))])
    w = walls_of(out)
    assert np.allclose(ends(w["a"]), [[0, 0], [5000, 0]], atol=6)
    assert np.allclose(w["a"]["end"], w["b"]["start"])
    assert out.review and set(codes(out.review)) == {"FREE_END"}


def test_projection_matches_hand_solution():
    """一道水平墙右端抬高 20，与锁定横墙无关时，两端各移 10 最省。"""
    out = fix([fx.wall("long", (0, 5000), (9000, 5000), locked=True), fx.wall("a", (0, 0), (3000, 20))])
    assert np.allclose(ends(walls_of(out)["a"])[:, 1], 10, atol=0.01)
    assert out.moved == pytest.approx(10, abs=0.1)


def test_result_is_a_constrained_minimum():
    """沿任一可行方向小幅偏离，目标值都不下降。"""
    plan, places, _ = fx.house(3, 10)
    g = graph.build(plan, P)
    decisions = [rp._decide(g, P, q, rp._signs(plan, places)) for q in g.gaps]
    x0 = g.x - g.x.reshape(-1, 2).mean(axis=0)
    rows, along = [r for r in rp._rows(g, decisions) if r.kind != "keep"], rp._limits(g, P, decisions)
    rows += [r for r in rp._rows(g, decisions) if r.kind == "keep"]
    x, left = rp._project(g, P, rows, x0, along)
    assert left < 1e-6

    def cost(y):
        total = 0
        for i in range(len(x0)):
            u = graph.unit(graph.heading(x0[i]))
            for e in (0, 1):
                m = y[i, e] - x0[i, e]
                total += (m @ u / along[i, e]) ** 2 + (graph.cross(u, m) / (2 * P.tol)) ** 2
        return total

    rng = np.random.default_rng(0)
    for _ in range(30):  # 从别处投影得到的点都可行，且代价不应更低
        start = x0 + rng.normal(0, 3, x0.shape)
        other, left = rp._project(g, P, rows, start, along)
        if left < 1e-6 and all(abs(graph.heading(a) - graph.heading(b)) < 1e-9 for a, b in zip(x, other)):
            assert cost(other) >= cost(x) - 1e-9


@pytest.mark.parametrize("angle", [15.0001, 30, 45, 63.4, 80])
def test_oblique_junction_keeps_angle(angle):
    u = graph.unit(angle)
    far = u * 4000 / u[1]
    out = fix([fx.wall("s", (-6000, 0), (6000, 0)), fx.wall("n", (-6000, 4000), (20000, 4000)),
               fx.wall("d", 90 * u, far)])
    d, s = walls_of(out)["d"], walls_of(out)["s"]
    assert abs(graph.cross(graph.unit(graph.heading(ends(s))), np.array(d["start"]) - s["start"])) < 1e-6
    assert graph.deviation(graph.heading(ends(d)), angle, 180) < 1e-6


def test_long_slightly_oblique_wall_is_not_straightened():
    walls = [fx.wall("s", (0, 0), (9000, 0)), fx.wall("a", (0, 3000), (8000, 3000 + 8000 * math.tan(math.radians(3))))]
    out = fix(walls)
    assert out.change_set is None and "SKEW_AMBIGUOUS" in codes(out.review)


def test_moved_wall_keeps_opening_width_and_place():
    walls, openings = box()
    walls[3] = fx.wall("w", (0, 6100), (0, 100))  # 契约坐标从 y=6100 起量
    out = fix(walls, openings)
    o = next(o for o in out.plan["openings"])
    seg = graph.opening_segment(out.plan, o)
    assert o["interval"]["to"] - o["interval"]["from"] == pytest.approx(900)
    assert np.allclose(sorted(seg[:, 1]), [3200, 4100], atol=1)


# ---- 锁定与矛盾 ----

def test_locked_walls_never_move():
    walls, openings = box()
    walls[0] = fx.wall("s", (0, 10), (8000, 0), locked=True)
    out = fix(walls, openings)
    assert walls_of(out)["s"] == walls[0]
    assert out.change_set["protected_ids"] == ["wal_0000000s"]


def test_locked_opening_pins_its_wall():
    walls, _ = box()
    walls[3] = fx.wall("w", (0, 6100), (0, 100))
    out = fix(walls, [fx.opening("entry", "door", "w", (2000, 2900), locked=True)])
    assert walls_of(out)["w"] == walls[3]


def test_contradiction_is_reported_and_falls_back():
    """两道锁定墙都差一截且互不相交，无法同时满足。"""
    walls = [fx.wall("a", (0, 0), (4950, 0), locked=True), fx.wall("b", (5000, 60), (5000, 4000), locked=True)]
    out = fix(walls)
    assert out.change_set is None
    assert "CONSTRAINT_CONFLICT" in codes(out.review)


def test_only_the_contradictory_part_is_given_up():
    walls = [fx.wall("a", (0, 0), (4950, 0), locked=True), fx.wall("b", (5000, 60), (5000, 4000), locked=True),
             fx.wall("c", (-3000, 9000), (-3000, 12000)), fx.wall("d", (-2910, 12000), (0, 12000))]
    out = fix(walls)
    assert np.allclose(walls_of(out)["c"]["end"], walls_of(out)["d"]["start"])
    assert codes(out.review).count("CONSTRAINT_CONFLICT") == 1


# ---- 断口 ----

def decide(lo, hi, signs=(), **change):
    walls, openings = split_box(lo, hi)
    walls[1].update(change)
    places = {}
    for n, (kind, a, b) in enumerate(signs):
        openings.append(fx.opening(f"sign{n}", kind))
        places[f"sign{n}"] = [[a, 0], [b, 0]]
    return fix(walls, openings, places)


def test_narrow_break_is_closed_into_one_wall():
    out = decide(3000, 3300)
    assert [d["action"] for d in out.decisions] == ["close"]
    assert len(out.plan["walls"]) == 4 and np.allclose(ends(walls_of(out)["s2"]), [[0, 0], [8000, 0]])
    assert len(graph.faces(fx.plan(*split_box(3000, 3300)))) == 0 and len(graph.faces(out.plan)) == 1


def test_signed_door_becomes_a_hosted_opening():
    out = decide(3000, 3900, [("door", 3000, 3900)])
    o = next(o for o in out.plan["openings"] if o["opening_id"] == "opn_000sign0")
    assert out.decisions[0]["action"] == "opening" and o["host_wall_id"] == "wal_000000s2"
    assert (o["interval"]["from"], o["interval"]["to"]) == pytest.approx((3000, 3900))


@pytest.mark.parametrize("case, text", [
    (dict(lo=3000, hi=3900), "没有开口符号"),
    (dict(lo=3000, hi=3900, signs=[("door", 3000, 3900), ("window", 3000, 3900)]), "多个开口符号"),
    (dict(lo=3000, hi=4200, signs=[("door", 3000, 3700)]), "范围或方向不符"),
    (dict(lo=3000, hi=3300, signs=[("door", 3100, 4000)]), "范围或方向不符"),
    (dict(lo=3000, hi=3300, thickness=120), "墙厚不同"),
    (dict(lo=3000, hi=3300, thickness=None), "墙厚不同"),
    (dict(lo=3000, hi=3300, locked=True), "已锁定"),
])
def test_insufficient_evidence_goes_to_review(case, text):
    out = decide(**case)
    assert [d["action"] for d in out.decisions] == ["review"] and text in out.decisions[0]["reason"]
    assert out.change_set is None


def test_equal_width_door_and_break_look_the_same():
    """没有符号的门洞与等宽断墙，输入完全相同，只能一起交人。"""
    assert decide(3000, 3900).decisions[0]["action"] == "review"


def test_closing_must_not_seal_a_room():
    walls, _ = split_box(3000, 3500)
    out = fix(walls)
    assert out.decisions[0]["action"] == "review" and "没有出入口" in out.decisions[0]["reason"]


def test_gap_between_wall_end_and_cross_wall():
    walls, openings = box()
    out = fix(walls + [fx.wall("t", (4000, 0), (4000, 5000))],
              openings + [fx.opening("in", "door")], {"in": [[4000, 5000], [4000, 5900]]})
    t = walls_of(out)["t"]
    o = next(o for o in out.plan["openings"] if o["opening_id"] == "opn_000000in")
    assert t["end"] == pytest.approx([4000, 6000], abs=1) and o["host_wall_id"] == "wal_0000000t"
    assert (o["interval"]["from"], o["interval"]["to"]) == pytest.approx((5000, 5900))
    assert len(graph.faces(out.plan)) == 2


def test_corridor_mouth_is_not_a_gap():
    """两间房之间的走廊口：两侧墙端都已接到横墙。"""
    walls = [fx.wall("a", (0, 0), (3000, 0)), fx.wall("b", (4200, 0), (8000, 0)),
             fx.wall("c", (3000, 0), (3000, 4000)), fx.wall("d", (4200, 0), (4200, 4000))]
    assert fix(walls).decisions == []


# ---- 门窗挂接 ----

def test_window_goes_to_the_near_wall():
    walls, openings = box()
    out = fix(walls, openings + [fx.opening("win", "window")], {"win": [[2000, 5985], [3200, 5985]]})
    o = next(o for o in out.plan["openings"] if o["kind"] == "window")
    assert o["host_wall_id"] == "wal_0000000n" and out.review == []


@pytest.mark.parametrize("extra, place, code", [
    ([], [[2000, 3000], [3200, 3000]], "HOST_UNKNOWN"),
    ([], [[2000, 5900], [2050, 6100]], "HOST_UNKNOWN"),
    ([], None, "HOST_UNKNOWN"),
    ([fx.wall("n2", (100, 5790), (7900, 5790))], [[2000, 5895], [3200, 5895]], "HOST_AMBIGUOUS"),
])
def test_unclear_host_goes_to_review(extra, place, code):
    walls, openings = box()
    out = fix(walls + extra, openings + [fx.opening("win", "window")], {"win": place} if place else {})
    assert code in codes(out.review)
    assert next(o for o in out.plan["openings"] if o["kind"] == "window")["host_wall_id"] is None


def test_overlapping_opening_is_refused():
    walls, openings = box()
    out = fix(walls, openings + [fx.opening("win", "window")], {"win": [[0, 3500], [0, 4500]]})
    assert "HOST_CONFLICT" in codes(out.review)


# ---- 其他异常输入 ----

def test_bad_walls_are_reported_not_guessed():
    walls, openings = box()
    out = fix(walls + [fx.wall("zero", (1, 1), (1, 1)), fx.wall("twin", (2000, 6060), (5000, 6060))], openings)
    assert {"ZERO_LENGTH", "WALL_OVERLAP"} <= set(codes(out.review))
    assert out.change_set is None


def test_empty_plan():
    out = fix([])
    assert out.change_set is None and out.review == []


@pytest.mark.parametrize("change", [dict(tol=0), dict(tol=math.nan), dict(tol=400), dict(max_angle=20), dict(max_gap=100),
                                    dict(min_junction=90)])
def test_bad_params(change):
    with pytest.raises(ValueError):
        graph.Params(**(dict(tol=20, max_angle=5, min_opening=600, max_gap=1500) | change))


def test_refuses_rooms_and_bad_locations():
    walls, openings = box()
    with pytest.raises(ValueError, match="房间"):
        rp.repair(fx.plan(walls, openings) | {"rooms": [{}]}, P, "chg_synthetic", fx.CREATED)
    with pytest.raises(ValueError, match="孤立开口"):
        fix(walls, openings, {"entry": [[0, 0], [1, 1]]})
    with pytest.raises(ValueError, match="有限坐标"):
        fix(walls, openings + [fx.opening("win")], {"win": [[0, 0], [math.nan, 1]]})


# ---- 整体性质，随机合成平面 ----

@pytest.mark.parametrize("noise", [0, 10, 30])
def test_proposals_satisfy_contract_and_limits(noise):
    for seed in range(40):
        plan, places, _ = fx.house(seed, noise)
        saved = copy.deepcopy(plan)
        out = rp.repair(plan, P, "chg_synthetic", fx.CREATED, places)
        assert plan == saved
        assert out.change_set and contract_errors(plan, out) == []
        applied = {name: {o[f"{kind}_id"]: o for o in plan[name]} for kind, name in (("wall", "walls"), ("opening", "openings"))}
        for c in out.change_set["changes"]:
            applied[c["kind"] + "s"][c["target_id"]] = c["after"]
        for name, items in applied.items():
            assert [o for o in items.values() if o] == out.plan[name]
        assert out.moved <= math.hypot(2 * P.tol, 2 * P.tol + P.tol + fx.THICK / 2 / math.sin(math.radians(P.min_junction))) + 1e-6


def outcome(plan, places, params=P):
    out = rp.repair(plan, params, "chg_synthetic", fx.CREATED, places)
    return out, sorted((d["action"], round(d["width"], 3)) for d in out.decisions)


def test_turning_moving_renaming_and_reordering_change_nothing():
    for seed in range(25):
        plan, places, _ = fx.house(seed, 10)
        base, want = outcome(plan, places)
        r = random.Random(seed)
        angle, shift = r.uniform(0, 360), (1e5, -3e5)
        names = {w["wall_id"]: f"wal_{r.getrandbits(48):012x}" for w in plan["walls"]}
        other = copy.deepcopy(plan)
        for w in other["walls"]:
            w["wall_id"] = names[w["wall_id"]]
            w["start"], w["end"] = fx.turned(w["start"], angle, shift), fx.turned(w["end"], angle, shift)
        r.shuffle(other["walls"])
        moved, got = outcome(other, {k: [fx.turned(q, angle, shift) for q in v] for k, v in places.items()})
        assert got == want
        expect = sorted(sorted(tuple(np.round(fx.turned(w[e], angle, shift), 2) + 0.0) for e in ("start", "end")) for w in base.plan["walls"])
        actual = sorted(sorted(tuple(np.round(w[e], 2) + 0.0) for e in ("start", "end")) for w in moved.plan["walls"])
        assert np.allclose(expect, actual, atol=0.02)


def test_unit_scaling_changes_nothing():
    """坐标、墙厚和参数一起缩小 20 倍，相当于只有像素没有尺度的底图。"""
    small = graph.Params(tol=1, max_angle=5, min_opening=30, max_gap=75)
    for seed in range(15):
        plan, places, _ = fx.house(seed, 10)
        px = copy.deepcopy(plan) | {"unit": "px", "metric_source": None}
        for w in px["walls"]:
            w.update(start=[v / 20 for v in w["start"]], end=[v / 20 for v in w["end"]], thickness=w["thickness"] / 20)
        a = outcome(plan, places)[0]
        b = outcome(px, {k: [[v / 20 for v in q] for q in s] for k, s in places.items()}, small)[0]
        assert [d["action"] for d in a.decisions] == [d["action"] for d in b.decisions]
        assert np.allclose([ends(w) for w in a.plan["walls"]], [ends(w) * 20 for w in b.plan["walls"]], atol=1e-2)


def test_second_run_proposes_nothing_new():
    """对修正结果再跑一次，不应继续漂移。"""
    for seed in range(25):
        plan, places, _ = fx.house(seed, 10)
        first = rp.repair(plan, P, "chg_synthetic", fx.CREATED, places)
        left = {o["opening_id"] for o in first.plan["openings"] if o["host_wall_id"] is None}
        second = rp.repair(first.plan, P, "chg_synthetic", fx.CREATED, {k: v for k, v in places.items() if k in left})
        assert second.moved < 0.01


# ---- 防止读到答案 ----

def test_generator_and_repair_do_not_share_code():
    def imported(name):
        tree = ast.parse((HERE / name).read_text("utf8"))
        return {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    assert not imported("fixtures.py") & {"repair", "graph", "study"}
    assert not (imported("repair.py") | imported("graph.py")) & {"fixtures", "study"}


def test_results_csv_is_reproducible():
    rows = list(csv.DictReader(open(HERE / "results.csv", encoding="utf-8")))
    fresh, _ = study.run(10)
    assert [r for r in rows if r["noise"] == "10"] == [{k: str(v) for k, v in r.items()} for r in fresh]
