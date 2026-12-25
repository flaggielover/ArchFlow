"""失败类别、只追加的事件日志，以及 IF 1.0.1 任务请求和台账事件的生成。只用标准库。"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from packages.B.EXP.config import ARMS, canonical, digest, need

# 类别与判据取自 PX 第五节，另加 interrupted 和 storage。值为（IF 错误码，是否停止整个实验）
FAILURES = {
    "cuda_oom": ("OUT_OF_MEMORY", True), "host_oom": ("OUT_OF_MEMORY", True), "suspected_spill": ("OUT_OF_MEMORY", True),
    "numeric": ("NUMERIC_ANOMALY", False), "blank_output": ("ASSET_CORRUPT", False), "hang": ("TIMEOUT", False),
    "crash": ("PROVIDER_REJECTED", False), "weights": ("DIGEST_MISMATCH", True), "environment": ("COMPONENT_MISSING", True),
    "condition": ("CONTROL_MISMATCH", True), "interrupted": ("INTERRUPTED", False), "storage": ("STORAGE_FAILED", True),
}
STAGES = ("validate", "load", "preprocess", "inference", "decode", "store")
CAPABILITY = {"mock": "cap_expmock0001"}
FIELD_TYPES = {"seed": "integer", "steps": "integer", "strength": "number", "guidance_scale": "number", "width": "integer",
               "height": "integer", "scheduler": "string", "x_dtype": "string", "x_vae_encode": "string", "x_original_size": "string",
               "x_crops_top_left": "string", "x_target_size": "string", "x_memory": "string", "x_vae_tile_px": "integer",
               "x_attention": "string", "x_deterministic": "boolean"}


class Failure(Exception):
    """有明确类别的失败。"""

    def __init__(self, kind, stage, message, repeat=None):
        assert kind in FAILURES and stage in STAGES
        super().__init__(message)
        self.kind, self.stage, self.repeat = kind, stage, repeat


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def redact(message) -> str:
    """错误首行去掉本机路径、网址和疑似口令，截到 300 字。完整内容只留在本机日志。"""
    line = (str(message).strip().splitlines() or ["无说明"])[0]
    line = re.sub(r"\w+://\S+", "<网址>", line)
    line = re.sub(r"(?i)\b(token|key|secret|password|cookie)\b\s*[=:]\s*\S+", r"\1=<略>", line)
    line = re.sub(r"[A-Za-z]:[\\/][^\s'\"]*|(?<![\w.])/(?:[^\s'\"/]+/)+[^\s'\"]*|\\\\[^\s'\"]+", "<路径>", line)
    return line[:300]


# ---- 事件日志 ----

class Journal:
    """每行一个事件，写入即落盘。每行带前一行的摘要，事后删改或漏传中间行都能查出。"""

    def __init__(self, path: Path):
        self.path = path
        self.rows, self.last, damaged = read_journal(path)
        if damaged:
            # 断电只会留下最后半行。截掉它，前面的完整行不动
            with open(path, "r+b") as f:
                f.truncate(sum(len(line) + 1 for line in self._lines()))

    def _lines(self):
        return [canonical(r) for r in self.rows]

    def add(self, kind, **body):
        row = {"seq": len(self.rows) + 1, "at": now(), "previous": self.last, "kind": kind, **body}
        line = canonical(row)
        with open(self.path, "ab") as f:
            f.write(line + b"\n")
            f.flush()
            os.fsync(f.fileno())
        self.rows.append(json.loads(line))
        self.last = sha256(line).hexdigest()
        return self.rows[-1]


def read_journal(path: Path):
    """返回（各行，末行摘要，末行是否残缺）。中间行损坏或次序不对时拒绝。"""
    rows, last = [], None
    if not path.exists():
        return rows, last, False
    *lines, tail = path.read_bytes().split(b"\n")
    for n, line in enumerate(lines, 1):
        try:
            row = json.loads(line)
        except ValueError:
            row = None
        need(isinstance(row, dict) and row.get("seq") == n and row.get("previous") == last and canonical(row) == line,
             f"事件日志第 {n} 行被改动或缺行")
        rows.append(row)
        last = sha256(line).hexdigest()
    return rows, last, bool(tail)


# ---- IF 记录 ----

def size_text(v):
    return f"{v[0]}x{v[1]}"


def settings(plan, seed):
    c = plan.config
    s, z = c["settings"], c["size_conditioning"]
    values = {"seed": seed, **{f: s[f] for f in ("steps", "strength", "guidance_scale", "width", "height", "scheduler")},
              "x_dtype": s["dtype"], "x_vae_encode": s["vae_encode"], "x_original_size": size_text(z["original_size"]),
              "x_crops_top_left": size_text(z["crops_top_left"]), "x_target_size": size_text(z["target_size"]),
              "x_memory": c["memory"]["strategy"], "x_vae_tile_px": c["memory"]["vae_tile_px"] or 0,
              "x_attention": c["determinism"]["attention"], "x_deterministic": c["determinism"]["deterministic_algorithms"]}
    return [{"name": k, "value": v, "source": "explicit"} for k, v in values.items()]


def control_weight(plan, arm):
    repo = next(r for r in plan.weights["repos"] if r["arms"] == [arm])
    f = next(f for f in repo["files"] if f["path"].endswith(".safetensors"))
    return {"model_id": repo["model_id"], "revision": repo["revision"], "file": f["path"], "sha256": f["sha256"]}


def request(plan, block, token_checks):
    """IF 的 run.request。同一对里三组只有 task 和 controls 不同。"""
    c, meta = plan.config, plan.samples[block.sample_id].meta
    controls = [] if block.arm == "none" else [{"control_id": meta["controls"][block.arm], "weight": control_weight(plan, block.arm),
                                                **c["control"]}]
    return {"task": "controlled_image_to_image" if controls else "image_to_image", "capability_id": CAPABILITY[plan.backend],
            "source_view_id": meta["source_view_id"], "input_asset_id": meta["input_asset_id"], "parent_result_id": None,
            "brief": meta["brief_ref"],
            "prompt": {"positive": c["prompt"]["positive"], "negative": c["prompt"]["negative"], "compiler": None,
                       "language": c["prompt"]["language"], "review_text": None, "vocabulary_version": None, "token_checks": token_checks},
            "settings": settings(plan, block.seed), "controls": controls}


def expected_effective(plan, block):
    """后端须回报的实际参数。与此不符即判失败，防止配置写了但没有生效。"""
    c, sample = plan.config, plan.samples[block.sample_id]
    s = c["settings"]
    return {**{x["name"]: x["value"] for x in settings(plan, block.seed)}, "x_steps_run": int(s["steps"] * s["strength"]),
            "positive": c["prompt"]["positive"], "negative": c["prompt"]["negative"],
            "input_sha256": sample.meta["files"]["normalized.png"]["pixels_sha256"],
            "control": None if block.arm == "none" else {
                "kind": block.arm, "pixels_sha256": sample.meta["files"][f"{block.arm}.png"]["pixels_sha256"],
                "weight_sha256": control_weight(plan, block.arm)["sha256"], **c["control"]}}


def attempt_event(plan, block, repeat, state, *, synthetic, env_ref, attempt_id, event_no, retry_of, params_ref, operator, status, **more):
    """一条 IF 1.0.1 experiment_attempt。字段名与 packages/A/LOG/attempts.csv 相同。"""
    meta, repeats = plan.samples[block.sample_id].meta, plan.config["repeats"]
    row = {"contract": "experiment_attempt", "contract_version": "1.0", "attempt_id": attempt_id, "event_no": event_no, "event_at": now(),
           "run_id": plan.run_id(block, repeat), "retry_of": retry_of, "batch_id": plan.batch_id(block.pair),
           "mode": "simulation" if synthetic else plan.config["mode"], "arm": block.arm, "env_ref": env_ref,
           "run_phase": "cold" if repeat == 0 else "warm", "output_valid": None, "validity_reason": None,
           "model_ref": CAPABILITY[plan.backend], "control_ref": None if block.arm == "none" else meta["controls"][block.arm],
           "params_ref": params_ref, "seed": block.seed, "status": status, "failure_stage": None, "reason": None, "missing_reason": None,
           "elapsed_ms": None, "free_mib": None, "peak_allocated_mib": None, "peak_reserved_mib": None, "peak_device_mib": None,
           "currency": None, "reserved_cost": None, "actual_cost": None, "output_sha256": None, "evidence_ref": None,
           "operator": operator, "reviewer": None}
    need(more.keys() <= row.keys() and 0 <= repeat < repeats, "台账字段不符")
    row.update(more)
    if status == "succeeded" and row["peak_allocated_mib"] is None:
        row["missing_reason"] = "模拟运行，未测资源" if synthetic else "后端没有回报显存"
    return row


# ---- 判据 ----

def spilled(step_ms, device_peak, device_total):
    """PX 的“疑似溢出”：后续步中位数超过第 2 步 3 倍，或设备占用持续高于总量 98%。阈值为初始设定。"""
    later = sorted(step_ms[2:])
    slow = len(later) >= 3 and step_ms[1] > 0 and later[len(later) // 2] > 3 * step_ms[1]
    return slow or bool(device_peak and device_total and device_peak > 0.98 * device_total)


def environment_problems(config, env):
    """把实测环境与配置比较，返回不符项。模拟后端不核对。"""
    want, got, out = config["environment"], env["stable"], []
    if not str(got.get("python", "")).startswith(want["python"] + ".") and got.get("python") != want["python"]:
        out.append(f"Python 为 {got.get('python')}，应为 {want['python']}")
    for f in ("torch", "cuda"):
        if got.get(f) != want[f]:
            out.append(f"{f} 为 {got.get(f)}，应为 {want[f]}")
    for name, version in want["packages"].items():
        if got.get("packages", {}).get(name) != version:
            out.append(f"{name} 为 {got.get('packages', {}).get(name)}，应为 {version}")
    total = got.get("gpu_total_mib") or 0
    if total < config["memory"]["min_total_mib"]:
        out.append(f"显存 {total} MiB，少于配置要求的 {config['memory']['min_total_mib']} MiB")
    idle = env["observed"].get("idle_util_percent") or []
    if len(idle) < 5 or any(type(x) is not int or x > config["limits"]["idle_max_util_percent"] for x in idle):
        out.append(f"运行前 GPU 占用采样为 {idle}，须有 5 次且都不高于 {config['limits']['idle_max_util_percent']}%")
    return out


assert set(ARMS) == {"none", "canny", "depth"}
