"""EXP 自测。全部在 CPU 上用模拟后端运行，不下载模型，不代表任何 GPU 结果。"""
import copy
from datetime import timedelta
import importlib.util
import json
from hashlib import sha256
from pathlib import Path
import shutil
import sys

import numpy as np
import pytest
import rfc8785

from packages.B.EXP import backends, config, handoff, records, report, runner

ROOT = Path(__file__).resolve().parents[3]
SMOKE = config.HERE / "configs" / "abc-512-smoke.json"
PROBE = config.HERE / "configs" / "abc-1024-probe.json"


def base(**limits):
    c = config.load_json(SMOKE)
    c["limits"].update(limits)
    return c


def saved(tmp_path, c, name="c.json"):
    path = tmp_path / name
    path.write_text(json.dumps(c), encoding="utf-8")
    return path


def start(tmp_path, c=None, fault=None, resume=False, clock=None):
    """跑一次，返回（结果，实验目录，计划）。"""
    path = saved(tmp_path, c or base())
    plan = config.make_plan(path, "mock")
    out = tmp_path / "out"
    out.mkdir(exist_ok=True)
    folder = runner.open_folder(out, plan, resume)
    extra = {"clock": clock} if clock else {}
    return runner.Runner(plan, folder, path, "OP-001", fault, **extra).run(), folder, plan


