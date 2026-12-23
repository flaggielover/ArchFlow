#!/usr/bin/env python3
"""核对共享契约：Schema、跨记录规则和正反例。

用法：python3 check.py        只核对
      python3 check.py --lock 核对通过后重写 manifest.json 的摘要
依赖：jsonschema 4.26、rfc8785 0.1.4
这是契约的验收工具，不是产品代码。
"""
import copy, hashlib, json, math, re, sys
from datetime import datetime, timezone
from pathlib import Path

import rfc8785
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

HERE = Path(__file__).resolve().parent
SCHEMAS = {p.name.split(".")[0]: json.loads(p.read_text("utf8")) for p in sorted((HERE / "schemas").glob("*.json"))}
REGISTRY = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in SCHEMAS.values())
KEYS = {
    "design_brief": lambda r: (r["design_brief_id"], r["version"]),
    "plan": lambda r: (r["plan_id"], r["version"]),
    "scene": lambda r: (r["scene_id"], r["version"]),
    "experiment_sample": lambda r: r["sample_id"],
    "experiment_batch": lambda r: r["batch_id"],
    "experiment_attempt": lambda r: (r["run_id"], r["attempt_id"], r["event_no"]),
}
PLAN_LISTS = {"wall": "walls", "opening": "openings", "room": "rooms", "relation": "relations"}


def digest(value):
    return hashlib.sha256(rfc8785.dumps(value)).hexdigest()


