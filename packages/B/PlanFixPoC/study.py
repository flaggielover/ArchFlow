"""机制演示：同一批断口候选下比较几种判断。在仓库根目录运行 python -B -m packages.B.PlanFixPoC.study。

只有合成数据，不是 GEO 冻结的几何实验，不能用来判断方法优劣。
"""
import csv
import math
from pathlib import Path
import time

from packages.B.PlanFixPoC import fixtures, graph, repair

PARAMS = graph.Params(tol=20, max_angle=5, min_opening=600, max_gap=1500)  # 演示取值，单位 mm，不是规范或推荐值
SEEDS = range(300)
NOISES = (0, 10, 20, 30)  # 端点每个坐标的均匀误差上限。30 超过 tol，用来观察失效
FIELDS = ["noise", "method", "breaks", "breaks_fixed", "breaks_as_opening", "doors", "doors_sealed", "doors_kept_as_opening",
          "candidates", "auto_decided", "gaps_missed", "windows", "windows_hosted", "windows_wrong",
          "plans", "faces_correct_before", "faces_correct_after", "slants", "slant_error_before", "slant_error_after"]


def distance_rule(gaps, limit, veto):
    """只看距离的对照。veto 为真时，断口处有任何开口符号就不接续。"""
    return ["keep" if d["width"] > limit or (veto and d["openings"]) else "close" for d in gaps]


def match(g, gaps, truth):
    """按断口中点把候选对应到真值。"""
    out = {}
    for n, d in enumerate(gaps):
        gap = d["gap"]
        u = graph.unit(graph.heading(g.x[gap.i])) * (1 if gap.e else -1)
        mid = g.x[gap.i][gap.e] + u * gap.width / 2
        k = min(range(len(truth["gaps"])), key=lambda k: math.dist(mid, truth["gaps"][k]["mid"]), default=None)
        if k is not None and math.dist(mid, truth["gaps"][k]["mid"]) <= truth["gaps"][k]["width"] / 2 + 100:
            out[k] = n
    return out


def tally(row, truth, pairs, actions):
    row["candidates"] += len(actions)
    row["auto_decided"] += sum(a != "review" for a in actions)
    for k, t in enumerate(truth["gaps"]):
        action = actions[pairs[k]] if k in pairs else None
        row["gaps_missed"] += action is None
        if t["kind"] == "break":
            row["breaks"] += 1
            row["breaks_fixed"] += action == "close"
            row["breaks_as_opening"] += action == "opening"
        else:
            row["doors"] += 1
            row["doors_sealed"] += action == "close"
            row["doors_kept_as_opening"] += action == "opening"


def slant_error(plan, truth):
    return [graph.deviation(math.degrees(math.atan2(w["end"][1] - w["start"][1], w["end"][0] - w["start"][0])),
                            truth["slant"][w["wall_id"]], 180) for w in plan["walls"] if w["wall_id"] in truth["slant"]]


def run(noise, seeds=SEEDS):
    methods = ["distance_1500", "distance_600", "distance_600_sign", "constraint"]
    rows = {m: dict.fromkeys(FIELDS, 0) | {"noise": noise, "method": m} for m in methods}
    before, after, spent = [], [], []
    for seed in seeds:
        plan, places, truth = fixtures.house(seed, noise)
        start = time.perf_counter()
        out = repair.repair(plan, PARAMS, "chg_synthetic", fixtures.CREATED, places)
        spent.append(time.perf_counter() - start)
        g = graph.build(plan, PARAMS)
        pairs = match(g, out.decisions, truth)
        for m, actions in {"distance_1500": distance_rule(out.decisions, PARAMS.max_gap, False),
                           "distance_600": distance_rule(out.decisions, PARAMS.min_opening, False),
                           "distance_600_sign": distance_rule(out.decisions, PARAMS.min_opening, True),
                           "constraint": [d["action"] for d in out.decisions]}.items():
            tally(rows[m], truth, pairs, actions)
        row = rows["constraint"]
        row["plans"] += 1
        row["faces_correct_before"] += len(graph.faces(plan)) == truth["faces"]
        row["faces_correct_after"] += len(graph.faces(out.plan)) == truth["faces"]
        hosts = {o["opening_id"]: truth["walls"].get(o["host_wall_id"]) for o in out.plan["openings"]}
        for k, name in truth["hosts"].items():
            row["windows"] += 1
            row["windows_hosted"] += hosts[k] == name
            row["windows_wrong"] += hosts[k] not in (None, name)
        before += slant_error(plan, truth)
        after += slant_error(out.plan, truth)
    row["slants"] = len(before)
    for name, values in (("slant_error_before", before), ("slant_error_after", after)):
        row[name] = round(max(values), 4) if values else ""
    for m in methods[:-1]:  # 对照只比较断口判断，没有求解和挂接
        for f in FIELDS[FIELDS.index("windows"):]:
            rows[m][f] = ""
    return list(rows.values()), spent


def main():
    rows = []
    for noise in NOISES:
        part, spent = run(noise)
        rows += part
        spent.sort()
        print(f"误差 {noise}：单例耗时中位 {spent[len(spent) // 2] * 1000:.0f} ms，最长 {spent[-1] * 1000:.0f} ms")
    with open(Path(__file__).with_name("results.csv"), "w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, FIELDS, lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


if __name__ == "__main__":
    main()
