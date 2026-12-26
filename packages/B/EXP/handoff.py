"""与 packages/A/GPU（PR #54）的对接：生成它要的输入包，把它的输出目录转成 IF 记录和几何边指标。

只读写文件，不调用 run.py，不连接任何服务器。两个命令都在 CPU 上运行。
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import re
import sys
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from packages.B.EXP import records, report
from packages.B.EXP.config import ConfigError, HERE, digest, load_json, load_sample, make_plan, need, png_array
from packages.B.EXP.runner import State, write_new

ENTRY = "4f34abd82b3c2970e59f7e9e3a786fd55d0245d3"  # 对接时核对过的 PR #54 提交
CONFIG = HERE / "configs" / "abc-512-smoke.json"
USE_UNTIL = "2027-01-31T00:00:00+00:00"
ARMS = {"N": "none", "C": "canny", "D": "depth"}
RUNS = ("cold", "warm")
STAGES = {"preprocess": "preprocess", "components": "load", "denoise_decode": "inference", "save": "store"}
KINDS = {"budget": "interrupted", "numeric": "numeric", "blank_output": "blank_output",
         "cuda_oom": "cuda_oom", "MemoryError": "host_oom", "worker_exit": "crash"}
FIXED = ("environment", "config", "inputs", "phase", "script", "fraction", "weights")
# 提示原文摘要 -> 两个分词器的计数，含首尾符号。词表的 git 摘要与固定修订一致，两个分词器共用同一词表。
# run.py 会截断超长提示但不记录计数，所以在这里补。换提示须重新计数
TOKENS = {"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855": 2,
          "fce50b0decfb07f5258e207284a66245ef74163de838e79e3feb75aa2aef6f48": 40}


# ---- 交给 run.py 的输入包 ----

def package(sample) -> dict:
    """返回 {文件名: 字节}。sample 写真实编号，不借用别的样本名。"""
    images = {"input.png": sample.files["normalized.png"], **{f"{k}.png": sample.files[f"{k}.png"] for k in ("canny", "depth", "mask")}}
    canny, depth = (sample.meta["control_params"][k][k] for k in ("canny", "depth"))
    need(depth["unit"] == "mm" and depth["scale"] == "metric", "深度须以毫米计")
    meta = {"sample": sample.sample_id, "scope": "technical-only", "resolution": sample.meta["size"][0], "use_until": USE_UNTIL,
            "depth_source": "same-camera CPU projection, axial mm", "near": depth["near"], "far": depth["far"],
            "canny": [canny["low_threshold"], canny["high_threshold"]], "valid_pixels": int((png_array(images["mask.png"]) > 0).sum()),
            "files": {name[:-4]: sha256(raw).hexdigest() for name, raw in images.items()}, "rights_ref": sample.meta["rights_ref"]}
    return {"input.json": (json.dumps(meta, indent=1, sort_keys=True) + "\n").encode(), **images}


def write_package(sample, target: Path) -> str:
    """写入新目录，返回 run.py 的 --digest。"""
    need(not target.exists() and target.parent.is_dir(), "输入包须写入尚不存在的新目录")
    files = package(sample)
    target.mkdir()
    for name, raw in files.items():
        write_new(target / name, raw)
    return sha256(files["input.json"]).hexdigest()


# ---- 导入 run.py 的输出 ----

def technical(plan) -> dict:
    """把本包配置写成 technical.json 的字段，用来核对两边是同一份实验。"""
    c = plan.config
    s, m, canny = c["settings"], c["memory"], c["metrics"]["canny"]
    return {"profile": "technical-only", "size": s["width"], "seed": c["seeds"][0], "steps": s["steps"], "guidance": s["guidance_scale"],
            "strength": s["strength"], "scheduler": s["scheduler"], "dtype": {"fp16": "float16"}[s["dtype"]], "batch": 1,
            "order": [next(k for k, v in ARMS.items() if v == a) for a in c["arms"]], "passes": list(RUNS[:c["repeats"]]),
            "control": c["control"], "canny": [canny["low_threshold"], canny["high_threshold"]], "prompt": c["prompt"]["positive"],
            "negative": c["prompt"]["negative"], "offload": {"group_block": "S0"}.get(m["strategy"], m["strategy"]),
            "tiles": [m["vae_tile_px"], (m["vae_tile_px"] or 0) // 8]}


def stamp(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def token_checks(plan):
    base = next(r for r in plan.weights["repos"] if len(r["arms"]) == 3)
    counts = [TOKENS.get(sha256((plan.config["prompt"][k] or "").encode()).hexdigest()) for k in ("positive", "negative")]
    need(None not in counts, "提示已更换，须重新用两个分词器计数")
    return [{"tokenizer": f"{base['model_id']}/{name}", "revision": base["revision"], "positive": counts[0], "negative": counts[1], "limit": 77}
            for name in ("tokenizer", "tokenizer_2")]


def read_rows(folder):
    path = folder / "attempts.jsonl"
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()] if path.is_file() else []


def check_run(plan, folder, rows):
    """输出目录须与本包配置、样本、权重是同一份实验，否则拒绝导入。"""
    run, ours = check_rows(plan, folder, rows), package(next(iter(plan.samples.values())))["input.json"]
    # 整份清单比对，不只比图。改了样本名或授权引用的目录不能当成本包样本导入
    need(load_json(folder / "input.json") == json.loads(ours) and run["inputs"] == sha256(ours).hexdigest(), "输入清单与本包样本不同")
    return run


def check_rows(plan, folder, rows):
    """核对配置、权重和逐次记录，不涉及样本身份。样本由调用方另行核对。"""
    run = load_json(folder / "run.json")
    ours, theirs = technical(plan), load_json(folder / "settings.json")
    wrong = sorted(k for k in ours.keys() | theirs.keys() if ours.get(k) != theirs.get(k))
    need(not wrong, f"settings.json 与本包配置不符：{'、'.join(wrong)}")
    listed = {(m["repo"], m["revision"], m["path"]): m["sha256"] for m in load_json(folder / "models.json")}
    for repo in plan.weights["repos"]:
        for f in repo["files"]:
            need(listed.get((repo["model_id"], repo["revision"], f["path"])) == f["sha256"], f"权重 {f['path']} 与清单不符")
    need(run["phase"] in ("smoke", "paired"), "未知运行阶段")
    for k in ("script", "environment"):
        need(isinstance(run[k], str) and re.fullmatch(r"[a-f0-9]{64}", run[k]), "运行摘要格式不符")
    schedule = [(a, repeat) for a in ARMS for repeat in RUNS]
    need(0 < len(rows) <= len(schedule), "尝试记录缺失或多余")
    last = 0
    for i, row in enumerate(rows):
        need(isinstance(row, dict) and row.get("status") in ("ok", "failed"), "无效尝试记录")
        need(all(row.get(k) == run[k] for k in FIXED), "同一目录内的记录不属于同一次运行")
        need((row.get("arm"), row.get("run")) == schedule[i], "执行顺序或分组不一致")
        if row["status"] == "ok":
            need("failure" not in row and "stop_reason" not in row, "成功记录含失败字段")
        else:
            need(i == len(rows)-1 and isinstance(row.get("failure"), str) and row["failure"], "失败须为最后一条记录")
        start, end = row.get("start"), row.get("end")
        need(all(type(t) in (int, float) and 0 < t < 4102444800 for t in (start, end))
             and last <= start <= end, "尝试时间缺失、倒序或越界")
        last = end
        total = row.get("total_s")
        need(type(total) in (int, float) and 0 <= total <= 10800, "尝试耗时不符")
        # Wall clock and monotonic readings are sampled separately.
        need(abs(total - (end - start)) <= 0.05, "起止时间与总耗时不符")
        if row["status"] == "ok":
            need(row.get("stage") == "save", "成功记录未到保存阶段")
            samples = row.get("telemetry")
            need(isinstance(samples, list) and all(
                isinstance(t, dict) and type(t.get("device_used_mib")) is int
                and 0 <= t["device_used_mib"] <= 24576 for t in samples), "设备显存采样不符")
            times = [row[k] for k in ("load_s", "preprocess_s", "denoise_s", "decode_s", "save_s")]
            need(isinstance(row["step_s"], list) and len(row["step_s"]) == row["steps"]
                 and all(type(t) in (float, int) and 0 <= t <= total for t in times + row["step_s"]), "阶段耗时不符")
            need(sum(times) <= total + 0.001, "阶段耗时超过总耗时")
    return run


def failure(row):
    """失败行换成（受控类别，阶段）。未知原因一律记为 crash，不转述原文。"""
    if (row["failure"], row.get("stage")) == ("preflight_expired", "preflight"):
        return "interrupted", "validate"  # 预检回执过期，推理没有开始，不是条件图或进程出错
    kind = KINDS.get(row["failure"], "crash")
    if row["failure"] == "worker_exit" and row.get("stop_reason") == "timeout":
        kind = "hang"
    if kind == "crash" and row.get("stage") == "preprocess":
        kind = "condition"
    return kind, STAGES.get(row.get("stage"), "inference")


def blank(raw):
    return png_array(raw).reshape(-1, 3).std(axis=0).max() < 2


def source(rows):
    """返回是否模拟。来源标记须齐全、同为布尔值且一致。"""
    flags = [r.get("synthetic") for r in rows]
    need(all(type(flag) is bool for flag in flags) and len(set(flags)) == 1, "执行来源缺失或混合")
    return flags[0]


def detail(plan, block, row, raw):
    """换成本包的测量格式。实际参数只取 run.py 回报过的，其余由 settings.json 保证。"""
    effective, sample = records.expected_effective(plan, block), plan.samples[block.sample_id]
    effective["x_steps_run"], kind = row["steps"], row["condition"]
    effective["control"] = None if kind is None else {"kind": kind, "pixels_sha256": sample.meta["files"][f"{kind}.png"]["pixels_sha256"],
                                                      "weight_sha256": records.control_weight(plan, kind)["sha256"], **row["control"]}
    timing = {k: round(row[f] * 1000) for k, f in (("load", "load_s"), ("preprocess", "preprocess_s"), ("inference", "denoise_s"),
                                                   ("decode", "decode_s"), ("store", "save_s"))}
    return {"effective": effective, "noise_sha256": row["noise"], "scheduler_sha256": row["scheduler"], "prompt_embeds_sha256": row["embedding"],
            "initial_latents_sha256": digest([row["latent"], row["initial"]]), "vram_cap_fraction": row["fraction"], "timing_ms": timing,
            "step_ms": [round(x * 1000) for x in row["step_s"]], "bytes": len(raw)}


class Imported:
    def __init__(self):
        self.rows = []

    def add(self, kind, **body):
        self.rows.append({"kind": kind, **body})


def load_run(folder: Path, operator: str, budget=None, config: Path = CONFIG):
    """返回（计划，状态），之后与本包自己的实验走同一套汇总和导出。

    run.py 不写“计划”事件，这里按配置补齐，时间取首次尝试的开始时刻。没跑到的任务因此仍留在分母里。
    """
    folder = folder.resolve()
    report.check_operator(operator)
    report.check_budget(budget)
    need(not (folder / "failure.json").exists(), "父进程记录了不完整或异常退出，须人工核对")
    plan, rows = make_plan(config, "a-gpu"), read_rows(folder)
    run = check_run(plan, folder, rows)
    synthetic = source(rows)
    report.check_budget(budget, real=not synthetic)
    began = rows[0]["start"]
    plan = dataclasses.replace(plan, experiment_id=f"exp-{plan.config['name']}-{run['phase']}-{digest([run, stamp(began)])[:12]}")
    log = Imported()
    state = State(plan, log)
    state.parent_window = any(r.get("failure") == "worker_exit" for r in rows)
    state.synthetic, state.budget, state.entry = synthetic, budget, run["script"][:12]
    env_ref, block = "env:" + run["environment"], plan.blocks[0]
    meta, tokens = plan.samples[block.sample_id].meta, token_checks(plan)
    log.add("environment", env_ref=env_ref)
    log.add("batch", batch={
        "contract": "experiment_batch", "contract_version": "1.0", "batch_id": plan.batch_id(block.pair), "batch_kind": "controlled", "repeat_of": None,
        "protocol_ref": plan.config["protocol_ref"], "sample_id": meta["sample_id"], "brief_ref": meta["brief_ref"], "env_ref": env_ref,
        "config_ref": plan.identity["config_sha256"], "planned_tasks": len(plan.blocks) * len(RUNS), "frozen_at": stamp(began)})
    refs = {}

    def event(b, n, at, status, attempt=None, number=1, measured=None, **more):
        body = records.attempt_event(plan, b, n, synthetic=synthetic, env_ref=env_ref, attempt_id=attempt, event_no=number, retry_of=None,
                                     params_ref=refs[b.arm], operator=operator, status=status, **more)
        log.add("attempt", event={**body, "event_at": stamp(at)}, detail=measured)
    for b in plan.blocks:
        body = records.request(plan, b, tokens)
        refs[b.arm] = digest(body)
        for n in range(len(RUNS)):
            log.add("request", run_id=plan.run_id(b, n), request=body, request_sha256=refs[b.arm], at=stamp(began))
            event(b, n, began, "planned")
    for row in rows:
        b, n = next(b for b in plan.blocks if b.arm == ARMS[row["arm"]]), RUNS.index(row["run"])
        attempt = "att_" + digest([plan.run_id(b, n), 1])[:24]
        start, end = row["start"], row["end"]
        event(b, n, start, "running", attempt)
        elapsed = round(row["total_s"] * 1000) if "total_s" in row else None
        problem = None
        if row["status"] == "ok":
            name = f"{row['arm']}-{row['run']}.png"
            raw = report.output(folder, {"evidence_ref": name, "output_sha256": row["output"]})
            if blank(raw):
                problem = ("blank_output", "decode")
        else:
            problem = failure(row)
        if problem:
            kind, stage = problem
            event(b, n, end, "failed", attempt, 2, elapsed_ms=elapsed, failure_stage=stage, reason=records.reason(kind))
            log.add("block_end", block=b.key, attempt_no=1, outcome="failed", failure=kind)
            continue
        used = [t["device_used_mib"] for t in row["telemetry"]]
        event(b, n, end, "succeeded", attempt, 2, detail(plan, b, row, raw), elapsed_ms=elapsed, output_valid=True,
              validity_reason="可解码，尺寸相符，不是近似纯色，配置与申请一致。未评价画质", output_sha256=row["output"], evidence_ref=name,
              peak_allocated_mib=-(-row["peak_allocated"] >> 20), peak_reserved_mib=-(-row["peak_reserved"] >> 20),
              peak_device_mib=max(used, default=None))
    return plan, state


def budget_from(values):
    """命令行的四个预算参数换成 IF 预算。没给就是 None。"""
    if not values:
        return None
    currency, each, total, ref = values
    return {"per_attempt": {"currency": currency, "amount": each}, "total": {"currency": currency, "amount": total}, "approval_ref": ref}


def main(argv=None):
    p = argparse.ArgumentParser(description="与 packages/A/GPU 的对接，只在 CPU 上读写文件")
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("package", help="生成 run.py 的输入包，并给出 --digest")
    a.add_argument("--to", type=Path, required=True, help="新目录")
    b = sub.add_parser("import", help="把 run.py 的输出目录转成 IF 记录、汇总和几何边指标")
    b.add_argument("--run", type=Path, required=True, help="run.py 的输出目录，只读")
    b.add_argument("--to", type=Path, required=True, help="新目录")
    b.add_argument("--operator", required=True, help="匿名代号，例如 OP-001")
    b.add_argument("--budget", nargs=4, metavar=("币种", "单次上限", "总上限", "批准编号"), help="真实运行必填，取自负责人的批准")
    a = p.parse_args(argv)
    try:
        if a.command == "package":
            print(json.dumps({"digest": write_package(load_sample(load_json(CONFIG)["samples"][0]), a.to)}))
            return 0
        plan, state = load_run(a.run, a.operator, budget_from(a.budget))
        report.save(a.to, report.pack(plan, a.run.resolve(), state), {"experiment_id": plan.experiment_id, "entry": state.entry})
    except (ConfigError, OSError, KeyError, ValueError, TypeError, OverflowError, IndexError, AttributeError) as exc:
        print("拒绝", "EXP_FILE" if isinstance(exc, OSError) else "EXP_IMPORT_INVALID", file=sys.stderr)
        return 2
    print(json.dumps({"experiment_id": plan.experiment_id, "synthetic": state.synthetic}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