def when(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def bad_dates(node, path):
    """找出格式正确但日历上不存在的时间，例如 2 月 30 日。"""
    if isinstance(node, (dict, list)):
        for k, v in node.items() if isinstance(node, dict) else enumerate(node):
            yield from bad_dates(v, f"{path}/{k}")
    elif isinstance(node, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{1,6})?Z", node):
        try:
            when(node)
        except ValueError:
            yield path


def schema_errors(records):
    found = []
    for i, rec in enumerate(records):
        name = rec.get("contract")
        if name not in SCHEMAS or name == "common":
            found.append(("SCHEMA_INVALID", f"/{i}/contract"))
            continue
        for e in Draft202012Validator(SCHEMAS[name], registry=REGISTRY).iter_errors(rec):
            found.append(("SCHEMA_INVALID", "/" + "/".join(map(str, [i, *e.absolute_path]))))
        found += [("SCHEMA_INVALID", p) for p in bad_dates(rec, f"/{i}")]
    return found


def oriented(asset):
    w, h = asset["pixel_size"]["width"], asset["pixel_size"]["height"]
    return (h, w) if (asset["exif_orientation"] or 1) >= 5 else (w, h)


def forward(n, p):
    """源图坐标到归一图坐标。横纵系数分别计算。"""
    c, s, o = n["crop"], n["scaled_size"], n["offset"]
    return ((p[0] - c["x"]) * s["width"] / c["width"] + o["x"], (p[1] - c["y"]) * s["height"] / c["height"] + o["y"])


def sources(asset, idx):
    """文件的直接来源。生成结果的来源是那次任务的输入图和条件图。"""
    o = asset["origin"]
    if o["type"] == "derived":
        ids = [o["parent_asset_id"]]
    elif o["type"] == "run_output" and ("run", o["run_id"]) in idx:
        q = idx["run", o["run_id"]]["request"]
        ids = [q["input_asset_id"]] + [idx["control", c["control_id"]]["asset_id"] for c in q["controls"] if ("control", c["control_id"]) in idx]
    else:
        ids = []
    return [idx["asset", x] for x in ids if ("asset", x) in idx]


def rights_end(asset, idx):
    """文件及其全部上游中最早的到期或撤回时刻。没有期限时返回 None。"""
    ends, todo, seen = [], [asset], set()
    while todo:
        a = todo.pop()
        if a["asset_id"] in seen:
            continue
        seen.add(a["asset_id"])
        ends += [when(a["rights"][f]) for f in ("expires_at", "revoked_at") if a["rights"][f]]
        todo += sources(a, idx)
    return min(ends, default=None)


def use_times(run, as_of):
    """任务使用文件的时刻：提交、每次开始执行。还有待执行的部分时，再加上核对时刻。

    已经结束、正在执行或待核的尝试只看当时，因此撤回不会否定合法的旧记录。
    """
    atts = run["attempts"]
    times = [when(run["created_at"])] + [when(a["started_at"]) for a in atts if a["started_at"]]
    waiting = run["status"] in ("queued", "running") and not any(a["status"] == "running" for a in atts)
    if waiting or any(a["status"] == "queued" for a in atts):
        times.append(as_of)
    return [] if run["status"] == "draft" else times


def in_cycle(start, step):
    """沿 step 走回起点即为循环引用。"""
    todo, seen = list(step(start)), set()
    while todo:
        x = todo.pop()
        if x == start:
            return True
        if x not in seen:
            seen.add(x)
            todo += step(x)
    return False


def rule_errors(records, as_of):
    """跨记录规则。只在 Schema 全部通过后调用。as_of 是核对时刻，只影响还没执行的任务。"""
    out, idx = [], {}
    for i, r in enumerate(records):
        key = KEYS.get(r["contract"], lambda r: r[r["contract"] + "_id"])(r)
        if (r["contract"], key) in idx:
            out.append(("REF_MISSING", f"/{i}"))  # 编号重复，引用不再唯一
        idx[r["contract"], key] = r

    def bad(code, i, path):
        out.append((code, f"/{i}{path}"))

    def ref(kind, key, i, path):
        """取被引用记录，同时核对项目归属。"""
        if key is None:
            return None
        t = idx.get((kind, key))
        if t is None:
            bad("REF_MISSING", i, path)
        elif t.get("project_id", records[i]["project_id"]) != records[i]["project_id"]:
            bad("PROJECT_MISMATCH", i, path)
            return None
        return t

    seen_keys, seen_views, result_of = {}, {}, {}
    for r in records:
        if r["contract"] == "result" and r["status"] == "valid":
            result_of.setdefault((r["run_id"], r["attempt_no"]), []).append(r)

    for i, r in enumerate(records):
        kind = r["contract"]
        if "project_id" in r and kind != "project":
            ref("project", r["project_id"], i, "/project_id")

        if kind == "asset":
            if r["origin"]["type"] == "derived":
                ref("asset", r["origin"]["parent_asset_id"], i, "/origin/parent_asset_id")
                end = rights_end(r, idx)
                if end and when(r["created_at"]) >= end:
                    bad("AUTH_DENIED", i, "/created_at")
            rank = {"denied": 0, "unknown": 1, "allowed": 2}
            for f in ("local_use", "external_processing"):
                if any(rank[r["rights"][f]] > rank[p["rights"][f]] for p in sources(r, idx)):
                    bad("RIGHTS_WIDENED", i, f"/rights/{f}")
            if in_cycle(r["asset_id"], lambda x: [p["asset_id"] for p in sources(idx["asset", x], idx)]):
                bad("STATE_INCONSISTENT", i, "/origin")

        elif kind == "source_view":
            src, n, v = ref("asset", r["asset_id"], i, "/asset_id"), r["normalization"], r["verification"]
            ref("variant", r["variant_id"], i, "/variant_id")
            if src and v["status"] == "verified" and v["registered_sha256"] != src["sha256"]:
                bad("DIGEST_MISMATCH", i, "/verification/registered_sha256")
            if src and v["status"] == "verified":
                other = seen_views.setdefault((r["project_id"], src["sha256"]), r["variant_id"])
                if other != r["variant_id"]:
                    bad("AMBIGUOUS_SOURCE", i, "/variant_id")
            if n:
                norm = ref("asset", n["asset_id"], i, "/normalization/asset_id")
                c, s, o, t = n["crop"], n["scaled_size"], n["offset"], n["target_size"]
                ok = s["width"] + o["x"] <= t["width"] and s["height"] + o["y"] <= t["height"]
                # 等比缩放：允许某一边取整造成至多 1 像素差
                ok = ok and (abs(c["height"] * s["width"] / c["width"] - s["height"]) <= 1 or abs(c["width"] * s["height"] / c["height"] - s["width"]) <= 1)
                if src:
                    w, h = oriented(src)
                    ok = ok and c["x"] + c["width"] <= w and c["y"] + c["height"] <= h
                if norm:
                    ok = ok and norm["pixel_size"] == t and (norm["exif_orientation"] or 1) == 1
                    ok = ok and norm["origin"].get("parent_asset_id") == r["asset_id"]
                if not ok:
                    bad("TRANSFORM_INVALID", i, "/normalization")
                for k, a in enumerate(r["anchors"]):
                    x, y = forward(n, a["source"])
                    if max(abs(x - a["normalized"][0]), abs(y - a["normalized"][1])) > 1:
                        bad("TRANSFORM_INVALID", i, f"/anchors/{k}")
                if v["status"] == "verified" and any(len({a["source"][d] for a in r["anchors"]}) < 2 for d in (0, 1)):
                    bad("TRANSFORM_INVALID", i, "/anchors")

        elif kind == "design_brief":
            view = ref("source_view", r["source_view_id"], i, "/source_view_id")
            if view and r["camera"]["mode"] == "source":
                for f, known in (("view", view["view_type"]), ("projection", view["projection"])):
                    if known not in ("unknown", r[f]):
                        bad("SOURCE_MISMATCH", i, "/" + f)
            if len({m["part"] for m in r["materials"]}) != len(r["materials"]):
                bad("PARAMETER_INVALID", i, "/materials")

        elif kind == "variant":
            ps = r["parameters"]
            if len({p["name"] for p in ps}) != len(ps):
                bad("PARAMETER_INVALID", i, "/parameters")
            for k, p in enumerate(ps):
                vals = p["value"] if isinstance(p["value"], list) else [p["value"]]
                if not all(p["minimum"] <= x <= p["maximum"] for x in vals):
                    bad("PARAMETER_INVALID", i, f"/parameters/{k}/value")
            if digest(ps) != r["parameters_sha256"]:
                bad("DIGEST_MISMATCH", i, "/parameters_sha256")
            base = ref("variant", r["base_variant_id"], i, "/base_variant_id")
            if in_cycle(r["variant_id"], lambda x: [v["base_variant_id"] for v in [idx.get(("variant", x))] if v and v["base_variant_id"]]):
                bad("STATE_INCONSISTENT", i, "/base_variant_id")
            now = {p["name"]: (p["unit"], p["value"]) for p in ps}
            old = {p["name"]: (p["unit"], p["value"]) for p in base["parameters"]} if base else now
            if sorted(n for n in now.keys() | old.keys() if now.get(n) != old.get(n)) != sorted(r["changed_parameters"]):
                bad("VARIANT_DIFF_MISMATCH", i, "/changed_parameters")

        elif kind == "control":
            view = ref("source_view", r["source_view_id"], i, "/source_view_id")
            img, src = ref("asset", r["asset_id"], i, "/asset_id"), ref("asset", r["input_asset_id"], i, "/input_asset_id")
            norm = view and view["normalization"]
            if not (view and img and src):
                continue
            host = r["kind"] == "depth" and r["depth"]["origin"] == "host_channel"
            if not norm or img["pixel_size"] != norm["target_size"]:
                bad("CONTROL_MISMATCH", i, "/asset_id")
            elif img["origin"].get("parent_asset_id") != r["input_asset_id"]:
                bad("CONTROL_MISMATCH", i, "/asset_id")
            if norm and not host and r["input_asset_id"] != norm["asset_id"]:
                bad("CONTROL_MISMATCH", i, "/input_asset_id")
            if host and r["depth"]["export_batch"] != view["host"]["export_batch"]:
                bad("CONTROL_MISMATCH", i, "/depth/export_batch")
            if r["canny"] and r["canny"]["low_threshold"] >= r["canny"]["high_threshold"]:
                bad("PARAMETER_INVALID", i, "/canny/low_threshold")

        elif kind == "run":
            check_run(i, r, idx, ref, bad, seen_keys, result_of, as_of)

        elif kind == "plan":
            ref("source_view", r["source_view_id"], i, "/source_view_id")
            if r["parent_version"] is not None and r["parent_version"] >= r["version"]:
                bad("STATE_INCONSISTENT", i, "/parent_version")
            elif r["parent_version"] is not None:
                ref("plan", (r["plan_id"], r["parent_version"]), i, "/parent_version")
            check_plan(i, r, bad)

        elif kind == "change_set":
            check_change(i, r, idx, ref, bad)

        elif kind == "scene":
            check_scene(i, r, ref, bad)

        elif kind == "lesson_evidence":
            same = r["rater"]["code"] == r["participant_code"]
            if same != (r["rater"]["role"] == "self"):
                bad("ROLE_CONFLICT", i, "/rater/code")
            work = r["work"]
            if ("project", work["project_id"]) not in idx:
                bad("REF_MISSING", i, "/work/project_id")
            made = idx.get(("result", work["result_id"]))
            if work["result_id"] is not None and made is None:
                bad("REF_MISSING", i, "/work/result_id")
            elif made and made["project_id"] != work["project_id"]:
                bad("PROJECT_MISMATCH", i, "/work/result_id")
            elif made and ("asset", made["asset_id"]) in idx and idx["asset", made["asset_id"]]["sha256"] != work["work_sha256"]:
                bad("DIGEST_MISMATCH", i, "/work/work_sha256")

        elif kind == "result":
            run, img = ref("run", r["run_id"], i, "/run_id"), ref("asset", r["asset_id"], i, "/asset_id")
            if run:
                att = next((a for a in run["attempts"] if a["attempt_no"] == r["attempt_no"]), None)
                if att is None:
                    bad("REF_MISSING", i, "/attempt_no")
                elif r["status"] == "valid" and att["status"] != "succeeded":
                    bad("STATE_INCONSISTENT", i, "/attempt_no")
                elif r["status"] == "valid" and r["attempt_no"] != run["effective_attempt_no"]:
                    bad("STATE_INCONSISTENT", i, "/attempt_no")  # 整个任务只有胜出的那次可以有有效结果
                cap = idx.get(("capability", run["request"]["capability_id"]))
                if cap and r["simulated"] != (cap["mode"] == "simulated"):
                    bad("SIMULATION_MISLABELED", i, "/simulated")
            if img and img["origin"] != {"type": "run_output", "run_id": r["run_id"], "attempt_no": r["attempt_no"]}:
                bad("DIGEST_MISMATCH", i, "/asset_id")
    check_experiment(records, idx, bad, as_of)
    return out


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def along(wall, p):
    """点在墙中心线上的位置。不在线上时返回 None。"""
    length = dist(wall["start"], wall["end"])
    ux, uy = ((wall["end"][d] - wall["start"][d]) / length for d in (0, 1))
    x, y = p[0] - wall["start"][0], p[1] - wall["start"][1]
    pos = x * ux + y * uy
    return pos if abs(x * uy - y * ux) < 1e-6 and -1e-6 <= pos <= length + 1e-6 else None


def check_plan(i, r, bad):
    ids = [o[k + "_id"] for k, name in PLAN_LISTS.items() for o in r[name]]
    if len(set(ids)) != len(ids):
        bad("TOPOLOGY_INVALID", i, "")
    c = r["calibration"]
    if c:
        px = dist(c["start_px"], c["end_px"])
        if px == 0 or abs(c["length_mm"] / px - c["mm_per_px"]) > 1e-6 * c["mm_per_px"]:
            bad("SCALE_UNKNOWN", i, "/calibration")
    walls = {}
    for k, w in enumerate(r["walls"]):
        if dist(w["start"], w["end"]) == 0:
            bad("TOPOLOGY_INVALID", i, f"/walls/{k}")
        else:
            walls[w["wall_id"]] = w
    taken = {}
    openings = {o["opening_id"]: o for o in r["openings"]}
    for k, o in enumerate(r["openings"]):
        if o["host_wall_id"] is None:
            if r["state"] == "confirmed" and o["review"] != "rejected":
                bad("HOST_MISSING", i, f"/openings/{k}/host_wall_id")
            continue
        w = walls.get(o["host_wall_id"])
        if w is None:
            bad("HOST_MISSING", i, f"/openings/{k}/host_wall_id")
            continue
        a, b = o["interval"]["from"], o["interval"]["to"]
        if a >= b or b > dist(w["start"], w["end"]) + 1e-6 or any(a < y and x < b for x, y in taken.get(o["host_wall_id"], [])):
            bad("TOPOLOGY_INVALID", i, f"/openings/{k}/interval")
        taken.setdefault(o["host_wall_id"], []).append((a, b))
    spans = {}  # 房间沿每道墙占用的区段
    for k, room in enumerate(r["rooms"]):
        for ring, path, sign in [(room["outer"], "outer", 1)] + [(h, f"holes/{n}", -1) for n, h in enumerate(room["holes"])]:
            area = sum(e["start"][0] * e["end"][1] - e["end"][0] * e["start"][1] for e in ring)
            if any(e["end"] != ring[(n + 1) % len(ring)]["start"] for n, e in enumerate(ring)) or area * sign <= 0:
                bad("TOPOLOGY_INVALID", i, f"/rooms/{k}/{path}")
            for n, e in enumerate(ring):
                if e["wall_id"] is None:
                    continue
                w = walls.get(e["wall_id"])
                ends = [along(w, e[x]) for x in ("start", "end")] if w else [None]
                if None in ends:
                    bad("TOPOLOGY_INVALID", i, f"/rooms/{k}/{path}/{n}")
                else:
                    spans.setdefault((room["room_id"], e["wall_id"]), []).append((min(ends), max(ends)))
    rooms = {x["room_id"] for x in r["rooms"]} | {"exterior"}
    for k, e in enumerate(r["relations"]):
        if e["a"] == e["b"] or not {e["a"], e["b"]} <= rooms:
            bad("TOPOLOGY_INVALID", i, f"/relations/{k}")
            continue
        sides = [x for x in (e["a"], e["b"]) if x != "exterior"]
        if e["kind"] == "passage" and e["via"] is not None:
            o = openings.get(e["via"])
            good = o and o["kind"] in ("door", "passage") and o["review"] == "confirmed" and o["host_wall_id"]
            good = good and all(any(a - 1e-6 <= o["interval"]["from"] and o["interval"]["to"] <= b + 1e-6 for a, b in spans.get((x, o["host_wall_id"]), [])) for x in sides)
        elif e["via"] is not None:
            good = e["via"] in walls and all((x, e["via"]) in spans for x in sides)
            if good and len(sides) == 2:
                good = any(min(b, d) - max(a, c) > 1e-6 for a, b in spans[sides[0], e["via"]] for c, d in spans[sides[1], e["via"]])
        else:
            good = True
        if not good:
            bad("TOPOLOGY_INVALID", i, f"/relations/{k}/via")


def check_change(i, r, idx, ref, bad):
    base = ref("plan", (r["plan_id"], r["base_version"]), i, "/base_version")
    if base is None:
        return
    if digest(base) != r["base_sha256"]:
        bad("DIGEST_MISMATCH", i, "/base_sha256")
    latest = max(v for (k, key) in idx if k == "plan" and key[0] == r["plan_id"] for v in [key[1]])
    if r["status"] in ("proposed", "approved") and latest != r["base_version"]:
        bad("VERSION_STALE", i, "/base_version")
    want = {k: {o[k + "_id"]: o for o in base[name]} for k, name in PLAN_LISTS.items()}
    for n, c in enumerate(r["changes"]):
        k, old = c["kind"], want[c["kind"]].get(c["target_id"])
        if old != c["before"] or c["before"] == c["after"]:
            bad("VERSION_STALE", i, f"/changes/{n}/before")
        if c["target_id"] in r["protected_ids"] or (old and old.get("locked")):
            bad("OBJECT_LOCKED", i, f"/changes/{n}/target_id")
        if c["after"] is None:
            want[k].pop(c["target_id"], None)
        elif c["after"][k + "_id"] != c["target_id"]:
            bad("REF_MISSING", i, f"/changes/{n}/after")
        else:
            want[k][c["target_id"]] = c["after"]
    if r["approval"] and r["approval"]["changes_sha256"] != digest(r["changes"]):
        bad("APPROVAL_MISSING", i, "/approval/changes_sha256")
    if r["status"] in ("approved", "applied") and any(c["outcome"] != "pass" for c in r["checks"]):
        bad("TOPOLOGY_INVALID", i, "/checks")
    if r["status"] == "applied":
        new = ref("plan", (r["plan_id"], r["result_version"]), i, "/result_version")
        if new and (new["parent_version"] != r["base_version"] or any({o[k + "_id"]: o for o in new[name]} != want[k] for k, name in PLAN_LISTS.items())):
            bad("STATE_INCONSISTENT", i, "/result_version")


def check_scene(i, r, ref, bad):
    plan = ref("plan", (r["plan"]["plan_id"], r["plan"]["version"]), i, "/plan") if r["plan"] else None
    known = {o[k + "_id"] for k, name in PLAN_LISTS.items() for o in plan[name]} if plan else set()
    if plan and plan["unit"] != "mm":
        bad("SCALE_UNKNOWN", i, "/plan")
    if len({o["object_id"] for o in r["objects"]}) != len(r["objects"]):
        bad("REF_MISSING", i, "/objects")
    for k, o in enumerate(r["objects"]):
        if o["source"]["type"] == "plan" and o["source"]["id"] not in known:
            bad("REF_MISSING", i, f"/objects/{k}/source/id")
        if abs(math.hypot(*o["rotation_quaternion"]) - 1) > 1e-6:
            bad("TRANSFORM_INVALID", i, f"/objects/{k}/rotation_quaternion")
        if r["status"] == "ready" and (o["resource"] is None or o["review"] != "confirmed"):
            bad("REF_MISSING", i, f"/objects/{k}/resource")


def check_experiment(records, idx, bad, as_of):
    split, group, outputs = {}, {}, {}
    for r in records:
        if r["contract"] == "result" and ("asset", r["asset_id"]) in idx:
            outputs.setdefault((r["run_id"], r["attempt_no"]), []).append((idx["asset", r["asset_id"]]["sha256"], r["status"]))
    for i, r in enumerate(records):
        kind = r["contract"]
        if kind == "experiment_sample":
            if split.setdefault(r["family_id"], r["split"]) != r["split"]:
                bad("SPLIT_LEAK", i, "/split")
            view = idx.get(("source_view", r["source_view_ref"]))
            if view is None:
                bad("REF_MISSING", i, "/source_view_ref")
                continue
            norm = view["normalization"] and view["normalization"]["asset_id"]
            for f, key in (("source_sha256", view["asset_id"]), ("standard_sha256", norm)):
                asset = idx.get(("asset", key))
                if asset is None or asset["sha256"] != r[f]:
                    bad("DIGEST_MISMATCH", i, "/" + f)
        elif kind == "experiment_batch":
            sample = idx.get(("experiment_sample", r["sample_id"]))
            if sample is None:
                bad("REF_MISSING", i, "/sample_id")
            elif sample_end(sample) and when(r["frozen_at"]) >= sample_end(sample):
                bad("AUTH_DENIED", i, "/sample_id")
            if ("design_brief", (r["brief_ref"]["design_brief_id"], r["brief_ref"]["version"])) not in idx:
                bad("REF_MISSING", i, "/brief_ref")
            if r["repeat_of"] is not None:
                before = idx.get(("experiment_batch", r["repeat_of"]))
                if before is None:
                    bad("REF_MISSING", i, "/repeat_of")
                elif when(before["frozen_at"]) >= when(r["frozen_at"]):  # 只能指向更早的批次，也就排除了自指和循环
                    bad("STATE_INCONSISTENT", i, "/repeat_of")
        elif kind == "experiment_attempt":
            batch, run = idx.get(("experiment_batch", r["batch_id"])), idx.get(("run", r["run_id"]))
            if batch is None or run is None:
                bad("REF_MISSING", i, "/batch_id" if batch is None else "/run_id")
                continue
            check_event(i, r, run, idx, bad, outputs)
            q, sample = run["request"], idx.get(("experiment_sample", batch["sample_id"]))
            cap = idx.get(("capability", q["capability_id"]))
            if cap and r["mode"] != "diagnostic" and (r["mode"] == "simulation") != (cap["mode"] == "simulated"):
                bad("SIMULATION_MISLABELED", i, "/mode")
            if q["brief"] != batch["brief_ref"]:
                bad("SOURCE_MISMATCH", i, "/run_id")
            if sample:
                asset = idx.get(("asset", q["input_asset_id"]))
                same = q["source_view_id"] == sample["source_view_ref"]
                # 诊断可以用另一尺寸的输入，正式尝试必须用登记的标准图
                if not same or (r["mode"] != "diagnostic" and asset and asset["sha256"] != sample["standard_sha256"]):
                    bad("SOURCE_MISMATCH", i, "/run_id")
                if cap and cap["data_egress"] == "external" and not sample["external_allowed"]:
                    bad("EGRESS_DENIED", i, "/batch_id")
                if sample_end(sample) and any(t >= sample_end(sample) for t in use_times(run, as_of)):
                    bad("AUTH_DENIED", i, "/batch_id")
            if batch["batch_kind"] == "controlled":
                if r["env_ref"] is not None and r["env_ref"] != batch["env_ref"]:
                    bad("COMPARISON_INVALID", i, "/env_ref")
                kinds = {idx["control", c["control_id"]]["kind"] for c in q["controls"] if ("control", c["control_id"]) in idx}
                if kinds != ({r["arm"]} if r["arm"] != "none" else set()):
                    bad("COMPARISON_INVALID", i, "/arm")
                shared = {k: v for k, v in q.items() if k not in ("task", "controls")}
            else:
                shared = {"input": q["input_asset_id"], "prompt": q["prompt"]["positive"]}
            if group.setdefault(r["batch_id"], shared) != shared:
                bad("COMPARISON_INVALID", i, "/run_id")


def sample_end(sample):
    return min((when(sample[f]) for f in ("expires_at", "withdrawn_at") if sample[f]), default=None)


def check_event(i, r, run, idx, bad, outputs):
    """台账事件须与任务记录一致。"""
    q, atts = run["request"], run["attempts"]
    ids = [a["attempt_id"] for a in atts]
    for f in ("attempt_id", "retry_of"):
        if r[f] is not None and r[f] not in ids:
            bad("REF_MISSING", i, "/" + f)
    if r["attempt_id"] in ids:
        n = ids.index(r["attempt_id"])
        if r["retry_of"] != (ids[n - 1] if n else None):  # 只能指向同一任务的前一次尝试
            bad("STATE_INCONSISTENT", i, "/retry_of")
        if r["status"] in ("succeeded", "failed", "cancelled") and r["status"] != atts[n]["status"]:
            bad("STATE_INCONSISTENT", i, "/status")
        if r["output_sha256"] is not None:
            made = [s for s, status in outputs.get((r["run_id"], atts[n]["attempt_no"]), []) if status == "valid" or not r["output_valid"]]
            if r["output_sha256"] not in made:
                bad("DIGEST_MISMATCH", i, "/output_sha256")
    if r["params_ref"] != run["request_sha256"]:
        bad("DIGEST_MISMATCH", i, "/params_ref")
    if r["model_ref"] != q["capability_id"]:
        bad("SOURCE_MISMATCH", i, "/model_ref")
    controls = [c["control_id"] for c in q["controls"]]
    if (r["control_ref"] not in controls) if controls else (r["control_ref"] is not None):
        bad("CONTROL_MISMATCH", i, "/control_ref")
    seed = next((s["value"] for s in q["settings"] if s["name"] == "seed"), None)
    if None not in (seed, r["seed"]) and seed != r["seed"]:
        bad("PARAMETER_INVALID", i, "/seed")
    if r["reviewer"] is not None and r["reviewer"] == r["operator"]:
        bad("ROLE_CONFLICT", i, "/reviewer")


def check_run(i, r, idx, ref, bad, seen_keys, result_of, as_of):
    q = r["request"]
    cap = idx.get(("capability", q["capability_id"]))
    if cap is None:
        return bad("REF_MISSING", i, "/request/capability_id")
    if digest(q) != r["request_sha256"]:
        bad("DIGEST_MISMATCH", i, "/request_sha256")
    if seen_keys.setdefault((r["project_id"], r["idempotency_key"]), r["request_sha256"]) != r["request_sha256"]:
        bad("IDEMPOTENCY_CONFLICT", i, "/idempotency_key")
    if q["task"] not in cap["tasks"]:
        bad("FIELD_UNSUPPORTED", i, "/request/task")

    view = ref("source_view", q["source_view_id"], i, "/request/source_view_id")
    asset = ref("asset", q["input_asset_id"], i, "/request/input_asset_id")
    parent = ref("result", q["parent_result_id"], i, "/request/parent_result_id")
    if q["brief"]:
        brief = ref("design_brief", (q["brief"]["design_brief_id"], q["brief"]["version"]), i, "/request/brief")
        # 简报锁定了源视图，任务就只能用那一张。没有锁定时不限制
        if brief and brief["source_view_id"] not in (None, q["source_view_id"]):
            bad("SOURCE_MISMATCH", i, "/request/brief")
    if parent:
        made_by = idx.get(("run", parent["run_id"]))
        if made_by and made_by["request"]["source_view_id"] != q["source_view_id"]:
            bad("SOURCE_MISMATCH", i, "/request/parent_result_id")
        if parent["status"] != "valid":
            bad("STATE_INCONSISTENT", i, "/request/parent_result_id")
    if view:
        if view["verification"]["status"] != "verified":
            bad("STATE_INCONSISTENT", i, "/request/source_view_id")
    if asset:
        allowed = {parent["asset_id"]} if parent else {view["normalization"]["asset_id"]} if view and view["normalization"] else set()
        if q["input_asset_id"] not in allowed:
            bad("REF_MISSING", i, "/request/input_asset_id")

    used = [(asset, "/request/input_asset_id")]
    kinds = []
    for k, c in enumerate(q["controls"]):
        path = f"/request/controls/{k}"
        ctl = ref("control", c["control_id"], i, path + "/control_id")
        if c["start"] >= c["end"]:
            bad("FIELD_OUT_OF_RANGE", i, path + "/start")
        if ctl:
            kinds.append(ctl["kind"])
            used.append((idx.get(("asset", ctl["asset_id"])), path + "/control_id"))
            if ctl["kind"] not in cap["control_kinds"]:
                bad("FIELD_UNSUPPORTED", i, path + "/control_id")
            if ctl["source_view_id"] != q["source_view_id"]:
                bad("CONTROL_MISMATCH", i, path + "/control_id")
    if len(set(kinds)) != len(kinds):
        bad("CONTROL_MISMATCH", i, "/request/controls")
    external = cap["data_egress"] == "external"
    for a, path in used:
        if a is None:
            continue
        if a["rights"]["local_use"] != "allowed":
            bad("AUTH_DENIED", i, path)
        if external and a["rights"]["external_processing"] != "allowed":
            bad("EGRESS_DENIED", i, path)
        end = rights_end(a, idx)
        if end and any(t >= end for t in use_times(r, as_of)):
            bad("EGRESS_DENIED" if external else "AUTH_DENIED", i, path)

    fields = {f["name"]: f for f in cap["fields"]}
    sent = [(s["name"], s["value"], s["source"], f"/request/settings/{k}") for k, s in enumerate(q["settings"])]
    if q["prompt"]["negative"] is not None:
        sent.append(("negative_prompt", q["prompt"]["negative"], "explicit", "/request/prompt/negative"))
    for k, c in enumerate(q["prompt"]["token_checks"]):
        if max(c["positive"], c["negative"] or 0) > c["limit"]:
            bad("FIELD_OUT_OF_RANGE", i, f"/request/prompt/token_checks/{k}")
    if cap["tokenizers"] and r["status"] != "draft":
        # 逐个核对名称、修订号和上限，防止漏测、换分词器或放宽上限
        key = lambda x: (x["tokenizer"], x["revision"], x["limit"])
        checks = q["prompt"]["token_checks"]
        if sorted(map(key, checks)) != sorted(map(key, cap["tokenizers"])) or (q["prompt"]["negative"] is not None and any(x["negative"] is None for x in checks)):
            bad("PARAMETER_INVALID", i, "/request/prompt/token_checks")
    if len({s[0] for s in sent}) != len(sent):
        bad("PARAMETER_INVALID", i, "/request/settings")
    for name, value, source, path in sent:
        f = fields.get(name)
        if f is None or f["support"] != "supported":
            bad("FIELD_UNSUPPORTED", i, path)
            continue
        types = {"string": str, "integer": int, "number": (int, float), "boolean": bool}[f["type"]]
        numeric = f["type"] in ("integer", "number")
        if not isinstance(value, types) or (numeric and isinstance(value, bool)):
            bad("PARAMETER_INVALID", i, path)
        elif (f["allowed"] is not None and value not in f["allowed"]) or (numeric and ((f["minimum"] is not None and value < f["minimum"]) or (f["maximum"] is not None and value > f["maximum"]))):
            bad("FIELD_OUT_OF_RANGE", i, path)
        elif source == "default" and value != f["default"]:
            bad("PARAMETER_INVALID", i, path)

    if cap["billing"] != "free" and r["status"] != "draft" and r["budget"] is None:
        bad("BUDGET_REQUIRED", i, "/budget")
    atts, eff = r["attempts"], r["effective_attempt_no"]
    if r["budget"]:
        b, known = r["budget"], [a["cost"] for a in atts if a["cost"]]
        if any(c["currency"] != b["total"]["currency"] for c in known) or sum(float(c["amount"]) for c in known) > float(b["total"]["amount"]):
            bad("BUDGET_EXCEEDED", i, "/attempts")
    if [a["attempt_no"] for a in atts] != list(range(1, len(atts) + 1)):
        bad("STATE_INCONSISTENT", i, "/attempts")
    receipts = [a["receipt_id"] for a in atts if a["receipt_id"]]
    if len(set(receipts)) != len(receipts):
        bad("DUPLICATE_RECEIPT", i, "/attempts")
    for k, a in enumerate(atts):
        if a["status"] == "pending_review" and (k + 1 < len(atts) or r["status"] != "pending_review"):
            bad("STATE_INCONSISTENT", i, f"/attempts/{k}/status")
        if a["status"] == "succeeded" and cap["mode"] == "live" and any(w["sha256"] is None for w in cap["base_weights"] + [c["weight"] for c in q["controls"] if c["weight"]]):
            bad("WEIGHT_UNPINNED", i, f"/attempts/{k}")
        n = len(result_of.get((r["run_id"], a["attempt_no"]), []))
        if n > 1 or (a["attempt_no"] == eff and n != 1):
            bad("STATE_INCONSISTENT", i, f"/attempts/{k}")
    if eff is not None and (eff > len(atts) or atts[eff - 1]["status"] != "succeeded"):
        bad("STATE_INCONSISTENT", i, "/effective_attempt_no")


def validate(records, as_of=None):
    """as_of 为核对时刻。省略时用当前时间。"""
    return schema_errors(records) or rule_errors(records, when(as_of) if as_of else datetime.now(timezone.utc))


def apply(records, case):
    """在正例上改动指定字段。reseal 重算摘要，避免摘要错误掩盖真正要测的问题。"""
    data = copy.deepcopy(records)
    for step in case["change"]:
        *head, last = step["path"].strip("/").split("/")
        node = data
        for p in head:
            node = node[int(p)] if isinstance(node, list) else node[p]
        if step["op"] == "remove":
            del node[int(last) if isinstance(node, list) else last]
        elif isinstance(node, list):
            node.append(step["value"]) if last == "-" else node.__setitem__(int(last), step["value"])
        else:
            node[last] = step["value"]
    for r in data if case.get("reseal", True) else []:
        if r.get("contract") == "run":
            r["request_sha256"] = digest(r["request"])
        if r.get("contract") == "variant":
            r["parameters_sha256"] = digest(r["parameters"])
        if r.get("contract") == "change_set":
            for p in data:
                if p["contract"] == "plan" and p["version"] == r["base_version"]:
                    r["base_sha256"] = digest(p)
    runs = {r["run_id"]: r["request_sha256"] for r in data if r.get("contract") == "run"}
    for r in data if case.get("reseal", True) else []:
        if r.get("contract") == "experiment_attempt":
            r["params_ref"] = runs.get(r["run_id"], r["params_ref"])
    return data


def main():
    failed = 0
    for s in SCHEMAS.values():
        Draft202012Validator.check_schema(s)
    example = json.loads((HERE / "examples/valid.json").read_text("utf8"))
    good, as_of = example["records"], example["as_of"]
    errors = validate(good, as_of)
    print(f"正例：{len(good)} 条记录，{len(errors)} 个错误")
    for e in errors:
        print("  ", *e)
    failed += len(errors)
    kept = json.loads((HERE / "examples/accept.json").read_text("utf8"))["cases"]
    for c in kept:
        got = validate(apply(good, c), c.get("as_of", as_of))
        if got:
            failed += 1
            print(f"  误拒 {c['id']} {c['title']}：{got}")
    print(f"应放行的变化：{len(kept)} 个")
    cases = json.loads((HERE / "examples/invalid.json").read_text("utf8"))["cases"]
    for c in cases:
        got = validate(apply(good, c), c.get("as_of", as_of))
        # 第一层是结构，第二层是规则。两层都要求命中指定错误码和位置
        if (c["expect"]["code"], c["expect"]["path"]) not in got:
            failed += 1
            print(f"  未拦截 {c['id']} {c['title']}：期望 {c['expect']}，得到 {got}")
    print(f"反例：{len(cases)} 个")
    used = {c["expect"]["code"] for c in cases}
    print("反例覆盖的错误码：", ", ".join(sorted(used)))
    m = HERE / "manifest.json"
    man = json.loads(m.read_text("utf8"))
    now = {p.relative_to(HERE).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for d in ("schemas", "examples") for p in sorted((HERE / d).glob("*.json"))}
    if "--lock" in sys.argv and not failed:
        man["sha256"] = now
        m.write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", "utf8")
    elif man["sha256"] != now:
        failed += 1
        print("清单摘要与文件不一致")
    print("通过" if not failed else f"失败 {failed} 项")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
