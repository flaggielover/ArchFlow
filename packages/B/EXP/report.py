"""核对一次实验能否比较，汇总结果，导出 IF 1.0.1 记录和可交回的证据包。只读实验目录，另写新目录。"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image

from packages.B.EXP import records
from packages.B.EXP.config import HERE, ConfigError, digest, load_json, make_plan, need, png_array
from packages.B.EXP.runner import State, write_new

SHARED = ("noise_sha256", "scheduler_sha256", "initial_latents_sha256", "prompt_embeds_sha256", "vram_cap_fraction")
FINAL = ("succeeded", "failed", "cancelled")
COLUMNS = ("batch_id", "run_id", "attempt_id", "arm", "run_phase", "seed", "mode", "status", "output_valid", "failure_stage", "reason",
           "elapsed_ms", "free_mib", "peak_allocated_mib", "peak_reserved_mib", "peak_device_mib", "output_sha256", "evidence_ref")


class Frozen:
    """只读日志，供 State 使用。"""

    def __init__(self, path):
        self.rows, _, self.damaged = records.read_journal(path)


def load(folder: Path):
    """返回（计划，状态）。记录由当时的代码产生，代码或配置不同就拒绝，不用新代码解释旧记录。"""
    identity = json.loads((folder / "identity.json").read_bytes())
    plan = make_plan(folder / "config.json", identity["backend"])
    need(plan.experiment_id == identity["experiment_id"], "实验目录与当前代码、样本或配置不是同一版本，请检出当时的提交")
    return plan, State(plan, Frozen(folder / "journal.jsonl"))


def finals(state):
    """每次尝试的终态行。"""
    return [r for r in state.rows("attempt") if r["event"]["status"] in FINAL]


def output(folder, event):
    """读输出并核对摘要。路径由日志给出，仍限制在实验目录内。"""
    path = (folder / event["evidence_ref"]).resolve()
    need(path.is_relative_to(folder.resolve()) and path.is_file(), "输出文件缺失")
    raw = path.read_bytes()
    need(sha256(raw).hexdigest() == event["output_sha256"], f"{event['evidence_ref']} 与记录摘要不符")
    # 仅接受能逐字节复现的像素编码，附加文本块、尾部字节等不能随图导出。
    clean = Image.fromarray(png_array(raw))
    buf = io.BytesIO()
    clean.save(buf, format="PNG")
    need(buf.getvalue() == raw, "输出 PNG 含附加数据或编码版本不同，须在原环境复核")
    return buf.getvalue()


def refusals(plan, state):
    """不能比较的理由。空列表才允许给出组间差异。"""
    out, rows = [], [r for r in finals(state) if r["event"]["status"] == "succeeded"]
    if any(r["event"]["mode"] != "real" for r in rows) or state.synthetic:
        out.append("含模拟或诊断记录，不能作为对照结果")
    if len({r["env_ref"] for r in state.rows("environment")}) != 1:
        out.append("环境不一致")
    want = {(b, n) for b in plan.blocks for n in range(plan.config["repeats"])}
    by_run = {r["event"]["run_id"]: r for r in rows}
    missing = sorted(f"{b.key} 第 {n + 1} 次" for b, n in want if plan.run_id(b, n) not in by_run)
    if missing:
        out.append("缺少成功结果：" + "、".join(missing))
    for pair in dict.fromkeys(b.pair for b in plan.blocks):
        found = [(b, by_run[plan.run_id(b, n)]["detail"]) for b, n in want if b.pair == pair and plan.run_id(b, n) in by_run]
        for f in SHARED:
            if len({json.dumps(d[f]) for _, d in found}) > 1:
                out.append(f"{pair} 的 {f} 在组间不同")
        if any(d["effective"] != records.expected_effective(plan, b) for b, d in found):
            out.append(f"{pair} 的实际参数与配置不符")
        for n in range(plan.config["repeats"]):
            made = [by_run[i]["event"]["output_sha256"] for i in (plan.run_id(b, n) for b in plan.blocks if b.pair == pair) if i in by_run]
            if len(set(made)) < len(made):
                out.append(f"{pair} 第 {n + 1} 次有两组输出完全相同，控制可能没有生效")
    return out


def difference(a, b):
    d = np.abs(png_array(a).astype(np.int16) - png_array(b).astype(np.int16))
    return {"mean": round(float(d.mean()), 4), "max": int(d.max()), "identical": not d.any()}


def compare(plan, folder, state):
    """先列同配置重复差异，再列组间差异。单位为 0 到 255 的像素值。"""
    images = {r["event"]["run_id"]: output(folder, r["event"]) for r in finals(state) if r["event"]["status"] == "succeeded"}
    repeat, between = [], []
    for b in plan.blocks:
        first = images.get(plan.run_id(b, 0))
        for n in range(1, plan.config["repeats"]):
            other = images.get(plan.run_id(b, n))
            if first and other:
                repeat.append({"pair": b.pair, "arm": b.arm, "repeat": n + 1, **difference(first, other)})
    for pair in dict.fromkeys(b.pair for b in plan.blocks):
        arms = {b.arm: images.get(plan.run_id(b, 0)) for b in plan.blocks if b.pair == pair}
        for x, y in (("canny", "none"), ("depth", "none"), ("canny", "depth")):
            if arms.get(x) and arms.get(y):
                between.append({"pair": pair, "arms": [x, y], **difference(arms[x], arms[y])})
    return repeat, between


def metrics(plan, folder, state):
    """调用 R12b 的结构指标，参照为模型几何边。R12b 未安装时如实写未运行。

    source_score 是原图自己的得分。原图边缘含阴影，达不到满分，读输出的得分时须与它并列。
    """
    try:
        from packages.B.R12b.image import compare_images
    except ImportError as exc:
        return {"status": "not_run", "reason": f"R12b 不可用：{records.redact(exc)}", "source_score": {}, "rows": []}
    rows, source = [], {}
    for b in plan.blocks:
        files = plan.samples[b.sample_id].files
        if b.sample_id not in source:
            source[b.sample_id] = compare_images(files["structure.png"], files["normalized.png"], files["mask.png"], plan.config["metrics"])
        for n in range(plan.config["repeats"]):
            event = state.last_event(plan.run_id(b, n))
            if event and event["status"] == "succeeded":
                value = compare_images(files["structure.png"], output(folder, event), files["mask.png"], plan.config["metrics"])
                rows.append({"pair": b.pair, "arm": b.arm, "repeat": n + 1, "value": value})
    return {"status": "done", "reason": None, "source_score": source, "rows": rows}


def summary(plan, folder, state):
    ends = finals(state)
    count = lambda s: sum(r["event"]["status"] == s for r in ends)
    synthetic, made_up = state.synthetic, sorted(s.sample_id for s in plan.samples.values() if s.meta["synthetic_geometry"])
    notice = "模拟结果，只证明调度与记录可用，不是实验证据" if synthetic else "单场景、少量种子，只说明流程能否跑通，不说明哪组更好"
    if made_up:
        notice += "。输入是自制合成场景，不代表真实项目"
    if getattr(state, "parent_window", False):
        notice += "。子进程异常退出的耗时是父进程观测区间，并非推理耗时"
    why = refusals(plan, state)
    repeat, between = compare(plan, folder, state)
    started = {r["event"]["run_id"] for r in state.rows("attempt") if r["event"]["status"] == "running"}
    good = {r["event"]["run_id"] for r in ends if r["event"]["status"] == "succeeded"}
    planned = len(plan.blocks) * plan.config["repeats"]
    failures = {}
    for r in state.rows("block_end"):
        if r["failure"]:
            failures[r["failure"]] = failures.get(r["failure"], 0) + 1
    for r in state.rows("setup_failure"):
        failures[r["failure"]] = failures.get(r["failure"], 0) + 1
    return {"experiment_id": plan.experiment_id, "synthetic": synthetic,
            "synthetic_geometry": made_up, "notice": notice,
            "counts": {"planned_tasks": planned, "started_tasks": len(started), "succeeded_tasks": len(good), "attempts": len(ends),
                       "failed_attempts": count("failed")},
            "failures_by_block": failures, "comparable": not why, "refusals": why,
            "repeat_difference": repeat, "arm_difference": None if why else between}


def contact_sheet(plan, folder, state):
    """每行一对，依次为原图和三组首次输出。缺失处为中灰。"""
    pairs = list(dict.fromkeys(b.pair for b in plan.blocks))
    w, h, gap = plan.config["settings"]["width"], plan.config["settings"]["height"], 8
    sheet = Image.new("RGB", (4 * w + 3 * gap, len(pairs) * (h + gap) - gap), "white")
    for row, pair in enumerate(pairs):
        arms = {b.arm: b for b in plan.blocks if b.pair == pair}
        first = plan.samples[next(iter(arms.values())).sample_id].files["normalized.png"]
        for col, arm in enumerate(("input", "none", "canny", "depth")):
            event = state.last_event(plan.run_id(arms[arm], 0)) if arm in arms else None
            raw = first if arm == "input" else output(folder, event) if event and event["status"] == "succeeded" else None
            part = Image.fromarray(png_array(raw)) if raw else Image.new("RGB", (w, h), (128, 128, 128))
            sheet.paste(part, (col * (w + gap), row * (h + gap)))
    data = io.BytesIO()
    sheet.save(data, "PNG")
    return data.getvalue()


# ---- IF 1.0.1 ----

def capability(plan, state, at):
    fields = [{"name": n, "support": "supported", "type": t, "minimum": None, "maximum": None, "allowed": None, "default": None}
              for n, t in {**records.FIELD_TYPES, "negative_prompt": "string"}.items()]
    common = {"contract": "capability", "contract_version": "1.0", "capability_id": records.CAPABILITY[plan.backend], "provider": "local",
              "mode": "simulated" if state.synthetic else "live", "tasks": ["image_to_image", "controlled_image_to_image"],
              "prompt_style": "description", "control_kinds": ["canny", "depth"], "fields": fields, "data_egress": "none"}
    if plan.backend == "mock":
        return {**common, "adapter": {"name": "archflow-exp-mock", "version": "0.2"}, "model": {"model_id": "archflow-exp-mock", "revision": None},
                "base_weights": [], "tokenizers": [], "billing": "free",
                "evidence": {"level": "documented", "ref": "packages/B/EXP", "checked_at": at}}
    base = next(r for r in plan.weights["repos"] if len(r["arms"]) == 3)
    tokenizers = [{k: c[k] for k in ("tokenizer", "revision", "limit")} for c in state.rows("request")[0]["request"]["prompt"]["token_checks"]]
    return {**common, "adapter": {"name": "archflow-a-gpu", "version": state.entry}, "model": {k: base[k] for k in ("model_id", "revision")},
            "base_weights": [{"model_id": base["model_id"], "revision": base["revision"], "file": f["path"], "sha256": f["sha256"]} for f in base["files"]],
            "tokenizers": tokenizers, "billing": "free" if state.synthetic else "metered",
            "evidence": {"level": "documented" if state.synthetic else "measured", "ref": "packages/A/GPU", "checked_at": at}}


def contract_records(plan, folder, state):
    """把实验目录转成 IF 记录，可直接交给 contracts/v1/check.py。"""
    batches = {r["batch"]["batch_id"]: r["batch"] for r in state.rows("batch")}
    need(batches, "还没有冻结批次，无记录可导出")
    events = [r["event"] for r in state.rows("attempt")]
    synthetic, out = state.synthetic, [capability(plan, state, min(b["frozen_at"] for b in batches.values()))]
    for s in plan.samples.values():
        out += [r for r in s.meta["records"] if r not in out]
    out += batches.values()
    details = {r["event"]["attempt_id"]: r["detail"] for r in finals(state)}
    for q in state.rows("request"):
        mine = [e for e in events if e["run_id"] == q["run_id"]]
        ids = list(dict.fromkeys(e["attempt_id"] for e in mine if e["attempt_id"]))
        project = plan.samples[next(b["sample_id"] for b in batches.values() if b["batch_id"] == mine[0]["batch_id"])].meta["project_id"]
        attempts, winner = [], None
        for n, attempt_id in enumerate(ids, 1):
            first, last = [e for e in mine if e["attempt_id"] == attempt_id][0], [e for e in mine if e["attempt_id"] == attempt_id][-1]
            detail, error = details.get(attempt_id), None
            if last["status"] == "failed":
                error = {"code": records.FAILURES[last["reason"].split(":")[0]][0], "field": None, "message": last["reason"],
                         "stage": last["failure_stage"], "retryable": False}
            timing = dict.fromkeys(("queue", "load", "preprocess", "inference", "decode", "store"))
            timing.update({k: v for k, v in (detail or {}).get("timing_ms", {}).items() if k in timing})
            effective = [{"name": k, "value": v, "known": True} for k, v in (detail or {}).get("effective", {}).items() if k in records.FIELD_TYPES]
            attempts.append({"attempt_id": attempt_id, "attempt_no": n, "status": last["status"], "started_at": first["event_at"],
                             "ended_at": last["event_at"] if last["status"] in FINAL else None, "receipt_id": attempt_id, "late_receipt_ids": [],
                             "environment_ref": last["env_ref"], "effective_settings": effective, "timing_ms": timing,
                             "peak_vram_mib": last["peak_allocated_mib"], "cost": {"currency": "USD", "amount": "0"} if synthetic else None,
                             "error": error})
            if last["status"] == "succeeded":
                winner = n
                size, rights = plan.config["settings"], next(r for r in out if r["contract"] == "asset" and r["asset_id"] == q["request"]["input_asset_id"])["rights"]
                asset_id = "ast_" + digest([attempt_id, "output"])[:24]
                out.append({"contract": "asset", "contract_version": "1.0", "asset_id": asset_id, "project_id": project, "role": "output",
                            "filename": f"{last['arm']}.png", "media_type": "image/png", "sha256": last["output_sha256"],
                            "byte_length": detail["bytes"], "pixel_size": {"width": size["width"], "height": size["height"]}, "exif_orientation": None,
                            "origin": {"type": "run_output", "run_id": q["run_id"], "attempt_no": n}, "rights": rights, "created_at": last["event_at"]})
                out.append({"contract": "result", "contract_version": "1.0", "result_id": "res_" + digest([attempt_id, "result"])[:24],
                            "project_id": project, "run_id": q["run_id"], "attempt_no": n, "asset_id": asset_id, "simulated": synthetic,
                            "status": "valid", "quarantine_reason": None, "created_at": last["event_at"]})
        out.append({"contract": "run", "contract_version": "1.0", "run_id": q["run_id"], "project_id": project, "idempotency_key": q["run_id"],
                    "request": q["request"], "request_sha256": q["request_sha256"], "budget": state.budget,
                    "status": attempts[-1]["status"] if attempts else "queued", "attempts": attempts, "effective_attempt_no": winner,
                    "created_at": q["at"]})
    return out + events


# ---- 证据包 ----

def table(state):
    text = io.StringIO()
    writer = csv.DictWriter(text, COLUMNS, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(r["event"] for r in finals(state))
    return text.getvalue().encode()


def pretty(value):
    return (json.dumps(value, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode()


def check_operator(operator):
    need(isinstance(operator, str) and re.fullmatch(r"[A-Z]{1,3}-[0-9]{3,6}", operator),
         "操作员必须使用匿名编号")


TEST_REF = re.compile(r"(?:FIXTURE|TEST|MOCK|FAKE|DEMO|DUMMY|SAMPLE|EXAMPLE)(?:-|$)")


def check_budget(budget, real=False):
    """real 为真时预算必填，且不收测试用的批准编号。格式合格不等于已获批准，仍须人工对照授权原件。"""
    if budget is None:
        need(not real, "真实运行按量计费，须写明获准预算")
        return
    need(isinstance(budget, dict) and set(budget) == {"total", "per_attempt", "approval_ref"}, "预算字段不符")
    ref = budget["approval_ref"]
    need(isinstance(ref, str) and re.fullmatch(r"(?:FIXTURE|[A-Z]{1,8}-[0-9]{3,12})", ref),
         "批准编号只填代号，授权原文单独存档")
    need(not (real and TEST_REF.match(ref)), "真实记录不能使用测试批准编号")
    for key in ("total", "per_attempt"):
        money = budget[key]
        need(isinstance(money, dict) and set(money) == {"amount", "currency"}, "金额字段不符")
        need(isinstance(money["currency"], str) and re.fullmatch(r"[A-Z]{3}", money["currency"]), "币种不符")
        need(isinstance(money["amount"], str) and re.fullmatch(r"[0-9]{1,9}(\.[0-9]{1,6})?", money["amount"]), "金额不符")


def check_batches(plan, state):
    """批次的来源字段须与计划一致。协议引用另须在仓库配置中登记过，因为实验目录里的 config.json 也可能被一并改写。"""
    trusted = {load_json(p)["protocol_ref"] for p in (HERE / "configs").glob("*.json")}
    need(plan.config["protocol_ref"] in trusted, "协议引用未在仓库配置中登记")
    pairs = {plan.batch_id(b.pair): plan.samples[b.sample_id].meta for b in plan.blocks}
    for row in state.rows("batch"):
        batch = row["batch"]
        need(batch["batch_id"] in pairs, "批次不在计划内")
        want = {"protocol_ref": plan.config["protocol_ref"], "config_ref": plan.identity["config_sha256"],
                **{k: pairs[batch["batch_id"]][k] for k in ("sample_id", "brief_ref")}}
        need(all(batch[k] == v for k, v in want.items()), "批次来源与计划不符")


def check_export(plan, state):
    check_budget(state.budget, real=not state.synthetic)
    check_batches(plan, state)
    for row in state.rows("setup_failure") + state.rows("block_end"):
        need(row.get("failure") is None or row["failure"] in records.FAILURES, "未知失败类别")
    for row in state.rows("attempt"):
        event = row["event"]
        need(event["failure_stage"] in (None, *records.STAGES), "失败阶段不符")
        need(event["missing_reason"] in (None, "模拟运行，未测资源", "执行入口没有回报显存"), "缺失说明不符")
        need(event["validity_reason"] in (None, "可解码，尺寸相符，不是近似纯色，配置与申请一致。未评价画质",
             "可解码，尺寸相符，不是近似纯色，实际参数与配置一致。未评价画质"), "有效性说明不符")
        if event["evidence_ref"] is not None:
            need(re.fullmatch(r"(?:attempts/p[0-9]{3}-(?:none|canny|depth)-a[0-9]+/r[0-9]+|[NCD]-(?:cold|warm))\.png",
                              event["evidence_ref"]), "输出引用不符")
        check_operator(event["operator"])
        if event["reviewer"] is not None:
            check_operator(event["reviewer"])
        why = event["reason"]
        if why is not None:
            need(isinstance(why, str), "错误说明类型不符")
            key = why.split(":", 1)[0]
            need(why in (records.reason(key), records.reason(key, related=True)), "旧失败文本不可导出")


def pack(plan, folder, state):
    """两种来源共用的部分：表格、汇总、指标、拼图、IF 记录和输出图。"""
    check_export(plan, state)
    if isinstance(state.journal, Frozen):
        current = Frozen(folder / "journal.jsonl")
        need(not current.damaged and current.rows == state.journal.rows, "模拟记录与原日志不符")
    checked = None
    if state.rows("batch"):
        from contracts.v1 import check
        checked = contract_records(plan, folder, state)
        need(not check.validate(checked), "IF 校验失败，拒绝导出")
    files = {"attempts.csv": table(state), "summary.json": pretty(summary(plan, folder, state)),
             "metrics.json": pretty(metrics(plan, folder, state)), "contact-sheet.png": contact_sheet(plan, folder, state)}
    if checked is not None:
        files["contract-records.json"] = pretty(checked)
    for r in finals(state):
        if r["event"]["status"] == "succeeded":
            files["outputs/" + r["event"]["evidence_ref"].removeprefix("attempts/").replace("/", "-")] = output(folder, r["event"])
    return files


def save(target, files, listing):
    """只写新目录，最后附清单。"""
    need(not target.exists() and target.parent.is_dir(), "证据目录须是尚不存在的新目录")
    listing = {**listing, "files": {k: sha256(v).hexdigest() for k, v in files.items()}}
    (target / "outputs").mkdir(parents=True)
    for name, raw in {**files, "manifest.json": pretty(listing)}.items():
        write_new(target / name, raw)
    return listing


def export(folder: Path, target: Path):
    """生成可交回的证据包。本机日志不进包，只附其摘要，供日后在本机对照。"""
    folder = folder.resolve()
    plan, state = load(folder)
    # 原始日志在本机保留，不重写摘要链。旧消息即便通过链校验也不允许带入导出。
    need(not state.journal.damaged, "原始日志有残行")
    files = {"identity.json": pretty({"experiment_id": plan.experiment_id, **plan.identity}),
             "config.json": pretty(plan.config)}
    # 仅保留本地日志摘要，不导出文件名、目录或原始行。
    log_dir = folder / "logs"
    need(not log_dir.is_symlink(), "日志目录不能为链接")
    logs = {}
    for i, path in enumerate(sorted(log_dir.iterdir())):
        need(not path.is_symlink() and path.is_file(), "无效日志文件")
        raw = path.read_bytes()
        logs[str(i)] = {"bytes": len(raw), "sha256": sha256(raw).hexdigest()}
    logs["journal"] = {"sha256": sha256((folder / "journal.jsonl").read_bytes()).hexdigest()}
    return save(target, {**files, **pack(plan, folder, state)}, {"experiment_id": plan.experiment_id, "local_logs": logs})


def main(argv=None):
    p = argparse.ArgumentParser(description="核对、汇总并导出证据包")
    p.add_argument("--experiment", type=Path, required=True, help="实验目录")
    p.add_argument("--to", type=Path, required=True, help="新建的证据目录")
    a = p.parse_args(argv)
    try:
        listing = export(a.experiment, a.to)
    except (ConfigError, OSError, ValueError, KeyError, TypeError, OverflowError, AttributeError, IndexError) as exc:
        print("拒绝", "EXP_FILE" if isinstance(exc, OSError) else "EXP_REPORT_INVALID", file=sys.stderr)
        return 2
    print(json.dumps({"experiment_id": listing["experiment_id"], "files": len(listing["files"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
