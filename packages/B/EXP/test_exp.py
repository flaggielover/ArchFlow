"""EXP 自测。全部在 CPU 上用模拟后端运行，不下载模型，不代表任何 GPU 结果。"""
import copy
import importlib.util
import json
from hashlib import sha1, sha256
from pathlib import Path
import shutil
import sys

import numpy as np
import pytest
import rfc8785

from packages.B.EXP import backends, config, records, report, runner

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
    edit("command", "rm -rf /"), edit("name", "../x"), edit("samples", ["../../etc"]), edit("samples", ["house-demo-01-512"] * 2),
    edit("arms", ["none", "canny"]), edit("arms", ["A", "B", "C"]), edit("mode", "simulation"), edit("seeds", []), edit("seeds", [True]),
    edit("seeds", [42, 42]), edit("prompt.negative", ""), edit("prompt.positive", "a\nb"), edit("settings.width", 500),
    edit("settings.strength", float("inf")), edit("settings.strength", 0.04), edit("settings.steps", 20.0), edit("control.scale", 0),
    edit("control.start", 1), edit("control.canny", {}), edit("memory.vae_tile_px", 1024), edit("limits.max_runs", 7),
    edit("limits.max_attempts", 99), edit("limits.block_timeout_s", 10 ** 9), edit("metrics.reference_source", "source_canny"),
    edit("environment.packages", {}), edit("schema", "exp-config 9"),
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
    c["seeds"] = [1, 2, 3]
    blocks = config.expand(config.check(c))
    assert [[b.arm for b in blocks if b.pair == p] for p in ("p000", "p001", "p002")] == [
        ["none", "canny", "depth"], ["canny", "depth", "none"], ["depth", "none", "canny"]]
    assert {(b.sample_id, b.seed) for b in blocks if b.pair == "p001"} == {("house-demo-01-512", 2)}


# ---- 样本与权重 ----

def test_sample_tampering_is_refused(tmp_path):
    name = "house-demo-01-512"
    for victim, change in (("canny.png", lambda b: b + b"0"), ("depth.png", None), ("sample.json", lambda b: b.replace(b"exp-sample 0.1", b"exp-sample 0.2"))):
        folder = tmp_path / victim
        shutil.copytree(config.INPUTS / name, folder / name)
        path = folder / name / victim
        path.unlink() if change is None else path.write_bytes(change(path.read_bytes()))
        with pytest.raises(config.ConfigError):
            config.load_sample(name, folder)


def test_control_values_must_reach_255(tmp_path):
    """写成 0/1 的控制图不会让管线报错，但结果会变，所以入口拦下。"""
    name = "house-demo-01-512"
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
    files, rows, _ = sample.build(512)
    kept = config.load_sample("house-demo-01-512")
    assert all(config.pixels_sha256(raw) == kept.meta["files"][name]["pixels_sha256"] for name, raw in files.items())
    assert checker().validate(kept.meta["records"]) == []
    assert all(r["rights"]["external_processing"] == "allowed" for r in rows if r["contract"] == "asset")


def test_weight_list_matches_project_list():
    w = config.load_weights()
    spec = (ROOT / "docs" / "management" / "Phase-02-PoC-Supplement.md").read_text("utf8")
    big = [f for r in w["repos"] for f in r["files"] if f["sha256"]]
    assert len(big) == 6 and sum(f["bytes"] for f in big) == 11_942_289_700
    for r in w["repos"]:
        assert f"{r['model_id']}/tree/{r['revision']}" in spec
    for f in big:
        assert f["sha256"] in spec and f"{f['bytes']:,}" in spec


def test_weight_check(tmp_path):
    good, small = b"weights", b"{}"
    listed = {"repos": [{"folder": "m", "files": [
        {"path": "u/a.safetensors", "bytes": 7, "sha256": sha256(good).hexdigest(), "git_sha1": None},
        {"path": "c.json", "bytes": 2, "sha256": None, "git_sha1": sha1(b"blob 2\0" + small).hexdigest()}]}]}
    assert len(runner.weight_problems(listed, tmp_path)) == 2
    (tmp_path / "m" / "u").mkdir(parents=True)
    (tmp_path / "m" / "u" / "a.safetensors").write_bytes(good)
    (tmp_path / "m" / "c.json").write_bytes(small)
    assert runner.weight_problems(listed, tmp_path) == []
    (tmp_path / "m" / "u" / "a.safetensors").write_bytes(b"Weights")
    (tmp_path / "m" / "extra.bin").write_bytes(b"x")
    assert len(runner.weight_problems(listed, tmp_path)) == 2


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


def test_real_comparison_rules(finished, monkeypatch):
    """假设记录来自真实后端，逐项破坏后都须拒绝比较。"""
    _, folder, _ = finished
    plan, state = report.load(folder)
    real = type("Real", (), {"synthetic": False})()
    monkeypatch.setattr(report.backends, "make", lambda name: real)
    for r in state.rows("attempt"):
        r["event"]["mode"] = "real"
    assert report.refusals(plan, state) == []
    done = report.finals(state)
    for f in report.SHARED:
        kept, done[0]["detail"][f] = done[0]["detail"][f], "x"
        assert any(f in why for why in report.refusals(plan, state))
        done[0]["detail"][f] = kept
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
    assert len(report.metrics(plan, folder, state)["rows"]) == 6
    assert calls[0] == (plan.samples["house-demo-01-512"].files["structure.png"], plan.config["metrics"])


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
    assert "li" not in text and "abc" not in text and "a.b" not in text and "second" not in text and "0.5/1" in text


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
    with pytest.raises(config.ConfigError, match="Codex"):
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


def test_environment_check():
    c = base()
    e = c["environment"]
    good = {"stable": {"python": "3.11.9", "torch": e["torch"], "cuda": e["cuda"], "packages": dict(e["packages"]), "gpu_total_mib": 24000},
            "observed": {"idle_util_percent": [0, 1, 0, 10, 2]}}
    assert records.environment_problems(c, good) == []
    for path, value in (("python", "3.12.1"), ("python", "3.110.0"), ("torch", "2.6.0"), ("cuda", None), ("packages", {}), ("gpu_total_mib", 8188)):
        assert records.environment_problems(c, {**good, "stable": {**good["stable"], path: value}})
    for idle in ([], [0, 0, 0, 0], [0, 0, 0, 0, 11], [0, 0, 0, 0, None]):
        assert records.environment_problems(c, {**good, "observed": {"idle_util_percent": idle}})


def test_spill_rule():
    assert not records.spilled([900, 100, 100, 110, 100, 100], 8000, 8188)
    assert records.spilled([900, 100, 100, 400, 400, 400], None, None)
    assert records.spilled([1, 1, 1, 1], 8100, 8188)
    assert not records.spilled([], None, None)
