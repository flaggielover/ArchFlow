"""调度：展开配置，逐组启动子进程，记录每次尝试，中断后可续跑。

只启动本包的 worker，参数固定，不接收任何命令。只写输出目录，不覆盖已有文件，不上传，不自动重试失败。
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from hashlib import sha1, sha256
from pathlib import Path

from packages.B.EXP import backends, records
from packages.B.EXP.config import ConfigError, ROOT, Plan, canonical, digest, make_plan, need
from packages.B.EXP.records import FAILURES, Failure, Journal, redact
from packages.B.EXP.worker import MARK

MAX_INTERRUPTIONS = 2  # 每组最多因中断补跑的次数，防止反复崩溃时无限续跑
SECRET = re.compile(r"TOKEN|SECRET|PASSW|CREDENTIAL|COOKIE|API_?KEY|ACCESS_?KEY|PRIVATE", re.I)
MESSAGES = {"beat", "environment", "prepared", "output", "failure", "done"}


# ---- 文件 ----

def write_new(path: Path, data: bytes):
    """只新建，不覆盖。先写临时文件再改名，断电不会留下半个文件。"""
    need(not path.exists(), f"{path.name} 已存在，不覆盖")
    part = path.with_name(path.name + ".part")
    with open(part, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(part, path)


def write_once(path: Path, value):
    """首次写入，续跑时须与原内容一致。"""
    data = canonical(value)
    if path.exists():
        need(path.read_bytes() == data, f"{path.name} 与本次不一致，不能在同一目录续跑")
    else:
        write_new(path, data)


@contextlib.contextmanager
def exclusive(path: Path):
    """同一输出目录只允许一个调度进程。用系统文件锁，进程退出后自动释放。"""
    with open(path, "a+b") as f:
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ConfigError("该输出目录正被另一个进程使用") from exc
        yield


def open_folder(out: Path, plan: Plan, resume: bool) -> Path:
    out = out.resolve()
    need(out.is_dir(), "输出目录不存在，请先建好")
    need(not out.is_relative_to(ROOT), "输出目录须在仓库之外")
    folder = out / plan.experiment_id
    if resume:
        need(folder.is_dir(), "没有可续跑的实验")
    else:
        need(not folder.exists(), "该实验已有输出目录。续跑请加 --resume，不会覆盖旧结果")
        folder.mkdir()
    for name in ("shared", "attempts", "logs"):
        (folder / name).mkdir(exist_ok=True)
    return folder


def file_digests(path: Path):
    """分块读取，返回（字节数，SHA-256，git blob SHA-1）。"""
    size = path.stat().st_size
    a, b = sha256(), sha1(f"blob {size}\0".encode())
    with open(path, "rb") as f:
        while chunk := f.read(8 << 20):
            a.update(chunk)
            b.update(chunk)
    return size, a.hexdigest(), b.hexdigest()


def weight_problems(weights: dict, root: Path) -> list:
    """逐文件核对大小和摘要，并要求目录里没有清单以外的文件。只读，不下载。"""
    out = []
    for repo in weights["repos"]:
        base = root / repo["folder"]
        listed = {f["path"] for f in repo["files"]}
        found = {p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()} if base.is_dir() else set()
        # huggingface_hub 下载时自带的 .cache 不会被读取，不算多余
        out += [f"{repo['folder']} 有清单以外的文件 {p}" for p in sorted(found - listed) if not p.startswith(".cache/")]
        for f in repo["files"]:
            if f["path"] not in found:
                out.append(f"{repo['folder']} 缺少 {f['path']}")
                continue
            size, full, blob = file_digests(base / f["path"])
            if size != f["bytes"] or (full != f["sha256"] if f["sha256"] else blob != f["git_sha1"]):
                out.append(f"{repo['folder']}/{f['path']} 的大小或摘要不符")
    return out


# ---- 子进程 ----

def child_env():
    """去掉名称像凭据的变量，关闭各库的联网和遥测。"""
    env = {k: v for k, v in os.environ.items() if not SECRET.search(k)}
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", DO_NOT_TRACK="1", PYTHONUTF8="1",
               PYTHONDONTWRITEBYTECODE="1", CUBLAS_WORKSPACE_CONFIG=":4096:8")
    return env


def launch(job: dict, log: Path, heartbeat_s: float, timeout_s: float):
    """启动一个 worker，逐条产出消息。超时只终止自己启动的这个子进程。"""
    lines, started = queue.Queue(), time.monotonic()
    with open(log, "xb") as raw:
        child = subprocess.Popen([sys.executable, "-B", "-m", "packages.B.EXP.worker"], cwd=ROOT, env=child_env(),
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=raw)

        def pump():
            for line in child.stdout:
                lines.put(line)
            lines.put(None)
        threading.Thread(target=pump, daemon=True).start()
        stage, finished = "load", False
        try:
            with contextlib.suppress(BrokenPipeError):
                child.stdin.write(json.dumps(job).encode() + b"\n")
                child.stdin.close()
            while True:
                left = min(heartbeat_s, timeout_s - (time.monotonic() - started))
                try:
                    line = lines.get(timeout=max(left, 0.01))
                except queue.Empty:
                    raise Failure("hang", stage, "超过时限没有新的心跳，已终止子进程") from None
                if line is None:
                    break
                if not line.startswith(MARK.encode()):
                    raw.write(line)
                    continue
                message = json.loads(line[len(MARK):])
                need(message.get("type") in MESSAGES, "worker 回报了未知消息")
                if message["type"] == "beat":
                    stage = message["stage"]
                    if time.monotonic() - started > timeout_s:
                        raise Failure("hang", stage, "超过本组时限，已终止子进程")
                    continue
                if message["type"] == "failure":
                    raise Failure(message["kind"], message["stage"], message["message"], message["repeat"])
                finished = finished or message["type"] in ("done", "environment", "prepared")
                yield message
            code = child.wait(timeout=30)
            if code or not finished:
                raise Failure("crash", stage, f"子进程异常退出，退出码 {code}")
        finally:
            if child.poll() is None:
                child.kill()
            child.wait()


def ask(job, log, limits, wanted):
    """只取一条结果的子进程。"""
    found = [m for m in launch(job, log, limits["heartbeat_s"], limits["block_timeout_s"]) if m["type"] == wanted]
    return found[0]["value"]


# ---- 状态。全部从日志重算，不另存 ----

class State:
    def __init__(self, plan, journal):
        self.plan, self.journal = plan, journal

    def rows(self, kind):
        return [r for r in self.journal.rows if r["kind"] == kind]

    def attempts(self, block):
        """返回该组每次执行的结局：succeeded、failed、interrupted 或 running。"""
        out = {}
        for r in self.rows("block_start"):
            if r["block"] == block.key:
                out[r["attempt_no"]] = "running"
        for r in self.rows("block_end"):
            if r["block"] == block.key:
                out[r["attempt_no"]] = r["outcome"]
        return out

    def last_event(self, run_id):
        found = [r["event"] for r in self.rows("attempt") if r["event"]["run_id"] == run_id]
        return found[-1] if found else None

    def stopped(self):
        """需要停下的失败。续跑不会越过它，须修正后用新配置重开。"""
        ends = [r for r in self.rows("block_end") if r["outcome"] != "interrupted"]
        for r in ends:
            if r["outcome"] == "failed" and FAILURES[r["failure"]][1]:
                return r["failure"]
        if len(ends) > 1 and all(r["outcome"] == "failed" for r in ends[-2:]):
            return "连续两组失败"
        return None


# ---- 主流程 ----

class Runner:
    def __init__(self, plan, folder, config_path, operator, fault=None, clock=time.monotonic):
        need(re.fullmatch(r"[A-Z]{1,3}-[0-9]{3,6}", operator), "operator 须为匿名代号，例如 OP-001")
        self.plan, self.folder, self.config_path, self.operator, self.fault = plan, folder, Path(config_path).resolve(), operator, fault
        self.backend = backends.make(plan.backend)
        self.journal = Journal(folder / "journal.jsonl")
        self.state = State(plan, self.journal)
        self.limits, self.clock, self.began = plan.config["limits"], clock, clock()

    def log_path(self, name):
        n = 1
        while (path := self.folder / "logs" / f"{name}-{n}.log").exists():
            n += 1
        return path

    def job(self, task, **more):
        return {"task": task, "backend": self.plan.backend, "config": str(self.config_path), "experiment_id": self.plan.experiment_id,
                "shared": str(self.folder / "shared"), "fault": self.fault, **more}

    def run(self):
        need(shutil.disk_usage(self.folder).free >= self.limits["min_free_disk_mib"] << 20, "输出目录所在磁盘空间不足")
        write_once(self.folder / "identity.json", {"experiment_id": self.plan.experiment_id, **self.plan.identity})
        write_once(self.folder / "config.json", self.plan.config)
        self.journal.add("session_start", resumed=bool(self.journal.rows))
        self.close_interrupted()
        try:
            self.check_environment()
            for block in self.plan.blocks:
                if self.state.stopped() or self.clock() - self.began > self.limits["total_timeout_s"]:
                    break
                if self.runnable(block):
                    self.run_block(block, self.prepare(block))
        except Failure as exc:
            self.journal.add("setup_failure", failure=exc.kind, stage=exc.stage, message=redact(exc))
            return self.finish(exc.kind)
        return self.finish(self.state.stopped())

    def finish(self, stopped):
        done = [self.state.last_event(self.plan.run_id(b, n)) for b in self.plan.blocks for n in range(self.plan.config["repeats"])]
        good = sum(bool(e) and e["status"] == "succeeded" for e in done)
        if stopped is None and good < len(done) and self.clock() - self.began > self.limits["total_timeout_s"]:
            stopped = "达到总时限"
        self.journal.add("session_end", succeeded=good, planned=len(done), stopped=stopped)
        return {"experiment_id": self.plan.experiment_id, "planned": len(done), "succeeded": good, "stopped": stopped,
                "synthetic": self.backend.synthetic}

    def check_environment(self):
        env = ask(self.job("environment"), self.log_path("environment"), self.limits, "environment")
        env_ref = "env:" + digest(env["stable"])
        before = self.state.rows("environment")
        need(not before or before[0]["env_ref"] == env_ref, "环境与首次运行不同，不能续跑。请用新目录重开整组")
        self.journal.add("environment", env_ref=env_ref, **env)
        self.env_ref = env_ref
        if not self.backend.synthetic:
            problems = records.environment_problems(self.plan.config, env)
            if problems:
                raise Failure("environment", "validate", "；".join(problems))

    def close_interrupted(self):
        """上次没有写完的尝试记为 interrupted，保留原行，另起一次尝试。"""
        for block in self.plan.blocks:
            for n, outcome in self.state.attempts(block).items():
                if outcome != "running":
                    continue
                self.end_runs(block, Failure("interrupted", "inference", "上次运行中断，结局未记录"))
                self.journal.add("block_end", block=block.key, attempt_no=n, outcome="interrupted", failure="interrupted")

    def runnable(self, block):
        past = list(self.state.attempts(block).values())
        return ("succeeded" not in past and past.count("failed") < self.limits["max_attempts"]
                and past.count("interrupted") <= MAX_INTERRUPTIONS)

    def prepare(self, block):
        """三组共用的嵌入和潜变量只算一次。续跑时重新核对摘要。"""
        folder = self.folder / "shared" / block.pair
        found = [r for r in self.state.rows("prepared") if r["pair"] == block.pair]
        if not found:
            if folder.exists():  # 上次准备到一半中断，改名留存，重新生成
                n = sum(p.name.startswith(block.pair) for p in folder.parent.iterdir())
                folder.rename(folder.with_name(f"{block.pair}.incomplete-{n}"))
            folder.mkdir()
            value = ask(self.job("prepare", pair={"pair": block.pair, "sample_id": block.sample_id, "seed": block.seed}, shared=str(folder)),
                        self.log_path(f"prepare-{block.pair}"), self.limits, "prepared")
            found = [self.journal.add("prepared", pair=block.pair, value=value)]
        value = found[0]["value"]
        self.freeze(block.pair, value)
        for name, want in value["files"].items():
            path = folder / name
            if not path.is_file() or file_digests(path)[1] != want:
                raise Failure("storage", "preprocess", f"共用文件 {name} 缺失或被改动")
        return value

    def freeze(self, pair, prepared):
        """批次、请求和计划任务先于任何去噪写入。IF 要求批次内种子相同，所以每对样本和种子一个批次。

        可能写到一半中断，所以逐条补齐，已有的不重写。
        """
        blocks = [b for b in self.plan.blocks if b.pair == pair]
        meta = self.plan.samples[blocks[0].sample_id].meta
        if not any(r["batch"]["batch_id"] == self.plan.batch_id(pair) for r in self.state.rows("batch")):
            self.journal.add("batch", batch={
                "contract": "experiment_batch", "contract_version": "1.0", "batch_id": self.plan.batch_id(pair), "batch_kind": "controlled",
                "repeat_of": None, "protocol_ref": self.plan.config["protocol_ref"], "sample_id": meta["sample_id"], "brief_ref": meta["brief_ref"],
                "env_ref": self.env_ref, "config_ref": self.plan.identity["config_sha256"],
                "planned_tasks": len(blocks) * self.plan.config["repeats"], "frozen_at": records.now()})
        written = {r["run_id"] for r in self.state.rows("request")}
        for b in blocks:
            body = records.request(self.plan, b, prepared["token_checks"])
            for repeat in range(self.plan.config["repeats"]):
                run_id = self.plan.run_id(b, repeat)
                if run_id not in written:
                    self.journal.add("request", run_id=run_id, request=body, request_sha256=digest(body))
                if self.state.last_event(run_id) is None:
                    self.event(b, repeat, "planned", attempt_id=None, retry_of=None)

    def event(self, block, repeat, status, *, attempt_id, retry_of, detail=None, **more):
        run_id = self.plan.run_id(block, repeat)
        ref = next(r["request_sha256"] for r in self.state.rows("request") if r["run_id"] == run_id)
        event_no = 1 + sum(r["event"]["run_id"] == run_id and r["event"]["attempt_id"] == attempt_id for r in self.state.rows("attempt"))
        row = records.attempt_event(self.plan, block, repeat, self.state, synthetic=self.backend.synthetic, env_ref=self.current_env(),
                                    attempt_id=attempt_id, event_no=event_no, retry_of=retry_of, params_ref=ref,
                                    operator=self.operator, status=status, **more)
        self.journal.add("attempt", event=row, detail=detail)

    def current_env(self):
        return self.state.rows("environment")[-1]["env_ref"]

    def end_runs(self, block, exc):
        """把该组还没有结局的重复都记为失败。真正出错的一次写明原因，其余写明被连带。"""
        open_runs = []
        for repeat in range(self.plan.config["repeats"]):
            last = self.state.last_event(self.plan.run_id(block, repeat))
            if last and last["status"] == "running":
                open_runs.append((repeat, last))
        culprit = exc.repeat if exc.repeat is not None else (open_runs[0][0] if open_runs else None)
        for repeat, last in open_runs:
            why = redact(exc) if repeat == culprit else f"同组第 {culprit + 1} 次失败后未完成：{redact(exc)}"
            self.event(block, repeat, "failed", attempt_id=last["attempt_id"], retry_of=last["retry_of"], failure_stage=exc.stage,
                       reason=f"{exc.kind}: {why}")

    def run_block(self, block, prepared):
        n = len(self.state.attempts(block)) + 1
        out = self.folder / "attempts" / f"{block.key}-a{n}"
        out.mkdir()
        self.journal.add("block_start", block=block.key, attempt_no=n, position=block.position)
        for repeat in range(self.plan.config["repeats"]):
            run_id = self.plan.run_id(block, repeat)
            before = self.state.last_event(run_id)["attempt_id"]
            self.event(block, repeat, "running", attempt_id="att_" + digest([run_id, n])[:24], retry_of=before)
        left = self.limits["total_timeout_s"] - (self.clock() - self.began)
        try:
            for m in launch(self.job("block", block=block.key, prepared=prepared, out=str(out), shared=str(self.folder / "shared" / block.pair)),
                            self.log_path(f"{block.key}-a{n}"), self.limits["heartbeat_s"], min(self.limits["block_timeout_s"], max(left, 1))):
                if m["type"] == "output":
                    self.accept(block, m, out, prepared)
            missing = [r for r in range(self.plan.config["repeats"]) if self.state.last_event(self.plan.run_id(block, r))["status"] == "running"]
            if missing:
                raise Failure("crash", "store", "子进程正常结束，但缺少输出", missing[0])
        except Failure as exc:
            self.end_runs(block, exc)
            self.journal.add("block_end", block=block.key, attempt_no=n, outcome="failed", failure=exc.kind)
        else:
            self.journal.add("block_end", block=block.key, attempt_no=n, outcome="succeeded", failure=None)

    def accept(self, block, message, out, prepared):
        """调度端重新读盘计算摘要，并核对三组共用的量，不采信子进程的说法。"""
        repeat, measured = message["repeat"], message["measured"]
        last = self.state.last_event(self.plan.run_id(block, repeat))
        need(last["status"] == "running" and message["file"] == f"r{repeat}.png", "worker 重复回报或文件名不符")
        for f in ("initial_latents_sha256", "prompt_embeds_sha256"):
            if measured[f] != prepared[f]:
                raise Failure("condition", "inference", f"{f} 与共用文件不同", repeat)
        raw = (out / message["file"]).read_bytes()
        memory, timing = measured["memory_mib"], measured["timing_ms"]
        elapsed = sum(v for v in timing.values() if v is not None)
        self.event(block, repeat, "succeeded", attempt_id=last["attempt_id"], retry_of=last["retry_of"], output_valid=True,
                   validity_reason="可解码，尺寸相符，不是近似纯色，实际参数与配置一致。未评价画质", elapsed_ms=elapsed, free_mib=memory["free"],
                   peak_allocated_mib=memory["allocated"], peak_reserved_mib=memory["reserved"], peak_device_mib=memory["device"],
                   output_sha256=sha256(raw).hexdigest(), evidence_ref=f"attempts/{out.name}/{message['file']}",
                   detail={**measured, "bytes": len(raw)})


def main(argv=None):
    p = argparse.ArgumentParser(description="按审查过的配置运行三组对照实验")
    sub = p.add_subparsers(dest="command", required=True)
    for name, text in (("plan", "校验配置，列出将要执行的任务和实验编号，不运行"), ("run", "运行，或用 --resume 续跑")):
        s = sub.add_parser(name, help=text)
        s.add_argument("--config", type=Path, required=True)
        s.add_argument("--backend", default="mock")
    s.add_argument("--out", type=Path, required=True, help="仓库之外的已有目录")
    s.add_argument("--operator", required=True, help="匿名代号，例如 OP-001")
    s.add_argument("--confirm", required=True, help="申请中写明的实验编号，不一致则拒绝运行")
    s.add_argument("--resume", action="store_true")
    w = sub.add_parser("weights", help="核对本机权重的大小和摘要，不下载")
    w.add_argument("--dir", type=Path, required=True)
    a = p.parse_args(argv)
    try:
        if a.command == "weights":
            from packages.B.EXP.config import load_weights
            problems = weight_problems(load_weights(), a.dir)
            print(json.dumps({"ok": not problems, "problems": problems}, ensure_ascii=False, indent=1))
            return 1 if problems else 0
        plan = make_plan(a.config, a.backend)
        if a.command == "plan":
            runs = [{"block": b.key, "sample": b.sample_id, "seed": b.seed, "arm": b.arm, "repeats": plan.config["repeats"]} for b in plan.blocks]
            print(json.dumps({"experiment_id": plan.experiment_id, "identity": plan.identity, "blocks": runs}, ensure_ascii=False, indent=1))
            return 0
        need(a.confirm == plan.experiment_id, f"实验编号应为 {plan.experiment_id}，与 --confirm 不符。配置、代码或样本与申请时不同")
        backends.make(a.backend)
        folder = open_folder(a.out, plan, a.resume)
        with exclusive(folder / "lock"):
            result = Runner(plan, folder, a.config, a.operator).run()
    except ConfigError as exc:
        print(f"拒绝：{exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if result["succeeded"] == result["planned"] else 1


if __name__ == "__main__":
    sys.exit(main())