def checker():
    spec = importlib.util.spec_from_file_location("archflow_contract_check", ROOT / "contracts" / "v1" / "check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def finished(tmp_path_factory):
    return start(tmp_path_factory.mktemp("ok"))


# ---- 配置 ----

@pytest.mark.parametrize("path", [SMOKE, PROBE])
def test_committed_configs_are_valid(path):
    plan = config.make_plan(path, "mock")
    assert {b.arm for b in plan.blocks} == set(config.ARMS)
    size = plan.config["settings"]["width"]
    assert plan.config["size_conditioning"]["original_size"] == [size, size]  # 审查 T-8
    assert plan.config["metrics"]["tolerances_px"][0] == size * 0.0025        # 审查方案第四节的容差


def edit(path, value):
    def change(c):
        *head, last = path.split(".")
        for k in head:
            c = c[k]
        c[last] = value
    return change


@pytest.mark.parametrize("change", [
    edit("command", "rm -rf /"), edit("name", "../x"), edit("samples", ["../../etc"]), edit("samples", ["house-demo-01-pad512"] * 2),
    edit("arms", ["none", "canny"]), edit("arms", ["A", "B", "C"]), edit("mode", "simulation"), edit("seeds", []), edit("seeds", [True]),
    edit("seeds", [42, 42]), edit("prompt.negative", " "), edit("prompt.positive", "a\nb"), edit("settings.width", 500),
    edit("settings.strength", float("inf")), edit("settings.strength", 0.04), edit("settings.steps", 20.0), edit("control.scale", 0),
    edit("control.start", 1), edit("control.canny", {}), edit("memory.vae_tile_px", 1024), edit("limits.max_runs", 7),
    edit("limits.max_attempts", 99), edit("limits.block_timeout_s", 10 ** 9), edit("metrics.reference_source", "source_canny"),
    edit("environment", {}), edit("settings.vae_dtype", "fp16"), edit("schema", "exp-config 9"),
])
def test_bad_config_is_refused(tmp_path, change):
    c = base()
    change(c)
    with pytest.raises(config.ConfigError):
        config.make_plan(saved(tmp_path, c), "mock")


def test_run_cap_and_malformed_json(tmp_path):
    c = base(max_runs=60)
    c["seeds"] = list(range(11))
    with pytest.raises(config.ConfigError):
        config.check(c)
    for text in ('{"schema": 1, "schema": 2}', '{"a": NaN}', "{", "\ufeff{}"):
        (tmp_path / "x.json").write_text(text, encoding="utf-8")
        with pytest.raises(config.ConfigError):
            config.make_plan(tmp_path / "x.json", "mock")


def test_canonical_matches_rfc8785():
    for value in ({"b": 0.6, "a": [5.0, 1, None, True, "中\n\"", -0.5]}, 0.0001, 2 ** 53 - 1, 1.28, config.load_json(SMOKE)):
        assert config.canonical(value) == rfc8785.dumps(value)
    for value in (1e-7, 2 ** 53, float("nan"), {"中": 1}, {1: 2}, b"x"):
        with pytest.raises((config.ConfigError, ValueError)):
            config.canonical(value)


def test_experiment_id_follows_every_input(tmp_path, monkeypatch):
    first = config.make_plan(saved(tmp_path, base()), "mock").experiment_id
    assert config.make_plan(saved(tmp_path, base(), "again.json"), "mock").experiment_id == first
    c = base()
    c["settings"]["guidance_scale"] = 5.5
    assert config.make_plan(saved(tmp_path, c), "mock").experiment_id != first
    monkeypatch.setattr(config, "code_sha256", lambda: "0" * 64)
    assert config.make_plan(saved(tmp_path, base()), "mock").experiment_id != first


def test_arm_order_rotates_within_pairs():
    c = base(max_runs=18)
    c["rotate_arms"] = True
    c["seeds"] = [1, 2, 3]
    blocks = config.expand(config.check(c))
    assert [[b.arm for b in blocks if b.pair == p] for p in ("p000", "p001", "p002")] == [
        ["none", "canny", "depth"], ["canny", "depth", "none"], ["depth", "none", "canny"]]
    assert {(b.sample_id, b.seed) for b in blocks if b.pair == "p001"} == {("house-demo-01-pad512", 2)}


# ---- 样本与权重 ----

def test_sample_tampering_is_refused(tmp_path):
    name = "house-demo-01-pad512"
    for victim, change in (("canny.png", lambda b: b + b"0"), ("depth.png", None), ("sample.json", lambda b: b.replace(b"exp-sample 0.1", b"exp-sample 0.2"))):
        folder = tmp_path / victim
        shutil.copytree(config.INPUTS / name, folder / name)
        path = folder / name / victim
        path.unlink() if change is None else path.write_bytes(change(path.read_bytes()))
        with pytest.raises(config.ConfigError):
            config.load_sample(name, folder)


def test_control_values_must_reach_255(tmp_path):
    """写成 0/1 的控制图不会让管线报错，但结果会变，所以入口拦下。"""
    name = "house-demo-01-pad512"
    shutil.copytree(config.INPUTS / name, tmp_path / name)
    raw = backends.encode_png(config.png_array((tmp_path / name / "canny.png").read_bytes()) // 255)
    (tmp_path / name / "canny.png").write_bytes(raw)
    meta = config.load_json(tmp_path / name / "sample.json")
    meta["files"]["canny.png"].update(sha256=sha256(raw).hexdigest(), bytes=len(raw))
    (tmp_path / name / "sample.json").write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(config.ConfigError, match="255"):
        config.load_sample(name, tmp_path)


def test_committed_sample_is_reproducible_and_valid():
    from packages.B.EXP import sample
    files, rows, _ = sample.build("pad512")
    kept = config.load_sample("house-demo-01-pad512")
    assert all(config.pixels_sha256(raw) == kept.meta["files"][name]["pixels_sha256"] for name, raw in files.items())
    assert checker().validate(kept.meta["records"]) == []
    assert all(r["rights"]["external_processing"] == "allowed" for r in rows if r["contract"] == "asset")


def test_weight_list_matches_project_list():
    w = config.load_weights()
    spec = (ROOT / "docs" / "management" / "Phase-02-PoC-Supplement.md").read_text("utf8")
    big = [f for r in w["repos"] for f in r["files"] if f["sha256"]]
    assert len(big) == 6 and big == [f for r in w["repos"] for f in r["files"]] and sum(f["bytes"] for f in big) == 11_942_289_700
    for r in w["repos"]:
        assert f"{r['model_id']}/tree/{r['revision']}" in spec
    for f in big:
        assert f["sha256"] in spec and f"{f['bytes']:,}" in spec


# ---- 正常运行 ----

def test_mock_run_is_complete_and_never_real(finished):
    result, folder, plan = finished
    assert result["succeeded"] == result["planned"] == 6 and result["synthetic"] and result["stopped"] is None
    plan, state = report.load(folder)
    s = report.summary(plan, folder, state)
    assert not s["comparable"] and s["arm_difference"] is None and "模拟" in s["refusals"][0]
    assert all(r["event"]["mode"] == "simulation" for r in state.rows("attempt"))
    assert [x["identical"] for x in s["repeat_difference"]] == [True] * 3


def test_only_control_differs_between_arms(finished):
    _, folder, plan = finished
    requests = [r["request"] for r in report.load(folder)[1].rows("request")]
    shared = [{k: v for k, v in q.items() if k not in ("task", "controls")} for q in requests]
    assert all(x == shared[0] for x in shared)
    assert sorted(len(q["controls"]) for q in requests) == [0, 0, 1, 1, 1, 1]
    details = [r["detail"] for r in report.finals(report.load(folder)[1])]
    assert len({d["noise_sha256"] for d in details}) == 1 and all(d["effective"]["x_steps_run"] == 12 for d in details)


def test_records_pass_frozen_contract(finished):
    _, folder, _ = finished
    plan, state = report.load(folder)
    rows = report.contract_records(plan, folder, state)
    assert checker().validate(rows) == []
    broken = copy.deepcopy(rows)
    next(r for r in broken if r["contract"] == "experiment_attempt" and r["arm"] == "canny")["arm"] = "depth"
    assert checker().validate(broken)


def test_evidence_pack(finished, tmp_path):
    _, folder, plan = finished
    listing = report.export(folder, tmp_path / "e")
    text = b"".join(p.read_bytes() for p in (tmp_path / "e").rglob("*") if p.is_file() and p.suffix != ".png").decode()
    assert str(folder) not in text and str(Path.home()) not in text and str(ROOT) not in text
    for name, want in listing["files"].items():
        assert sha256((tmp_path / "e" / name).read_bytes()).hexdigest() == want
    assert len(list((tmp_path / "e" / "outputs").iterdir())) == 6 and listing["local_logs"]
    with pytest.raises(config.ConfigError):
        report.export(folder, tmp_path / "e")


def test_real_comparison_rules(finished):
    """假设记录来自真实后端，逐项破坏后都须拒绝比较。"""
    _, folder, _ = finished
    plan, state = report.load(folder)
    state.synthetic = False
    for r in state.rows("attempt"):
        r["event"]["mode"] = "real"
    assert report.refusals(plan, state) == []
    done = report.finals(state)
    for f in report.SHARED:
        kept, done[0]["detail"][f] = done[0]["detail"][f], "x"
        assert any(f in why for why in report.refusals(plan, state))
        done[0]["detail"][f] = kept
    for n in (0, 1):  # 冷、热两次都要查
        kept, done[2 + n]["event"]["output_sha256"] = done[2 + n]["event"]["output_sha256"], done[n]["event"]["output_sha256"]
        assert any(f"第 {n + 1} 次有两组输出完全相同" in why for why in report.refusals(plan, state))
        done[2 + n]["event"]["output_sha256"] = kept
    done[2]["detail"]["effective"]["control"]["scale"] = 0.5
    assert any("实际参数" in why for why in report.refusals(plan, state))
    done[0]["event"]["status"] = "failed"
    assert any("缺少成功结果" in why for why in report.refusals(plan, state))


def test_metrics_uses_geometry_and_reports_absence(finished, monkeypatch):
    _, folder, _ = finished
    plan, state = report.load(folder)
    monkeypatch.setitem(sys.modules, "packages.B.R12b.image", None)
    assert report.metrics(plan, folder, state)["status"] == "not_run"
    calls = []
    fake = type(sys)("image")
    fake.compare_images = lambda reference, image, mask, settings: calls.append((reference, settings)) or {"ok": 1}
    monkeypatch.setitem(sys.modules, "packages.B.R12b", type(sys)("R12b"))
    monkeypatch.setitem(sys.modules, "packages.B.R12b.image", fake)
    value = report.metrics(plan, folder, state)
    assert len(value["rows"]) == 6 and set(value["source_score"]) == {"house-demo-01-pad512"}
    assert calls[0] == (plan.samples["house-demo-01-pad512"].files["structure.png"], plan.config["metrics"])


# ---- 失败与恢复 ----

def fault(kind, block="p000-canny", repeat=0):
    return {"kind": kind, "block": block, "repeat": repeat}


@pytest.mark.parametrize("kind,recorded,stops", [
    ("cuda_oom", "cuda_oom", True), ("numeric", "numeric", False), ("exit", "crash", False), ("bug", "crash", False),
    ("blank", "blank_output", False), ("effective", "condition", True)])
def test_failures_are_classified(tmp_path, kind, recorded, stops):
    result, folder, plan = start(tmp_path, fault=fault(kind))
    plan, state = report.load(folder)
    s = report.summary(plan, folder, state)
    assert s["failures_by_block"] == {recorded: 1}
    # 显存不足和条件错误停止整个实验，其余失败只影响本组
    assert result["succeeded"] == (2 if stops else 4) and (result["stopped"] == recorded) == stops
    assert s["counts"]["planned_tasks"] == 6 and s["counts"]["failed_attempts"] == 2
    assert checker().validate(report.contract_records(plan, folder, state)) == []
    text = (folder / "journal.jsonl").read_text("utf8")
    assert "someone" not in text and "token=abc" not in text


def test_failure_in_second_repeat_keeps_the_first(tmp_path):
    result, folder, plan = start(tmp_path, fault=fault("numeric", repeat=1))
    state = report.load(folder)[1]
    block = next(b for b in plan.blocks if b.arm == "canny")
    assert [state.last_event(plan.run_id(block, n))["status"] for n in (0, 1)] == ["succeeded", "failed"]
    assert result["succeeded"] == 5


def test_hang_is_killed(tmp_path):
    result, folder, _ = start(tmp_path, base(heartbeat_s=2), fault("hang"))
    assert report.load(folder)[1].rows("block_end")[1]["failure"] == "hang" and result["succeeded"] == 4


def test_two_failed_blocks_in_a_row_stop(tmp_path, monkeypatch):
    original = runner.Runner.job

    def job(self, task, **more):
        return {**original(self, task, **more), "fault": fault("numeric", more.get("block"))}
    monkeypatch.setattr(runner.Runner, "job", job)
    result, folder, _ = start(tmp_path)
    assert result["stopped"] == "连续两组失败" and len(report.load(folder)[1].rows("block_start")) == 2


def crash_after(monkeypatch, kind, arm):
    """在写入某类事件之后立刻中断，模拟断电。"""
    original = records.Journal.add

    def add(self, k, **body):
        row = original(self, k, **body)
        if k == kind and arm in json.dumps(body, ensure_ascii=False):
            raise KeyboardInterrupt
        return row
    monkeypatch.setattr(records.Journal, "add", add)
    return lambda: monkeypatch.setattr(records.Journal, "add", original)


@pytest.mark.parametrize("kind,arm", [("session_start", ""), ("environment", ""), ("prepared", ""), ("batch", ""), ("request", ""), ("attempt", "planned"), ("block_start", "p000-canny"),
                                      ("block_end", "p000-canny")])
def test_resume_after_interruption(tmp_path, monkeypatch, kind, arm):
    restore = crash_after(monkeypatch, kind, arm)
    with pytest.raises(KeyboardInterrupt):
        start(tmp_path)
    restore()
    result, folder, plan = start(tmp_path, resume=True)
    assert result["succeeded"] == 6
    plan, state = report.load(folder)
    starts = [r["block"] for r in state.rows("block_start")]
    assert starts.count("p000-none") == 1  # 已完成的组不重跑
    assert starts.count("p000-canny") == (2 if kind == "block_start" else 1)
    assert checker().validate(report.contract_records(plan, folder, state)) == []


def test_interruption_mid_run_is_recorded_and_retried(tmp_path, monkeypatch):
    original = runner.Runner.accept

    def accept(self, block, message, *rest):
        if block.arm == "canny":
            raise KeyboardInterrupt
        return original(self, block, message, *rest)
    monkeypatch.setattr(runner.Runner, "accept", accept)
    with pytest.raises(KeyboardInterrupt):
        start(tmp_path)
    monkeypatch.setattr(runner.Runner, "accept", original)
    result, folder, plan = start(tmp_path, resume=True)
    plan, state = report.load(folder)
    s = report.summary(plan, folder, state)
    assert result["succeeded"] == 6 and s["failures_by_block"] == {"interrupted": 1} and s["counts"]["failed_attempts"] == 2
    retried = [r["event"] for r in report.finals(state) if r["event"]["retry_of"]]
    assert len(retried) == 2
    assert checker().validate(report.contract_records(plan, folder, state)) == []


def test_interruptions_are_bounded(tmp_path, monkeypatch):
    original = runner.Runner.accept
    monkeypatch.setattr(runner.Runner, "accept", lambda *a: (_ for _ in ()).throw(KeyboardInterrupt))
    for n in range(runner.MAX_INTERRUPTIONS + 1):
        with pytest.raises(KeyboardInterrupt):
            start(tmp_path, resume=n > 0)
    monkeypatch.setattr(runner.Runner, "accept", original)
    result, folder, _ = start(tmp_path, resume=True)
    assert result["succeeded"] == 4  # 第一组不再补跑，后两组照常


def test_failed_block_is_not_rerun_on_resume(tmp_path):
    start(tmp_path, fault=fault("numeric"))
    result, folder, _ = start(tmp_path, resume=True)
    assert result["succeeded"] == 4 and len(report.load(folder)[1].rows("block_start")) == 3


def test_resume_refuses_changed_environment_and_files(tmp_path, monkeypatch):
    _, folder, plan = start(tmp_path)
    journal = runner.State(plan, report.Frozen(folder / "journal.jsonl"))
    assert journal.rows("environment")
    original = runner.ask
    monkeypatch.setattr(runner, "ask", lambda job, *a: {"stable": {"backend": "other"}, "observed": {}} if job["task"] == "environment" else original(job, *a))
    with pytest.raises(config.ConfigError, match="环境"):
        start(tmp_path, resume=True)


def test_shared_file_change_is_caught(tmp_path, monkeypatch):
    restore = crash_after(monkeypatch, "block_end", "p000-none")
    with pytest.raises(KeyboardInterrupt):
        start(tmp_path)
    restore()
    next((tmp_path / "out").glob("*/shared/p000/latents.bin")).write_bytes(b"x")
    assert start(tmp_path, resume=True)[0]["stopped"] == "storage"


def test_total_time_limit(tmp_path):
    ticks = iter([0, 10 ** 6, 10 ** 6, 10 ** 6, 10 ** 6, 10 ** 6, 10 ** 6, 10 ** 6])
    result, *_ = start(tmp_path, clock=lambda: next(ticks))
    assert result["succeeded"] == 0 and result["stopped"] == "达到总时限"


def test_total_time_limit_survives_resume(tmp_path, monkeypatch):
    """续跑不能重新获得一份时限。"""
    restore = crash_after(monkeypatch, "block_end", "p000-none")
    with pytest.raises(KeyboardInterrupt):
        start(tmp_path)
    restore()

    class Later(runner.datetime):
        @classmethod
        def now(cls, tz=None):
            return super().now(tz) + timedelta(hours=2)
    monkeypatch.setattr(runner, "datetime", Later)
    result, folder, _ = start(tmp_path, resume=True)
    assert result["stopped"] == "达到总时限" and result["succeeded"] == 2 and len(report.load(folder)[1].rows("block_start")) == 1


# ---- 日志 ----

def test_journal_detects_edits_and_repairs_torn_tail(tmp_path):
    path = tmp_path / "j.jsonl"
    j = records.Journal(path)
    for n in range(3):
        j.add("x", n=n, text="中文")
    whole = path.read_bytes()
    path.write_bytes(whole + b'{"seq": 4, "ha')
    j = records.Journal(path)
    assert path.read_bytes() == whole and len(j.rows) == 3
    j.add("x", n=3)
    assert len(records.read_journal(path)[0]) == 4
    lines = whole.splitlines(keepends=True)
    for bad in (whole.replace(b'"n":1', b'"n":9'), lines[0] + lines[2], lines[1] + lines[0] + lines[2]):
        path.write_bytes(bad)
        with pytest.raises(config.ConfigError):
            records.read_journal(path)


def test_redact():
    text = records.redact("open /home/li/x.bin C:\\Users\\li\\k.txt https://a.b/c?d token=abc 0.5/1\nsecond")
    assert "li" not in text and "abc" not in text and "a.b" not in text and "second" not in text and "0.5/1" not in text


# ---- 边界 ----

def test_command_line_guards(tmp_path, capsys):
    out = tmp_path / "out"
    out.mkdir()
    plan = config.make_plan(SMOKE, "mock")
    common = ["run", "--config", str(SMOKE), "--operator", "OP-001"]
    ok = ["--confirm", plan.experiment_id]
    assert runner.main([*common, "--out", str(out), "--confirm", "exp-other"]) == 2
    assert runner.main([*common, "--out", str(ROOT), *ok]) == 2
    assert runner.main([*common, "--out", str(out / "missing"), *ok]) == 2
    assert runner.main([*common, "--out", str(out), *ok, "--resume"]) == 2
    assert not list(out.iterdir())
    with pytest.raises(config.ConfigError, match="packages/A/GPU"):
        backends.make("sdxl")
    assert runner.main([*common, "--out", str(out), *ok]) == 0
    assert runner.main([*common, "--out", str(out), *ok]) == 2  # 不覆盖
    capsys.readouterr()


def test_lock_excludes_second_process(tmp_path):
    with runner.exclusive(tmp_path / "lock"):
        with pytest.raises(config.ConfigError):
            with runner.exclusive(tmp_path / "lock"):
                pass


def test_worker_guard_blocks_network_and_programs(tmp_path):
    """在另一个解释器里装上 worker 的拦截，确认联网和启动程序都被拒绝。"""
    import subprocess
    code = ("import sys,socket,subprocess,os\nfrom packages.B.EXP.worker import guard\nsys.addaudithook(guard)\nn=0\n"
            "for f in (lambda: socket.create_connection(('127.0.0.1',9)), lambda: socket.getaddrinfo('example.invalid',80),"
            " lambda: subprocess.run(['true']), lambda: os.system('true')):\n"
            "    try: f()\n    except PermissionError: n+=1\nprint(n)")
    done = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert done.stdout.strip() == "4", done.stderr


def test_credentials_do_not_reach_worker(monkeypatch):
    for name in ("HF_TOKEN", "AWS_SECRET_ACCESS_KEY", "MY_API_KEY", "DB_PASSWORD"):
        monkeypatch.setenv(name, "x")
    env = runner.child_env()
    assert not {"HF_TOKEN", "AWS_SECRET_ACCESS_KEY", "MY_API_KEY", "DB_PASSWORD"} & env.keys() and env["HF_HUB_OFFLINE"] == "1"


def test_spill_rule():
    assert not records.spilled([900, 100, 100, 110, 100, 100], 8000, 8188)
    assert records.spilled([900, 100, 100, 400, 400, 400], None, None)
    assert records.spilled([1, 1, 1, 1], 8100, 8188)
    assert not records.spilled([], None, None)


# ---- 与 PR #54 的对接 ----

A_GPU = ROOT / "packages" / "A" / "GPU"
BUDGET = {"per_attempt": {"currency": "CNY", "amount": "1"}, "total": {"currency": "CNY", "amount": "10"}, "approval_ref": "APP-12345"}  # 虚构编号


def a_run(folder, synthetic=True, count=6, **last):
    """按 run.py 的格式手写一个输出目录。数值全是编的，只用来检验导入。last 改写最后一行。"""
    folder.mkdir()
    plan = config.make_plan(SMOKE, "mock")
    sample = plan.samples["house-demo-01-pad512"]
    run = dict(environment="e" * 64, config="c", inputs=sha256(handoff.package(sample)["input.json"]).hexdigest(), phase="smoke", script="a" * 64, fraction=.9, weights="w")
    models = [{"repo": r["model_id"], "revision": r["revision"], **f} for r in plan.weights["repos"] for f in r["files"]]
    for name, value in (("run", run), ("settings", handoff.technical(plan)), ("models", models),
                        ("input", json.loads(handoff.package(sample)["input.json"]))):
        (folder / f"{name}.json").write_text(json.dumps(value), "utf-8")
    rows, pixels = [], config.png_array(sample.files["normalized.png"])
    for n in range(count):
        arm, name = "NCD"[n // 2], handoff.RUNS[n % 2]
        image = backends.encode_png(np.roll(pixels, n // 2, axis=1))
        (folder / f"{arm}-{name}.png").write_bytes(image)
        kind = {"N": None, "C": "canny", "D": "depth"}[arm]
        rows.append(dict(run, arm=arm, run=name, condition=kind, control=kind and {"scale": .8, "start": 0, "end": 1}, status="ok", stage="save",
                         synthetic=synthetic, start=1.8e9 + 10 * n, end=1.8e9 + 10 * n + 9, total_s=9., load_s=1., preprocess_s=.1, denoise_s=6.,
                         decode_s=1., save_s=.1, step_s=[.5] * 12, steps=12, noise="n", initial="x", latent="l", embedding="e", scheduler="h",
                         scheduler_raw=sha256(b"fixture").hexdigest(), scheduler_defaults=["fixture"],
                         peak_allocated=2 ** 30 + 1, peak_reserved=2 ** 31, telemetry=[{"device_used_mib": 5000}], output=sha256(image).hexdigest()))
    rows[-1].update(last)
    if last.get("failure") == "worker_exit":
        rows[-1].update(status="failed", code=-9)
    (folder / "attempts.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")
    return folder


def test_package_is_stable_and_named_honestly(tmp_path):
    files = handoff.package(config.load_sample("house-demo-01-pad512"))
    assert set(files) == {"input.json", "input.png", "canny.png", "depth.png", "mask.png"}
    assert json.loads(files["input.json"])["sample"] == "house-demo-01-pad512"
    want = handoff.write_package(config.load_sample("house-demo-01-pad512"), tmp_path / "in")
    assert want == sha256(files["input.json"]).hexdigest()
    assert want in (config.HERE / "Application-01.md").read_text("utf-8")  # 申请写明的摘要须是当前这份
    with pytest.raises(config.ConfigError):
        handoff.write_package(config.load_sample("house-demo-01-pad512"), tmp_path / "in")


@pytest.mark.parametrize("synthetic", [True, False])
def test_import_gives_valid_contract_records(tmp_path, synthetic):
    plan, state = handoff.load_run(a_run(tmp_path / "r", synthetic), "OP-001", None if synthetic else BUDGET)
    rows = report.contract_records(plan, tmp_path / "r", state)
    assert checker().validate(rows, as_of="2027-02-01T00:00:00Z") == []
    assert {r["mode"] for r in rows if r["contract"] == "experiment_attempt"} == ({"simulation"} if synthetic else {"real"})
    s = report.summary(plan, tmp_path / "r", state)
    assert s["counts"]["succeeded_tasks"] == 6 and s["comparable"] is not synthetic and s["synthetic"] is synthetic
    assert s["synthetic_geometry"] == ["house-demo-01-pad512"] and "合成场景" in s["notice"]


def test_import_command(tmp_path, capsys):
    folder = a_run(tmp_path / "r")
    assert handoff.main(["import", "--run", str(folder), "--to", str(tmp_path / "e"), "--operator", "OP-001"]) == 0
    assert len(list((tmp_path / "e" / "outputs").iterdir())) == 6
    real = a_run(tmp_path / "real", synthetic=False)
    assert handoff.main(["import", "--run", str(real), "--to", str(tmp_path / "f"), "--operator", "OP-001"]) == 2  # 真实运行须写预算
    assert not (tmp_path / "f").exists()


@pytest.mark.parametrize("last,recorded", [
    ({"status": "failed", "failure": "budget", "stage": "denoise_decode"}, "interrupted"),
    ({"status": "failed", "failure": "numeric", "stage": "denoise_decode"}, "numeric"),
    ({"status": "failed", "failure": "blank_output", "stage": "denoise_decode"}, "blank_output"),
    ({"status": "failed", "failure": "cuda_oom", "stage": "denoise_decode"}, "cuda_oom"),
    ({"status": "failed", "failure": "ValueError", "stage": "preprocess"}, "condition"), ({"failure": "worker_exit"}, "crash")])
def test_import_keeps_failures_in_the_denominator(tmp_path, last, recorded):
    plan, state = handoff.load_run(a_run(tmp_path / "r", False, 3, **last), "OP-001", BUDGET)
    s = report.summary(plan, tmp_path / "r", state)
    assert s["counts"] == {"planned_tasks": 6, "started_tasks": 3, "succeeded_tasks": 2, "attempts": 3, "failed_attempts": 1}
    assert s["failures_by_block"] == {recorded: 1} and not s["comparable"]
    assert checker().validate(report.contract_records(plan, tmp_path / "r", state), as_of="2027-02-01T00:00:00Z") == []


def test_expired_preflight_is_an_interruption_before_inference(tmp_path):
    """首行遇到回执过期：计入一次失败尝试，其余五次未开始，契约记录合格，不带出原文。"""
    folder = a_run(tmp_path / "r", False, 1, status="failed", failure="preflight_expired", stage="preflight")
    plan, state = handoff.load_run(folder, "OP-001", BUDGET)
    s = report.summary(plan, folder, state)
    assert s["counts"] == {"planned_tasks": 6, "started_tasks": 1, "succeeded_tasks": 0, "attempts": 1, "failed_attempts": 1}
    assert s["failures_by_block"] == {"interrupted": 1} and not s["comparable"]
    event = state.rows("attempt")[-1]["event"]
    assert (event["status"], event["failure_stage"], event["reason"]) == ("failed", "validate", "interrupted: INTERRUPTED")
    rows = report.contract_records(plan, folder, state)
    assert checker().validate(rows, as_of="2027-02-01T00:00:00Z") == [] and "preflight_expired" not in json.dumps(rows)


@pytest.mark.parametrize("failure,stage,want", [
    ("preflight_expired", "preflight", ("interrupted", "validate")),
    # 只认上面这一对，其余组合与改动前相同
    ("preflight_expired", "preprocess", ("condition", "preprocess")), ("preflight_expired", None, ("crash", "inference")),
    ("ValueError", "preflight", ("crash", "inference")), ("PREFLIGHT_EXPIRED", "preflight", ("crash", "inference")),
    ("ValueError", "preprocess", ("condition", "preprocess")), ("ValueError", "components", ("crash", "load")),
    ("budget", "preprocess", ("interrupted", "preprocess")), ("budget", "denoise_decode", ("interrupted", "inference")),
    ("numeric", "denoise_decode", ("numeric", "inference")), ("blank_output", "denoise_decode", ("blank_output", "inference")),
    ("cuda_oom", "components", ("cuda_oom", "load")), ("MemoryError", "components", ("host_oom", "load")),
    ("OSError", "save", ("crash", "store")), ("worker_exit", None, ("crash", "inference"))])
def test_failure_mapping(failure, stage, want):
    assert handoff.failure({"failure": failure, "stage": stage}) == want
    if failure == "worker_exit":
        assert handoff.failure({"failure": failure, "stop_reason": "timeout"}) == ("hang", "inference")


def test_import_rejects_blank_and_foreign_runs(tmp_path):
    folder = a_run(tmp_path / "blank", False)
    raw = backends.encode_png(np.full((512, 512, 3), 127, np.uint8))
    (folder / "D-warm.png").write_bytes(raw)
    lines = (folder / "attempts.jsonl").read_text("utf-8").splitlines()
    lines[-1] = json.dumps({**json.loads(lines[-1]), "output": sha256(raw).hexdigest()})
    (folder / "attempts.jsonl").write_text("\n".join(lines) + "\n", "utf-8")
    plan, state = handoff.load_run(folder, "OP-001", BUDGET)
    assert report.summary(plan, folder, state)["failures_by_block"] == {"blank_output": 1}
    for n, (name, change) in enumerate([
            ("settings.json", lambda v: v.update(seed=43)), ("input.json", lambda v: v["files"].update(canny="0")),
            ("input.json", lambda v: v.update(sample="AF-H02")), ("run.json", lambda v: v.update(inputs="0" * 64)),
            ("models.json", lambda v: v[0].update(sha256="0")), ("run.json", lambda v: v.update(script="other"))]):
        folder = a_run(tmp_path / f"r{n}", False)
        value = json.loads((folder / name).read_text("utf-8"))
        change(value)
        (folder / name).write_text(json.dumps(value), "utf-8")
        with pytest.raises(config.ConfigError):
            handoff.load_run(folder, "OP-001", BUDGET)
    folder = a_run(tmp_path / "png", False)
    (folder / "C-cold.png").write_bytes(raw)
    with pytest.raises(config.ConfigError, match="摘要"):
        handoff.load_run(folder, "OP-001", BUDGET)


@pytest.mark.skipif(not (A_GPU / "analysis.py").is_file(), reason="PR #54 尚未合入")
def test_against_the_real_entry(tmp_path):
    """直接用 #54 的代码核对：配置和权重清单一致，输入包除样本名外全部通过。"""
    from packages.A.GPU import analysis
    plan = config.make_plan(SMOKE, "mock")
    assert analysis.config(A_GPU / "technical.json") == handoff.technical(plan)
    listed = {(m["repo"], m["revision"], m["path"]): (m["bytes"], m["sha256"]) for m in config.load_json(A_GPU / "models.json") if m["sha256"]}
    assert listed == {(r["model_id"], r["revision"], f["path"]): (f["bytes"], f["sha256"]) for r in plan.weights["repos"] for f in r["files"]}
    folder = tmp_path / "in"
    want = handoff.write_package(config.load_sample("house-demo-01-pad512"), folder)
    try:
        _, images = analysis.inputs(folder, want)
    except ValueError as exc:
        assert str(exc) == "scope"  # 4f34abd 只认样本名 AF-H02，须由 Codex 登记本样本
        text = (folder / "input.json").read_text("utf-8").replace("house-demo-01-pad512", "AF-H02")
        (tmp_path / "in" / "input.json").write_bytes(text.encode())
        _, images = analysis.inputs(folder, sha256(text.encode()).hexdigest())  # 仅测试内替换，证明其余检查都通过
    run = a_run(tmp_path / "r", False)
    for line in (run / "attempts.jsonl").read_text("utf-8").splitlines():
        assert json.loads(line)["synthetic"] is False
    rows = [{**json.loads(x), "config": analysis.CONFIG_SHA} for x in (run / "attempts.jsonl").read_text("utf-8").splitlines()]
    analysis.validate(rows)  # 手写的记录格式与 #54 的检查一致
    (run / "attempts.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")
    analysis.export(run, images)
    (run / "run.json").write_text(json.dumps({**json.loads((run / "run.json").read_text("utf-8")), "config": analysis.CONFIG_SHA}), "utf-8")
    assert report.summary(*(lambda p, s: (p, run, s))(*handoff.load_run(run, "OP-001", BUDGET)))["comparable"]

@pytest.mark.parametrize("message", [
    "api_key=FAKE", "access_token: FAKE", "Authorization: Bearer FAKE", "X-Auth: FAKE",
    '{"password": "FAKE"}', "Cookie: session=FAKE", "abc\\path with space\\FAKE",
    "first\nsecond FAKE", "query?sig=FAKE", "unstructured FAKE"
])
def test_no_external_error_text(message):
    assert records.redact(message) == records.redact(RuntimeError(message)) == "细节已隐藏"
    err = records.Failure("numeric", "inference", message)
    assert records.redact(err) == "NUMERIC_ANOMALY"
    assert records.reason(err.kind) == "numeric: NUMERIC_ANOMALY"


def test_error_export_contains_only_safe_fields(tmp_path):
    _, folder, _ = start(tmp_path, fault=fault("bug"))
    (folder / "logs" / "FAKE-user.log").write_bytes(b"FAKE")
    journal = folder / "journal.jsonl"
    before = journal.read_bytes()
    target = tmp_path / "external"
    report.export(folder, target)
    assert not (target / "journal.jsonl").exists() and journal.read_bytes() == before
    contents = b"".join(p.read_bytes() for p in target.rglob("*") if p.is_file() and p.suffix != ".png")
    assert b"FAKE" not in contents and b"PROVIDER_REJECTED" in contents
    assert sha256(before).hexdigest().encode() in contents


def test_old_failure_text_rejected_before_export(tmp_path):
    _, folder, _ = start(tmp_path, fault=fault("bug"))
    journal = records.Journal(folder / "journal.jsonl")
    event = next(r["event"] for r in journal.rows if r["kind"] == "attempt" and r["event"]["status"] == "failed")
    journal.add("attempt", event={**event, "reason": "crash: FAKE"})
    target = tmp_path / "external"
    with pytest.raises(config.ConfigError):
        report.export(folder, target)
    assert not target.exists()


@pytest.mark.parametrize("flag", [True, None, "false", 0])
def test_mixed_or_ambiguous_origin_refused(tmp_path, flag):
    folder = a_run(tmp_path / "trial", False)
    path = folder / "attempts.jsonl"
    rows = [json.loads(x) for x in path.read_text("utf8").splitlines()]
    if flag is None:
        del rows[-1]["synthetic"]
    else:
        rows[-1]["synthetic"] = flag
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf8")
    with pytest.raises(config.ConfigError):
        handoff.load_run(folder, "OP-001", BUDGET)


def test_exit_cannot_disguise_success(tmp_path):
    folder = a_run(tmp_path / "trial", False)
    path = folder / "attempts.jsonl"
    rows = [json.loads(x) for x in path.read_text("utf8").splitlines()]
    rows[-1].update(failure="worker_exit", synthetic=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf8")
    with pytest.raises(config.ConfigError):
        handoff.load_run(folder, "OP-001", BUDGET)


def test_import_does_not_relay_unknown_failure(tmp_path):
    folder = a_run(tmp_path / "r", False, 3, status="failed", failure="FAKE-opaque")
    plan, state = handoff.load_run(folder, "OP-001", BUDGET)
    assert b"FAKE" not in report.table(state)
    assert "FAKE" not in json.dumps(report.contract_records(plan, folder, state))


def test_import_requires_anonymous_metadata(tmp_path):
    folder = a_run(tmp_path / "r", False)
    with pytest.raises(config.ConfigError):
        handoff.load_run(folder, "FAKE-private-label", BUDGET)
    for bad in ({"approval_ref": "Authorization: FAKE"}, {"total": {"currency": "USD", "amount": "FAKE"}},
                {"other": "FAKE"}, {"per_attempt": {"currency": "CNY", "amount": "1", "secret": "FAKE"}}):
        with pytest.raises(config.ConfigError):
            handoff.load_run(folder, "OP-001", {**BUDGET, **bad})
    plan, state = handoff.load_run(folder, "OP-001", BUDGET)
    state.rows("attempt")[0]["event"]["operator"] = "FAKE"
    with pytest.raises(config.ConfigError):
        report.pack(plan, folder, state)


def test_exit_only_never_assumes_simulated_or_free(tmp_path):
    f = a_run(tmp_path / "exited", False, 1, failure="worker_exit", stop_reason="timeout")
    with pytest.raises(config.ConfigError):
        handoff.load_run(f, "OP-001")
    plan, state = handoff.load_run(f, "OP-001", BUDGET)
    assert not state.synthetic and report.summary(plan, f, state)["failures_by_block"] == {"hang": 1}
    for content in ("", '{"arm":"N","failure":"worker_exit","status":"failed","code":9}\n'):
        (f / "attempts.jsonl").write_text(content, encoding="utf8")
        with pytest.raises(config.ConfigError):
            handoff.load_run(f, "OP-001", BUDGET)


@pytest.mark.parametrize("change", [{"failure": "cuda_oom"}, {"failure": "numeric"}, {"stop_reason": "timeout"},
                                    {"failure": {}}, {"total_s": -1}, {"start": None}, {"start": 10**20},
                                    {"start": 1.0}, {"end": 1.0}, {"save_s": -1}])
def test_ambiguous_run_refused(tmp_path, change):
    f = a_run(tmp_path / "trial", False, **change)
    with pytest.raises(config.ConfigError):
        handoff.load_run(f, "OP-001", BUDGET)


@pytest.mark.parametrize("field", ["validity_reason", "missing_reason", "failure_stage", "operator"])
def test_dirty_event_not_exported(finished, field):
    _, folder, _ = finished
    plan, state = report.load(folder)
    state.rows("attempt")[0]["event"][field] = "FAKE"
    with pytest.raises(config.ConfigError):
        report.pack(plan, folder, state)


def test_png_trailer_refused(tmp_path):
    f = a_run(tmp_path / "trial")
    raw = (f / "N-cold.png").read_bytes() + b"FAKE"
    (f / "N-cold.png").write_bytes(raw)
    with pytest.raises(config.ConfigError):
        report.output(f, {"evidence_ref": "N-cold.png", "output_sha256": sha256(raw).hexdigest()})

def test_unresolved_parent_failure_never_comparable(tmp_path):
    folder = a_run(tmp_path / "r", False)
    (folder / "failure.json").write_text("{}", encoding="utf8")
    with pytest.raises(config.ConfigError):
        handoff.load_run(folder, "OP-001", BUDGET)


@pytest.mark.parametrize("value", ["FAKE", -1, True, 1.0, 24577, None])
def test_bad_device_samples_rejected(tmp_path, value):
    folder = a_run(tmp_path / "telemetry", telemetry=[{"device_used_mib": value}])
    with pytest.raises(config.ConfigError):
        handoff.load_run(folder, "OP-001")


@pytest.mark.parametrize("bad", [{"stage": "components"}, {"total_s": 9000}, {"load_s": 8}])
def test_inconsistent_success_rejected(tmp_path, bad):
    with pytest.raises(config.ConfigError):
        handoff.load_run(a_run(tmp_path / "times", **bad), "OP-001")


def test_approval_reference_is_anonymous():
    report.check_budget({**BUDGET, "approval_ref": "APP-12345"})
    with pytest.raises(config.ConfigError):
        report.check_budget({**BUDGET, "approval_ref": "hf_FAKE"})


@pytest.mark.parametrize("field", ["env_ref", "model_ref", "batch_id"])
def test_mutated_state_never_packed(finished, field):
    _, folder, _ = finished
    plan, state = report.load(folder)
    state.rows("attempt")[0]["event"][field] = "FAKE"
    with pytest.raises(config.ConfigError):
        report.pack(plan, folder, state)


def test_export_enforces_if_before_writing(finished, tmp_path, monkeypatch):
    _, folder, _ = finished
    target = tmp_path / "should-not-exist"
    monkeypatch.setattr(report, "contract_records", lambda *args: [{"contract": "unknown"}])
    with pytest.raises(config.ConfigError, match="IF"):
        report.export(folder, target)
    assert not target.exists()


@pytest.mark.parametrize("ref", ["FIXTURE", "FIXTURE-001", "TEST-123", "MOCK-123", "DEMO-123", "SAMPLE-123"])
def test_real_run_needs_a_real_approval_reference(tmp_path, ref):
    budget = {**BUDGET, "approval_ref": ref}
    handoff.load_run(a_run(tmp_path / "sim"), "OP-001", budget)
    folder = a_run(tmp_path / "real", False)
    with pytest.raises(config.ConfigError, match="测试批准编号"):
        handoff.load_run(folder, "OP-001", budget)
    plan, state = handoff.load_run(folder, "OP-001", BUDGET)
    for changed in (budget, None):  # 导入后再改也不能导出
        state.budget = changed
        with pytest.raises(config.ConfigError):
            report.pack(plan, folder, state)


def reseal(path, change):
    """改日志并重算整条摘要链，模拟有写权限的人做的一致性篡改。"""
    rows, last = [json.loads(x) for x in path.read_bytes().splitlines()], None
    lines = []
    for row in rows:
        change(row)
        row["previous"] = last
        lines.append(config.canonical(row))
        last = sha256(lines[-1]).hexdigest()
    path.write_bytes(b"\n".join(lines) + b"\n")


@pytest.mark.parametrize("field,value", [("protocol_ref", "FAKE"), ("config_ref", "0" * 64), ("sample_id", "FAKE"),
                                         ("brief_ref", {"design_brief_id": "brf_fake0001", "version": 1}), ("batch_id", "FAKE")])
def test_resealed_batch_source_refused(finished, tmp_path, field, value):
    folder = tmp_path / "copy"
    shutil.copytree(finished[1], folder)
    reseal(folder / "journal.jsonl", lambda row: None)
    report.export(folder, tmp_path / "same")  # 只重算、不改内容时照常导出
    reseal(folder / "journal.jsonl", lambda row: row["batch"].update({field: value}) if row["kind"] == "batch" else None)
    with pytest.raises(config.ConfigError, match="批次"):
        report.export(folder, tmp_path / "bad")
    assert not (tmp_path / "bad").exists()


def test_unregistered_protocol_refused_even_if_consistent(tmp_path):
    """配置、编号和日志一起改写后彼此一致，仍须与仓库登记的协议相符。"""
    c = base()
    c["protocol_ref"] = "FAKE"
    _, folder, _ = start(tmp_path, c)
    with pytest.raises(config.ConfigError, match="登记"):
        report.export(folder, tmp_path / "bad")
    assert not (tmp_path / "bad").exists()
