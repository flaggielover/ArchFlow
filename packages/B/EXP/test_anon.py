"""匿名样本导入自测。住宅输入、提交号、批准编号和测量值全是虚构的，不含也不推断真实样本。"""
import io
import json
import struct
import zlib
from hashlib import sha256
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
import pytest

from packages.B.EXP import anon, backends, config, handoff, report
from packages.B.EXP.test_exp import A_GPU, BUDGET, SMOKE

NEAR, FAR = 1000., 9000.
OPERATOR = "OP-001"


def png(array):
    data = io.BytesIO()
    Image.fromarray(array).save(data, "PNG")
    return data.getvalue()


def shade(mm):
    return int(255 * (1 / mm - 1 / FAR) / (1 / NEAR - 1 / FAR) + .5)


def an_input(folder, change=None, images=None):
    """虚构的匿名输入包：两块色面加一条由近到远的坡面。返回清单摘要。"""
    folder.mkdir()
    body = slice(64, 448)
    rgb, canny, depth, mask = np.full((512, 512, 3), 255, np.uint8), *(np.zeros((512, 512), np.uint8) for _ in range(3))
    rgb[body], rgb[150:300, 100:260], rgb[200:400, 300:420] = (180, 190, 200), (90, 60, 40), (30, 80, 120)
    canny[body] = cv2.Canny(cv2.cvtColor(rgb[body].copy(), cv2.COLOR_RGB2GRAY), 100, 200, apertureSize=3, L2gradient=False)
    mm = np.linspace(NEAR, FAR, 512)
    depth[body], mask[body] = [shade(v) for v in mm], 255
    files = {"input": png(rgb), "canny": png(canny), "depth": png(depth), "mask": png(mask), **(images or {})}
    meta = {"sample": "AF-H02", "scope": "technical-only", "resolution": 512, "use_until": "2099-01-01T00:00:00+00:00",
            "depth_source": "same-camera CPU projection, axial mm", "depth_map": "inverse near-white, invalid black", "near": NEAR, "far": FAR,
            "canny": [100, 200], "valid_pixels": 384 * 512, "rights_ref": "owner-20261226-one-instance-technical", "nonce": "FAKE-private",
            "depth_pins": [[100, x, shade(mm[x]), float(mm[x])] for x in (10, 200)], "files": {k: sha256(v).hexdigest() for k, v in files.items()}}
    if change:
        change(meta)
    raw = json.dumps(meta).encode()
    for name, data in (("input.json", raw), *((f"{k}.png", v) for k, v in files.items())):
        (folder / name).write_bytes(data)
    return sha256(raw).hexdigest()


def a_run(folder, inputs, approved, synthetic=False, count=6, common=None, **last):
    """按 #54 的格式手写输出目录。last 改写最后一行，common 改写 run.json 和全部行。"""
    folder.mkdir()
    plan = config.make_plan(SMOKE, "mock")
    run = {**dict(environment="e" * 64, config="c", inputs=approved, phase="smoke", script="a" * 64, fraction=.9, weights="w",
                  commit=anon.ENTRY, commit_source="operator-supplied", deadline=1800009999, preflight="p", lock="k"), **(common or {})}
    models = [{"repo": r["model_id"], "revision": r["revision"], **f} for r in plan.weights["repos"] for f in r["files"]]
    for name, value in (("run", run), ("settings", handoff.technical(plan)), ("models", models), ("input", json.loads((inputs / "input.json").read_text()))):
        (folder / f"{name}.json").write_text(json.dumps(value, indent=2), "utf-8")
    pixels, rows = config.png_array((inputs / "input.png").read_bytes()), []
    for n in range(count):
        arm, name = "NCD"[n // 2], handoff.RUNS[n % 2]
        image = backends.encode_png(np.roll(pixels, 1 + n // 2, axis=1))
        (folder / f"{arm}-{name}.png").write_bytes(image)
        kind = {"N": None, "C": "canny", "D": "depth"}[arm]
        rows.append(dict(run, arm=arm, run=name, condition=kind, control=kind and {"scale": .8, "start": 0., "end": 1.}, status="ok", stage="save",
                         synthetic=synthetic, start=1.8e9 + 10 * n, end=1.8e9 + 10 * n + 9, total_s=9., load_s=1., preprocess_s=.1, denoise_s=6.,
                         decode_s=1., save_s=.1, step_s=[.5] * 12, steps=12, noise="n", initial="x", latent="l", embedding="e", scheduler="h",
                         scheduler_raw=sha256(b"fixture").hexdigest(), scheduler_defaults=["fixture"],
                         peak_allocated=2 ** 30 + 1, peak_reserved=2 ** 31, telemetry=[{"device_used_mib": 5000}], output=sha256(image).hexdigest()))
    rows[-1].update(last)
    (folder / "attempts.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")
    return folder


def made(tmp_path, change=None, images=None, **run):
    inputs = tmp_path / "in"
    approved = an_input(inputs, change, images)
    return a_run(tmp_path / "run", inputs, approved, **run), inputs, approved


def snapshot(folder):
    return {p.name: p.read_bytes() for p in folder.iterdir()}


def refused(folder, inputs, approved, match, operator=OPERATOR, budget=BUDGET):
    with pytest.raises(config.ConfigError, match=match):
        anon.load_run(folder, inputs, approved, operator, budget)


def test_import_keeps_identity_and_writes_no_images(tmp_path, capsys):
    folder, inputs, approved = made(tmp_path, error="FAKE-private", headers={"Authorization": "FAKE-private"})
    before = snapshot(folder), snapshot(inputs)
    args = ["--run", str(folder), "--inputs", str(inputs), "--digest", approved, "--operator", OPERATOR, "--budget", "CNY", "1", "10", "APP-12345"]
    assert anon.main([*args, "--to", str(tmp_path / "out")]) == 0
    assert (snapshot(folder), snapshot(inputs)) == before  # 只读
    files = snapshot(tmp_path / "out")
    assert set(files) == {"summary.json", "attempts.csv", "manifest.json"}
    s, everything = json.loads(files["summary.json"]), b"".join(files.values())
    assert (s["sample_id"], s["mode"], s["comparable"], s["refusals"]) == ("AF-H02", "real", True, [])
    assert s["counts"] == {"planned": 6, "started": 6, "succeeded": 6, "failed": 0, "not_started": 0}
    assert s["contract_records"]["status"] == "not_issued" and s["structural_accuracy"] is None and s["entry"]["matches_reviewed"]
    private = json.loads(before[1]["input.json"])["files"].values()
    assert not any(x.encode() in everything for x in ("FAKE", "house-demo", str(tmp_path), approved, *private))
    assert anon.main([*args, "--to", str(tmp_path / "out")]) == 2  # 不覆盖
    for bad in (folder / "x", inputs / "x", config.HERE / "x"):
        assert anon.main([*args, "--to", str(bad)]) == 2 and not bad.exists()
    capsys.readouterr()


def test_samples_cannot_stand_in_for_each_other(tmp_path, capsys):
    """自制样本和匿名样本互相改名、换图、换清单都拒绝，两个导入入口也不能混用。"""
    folder, inputs, approved = made(tmp_path)
    with pytest.raises(config.ConfigError, match="输入清单"):
        handoff.load_run(folder, OPERATOR, BUDGET)
    demo = config.load_sample("house-demo-01-pad512")
    other = tmp_path / "demo"
    want = handoff.write_package(demo, other)
    refused(folder, other, want, "样本身份")
    # 改掉自制样本的名字和授权引用，或只借用它的一张图
    borrowed = {k: demo.files[f"{n}.png"] for k, n in (("input", "normalized"), ("canny", "canny"), ("depth", "depth"), ("mask", "mask"))}
    for n, images in enumerate((borrowed, *({k: borrowed[k]} for k in ("input", "canny", "depth")))):
        (tmp_path / str(n)).mkdir()
        refused(*made(tmp_path / str(n), images=images), "公开自制样本")
    # 重新编码不改变像素，同样认得出
    data = io.BytesIO()
    Image.open(io.BytesIO(borrowed["input"])).save(data, "PNG", compress_level=1)
    assert data.getvalue() != borrowed["input"]
    (tmp_path / "again").mkdir()
    refused(*made(tmp_path / "again", images={"input": data.getvalue()}), "公开自制样本")


@pytest.mark.parametrize("change,match", [
    ({"sample": "AF-H03"}, "样本身份"), ({"sample": "house-demo-01-pad512"}, "样本身份"), ({"rights_ref": "other"}, "样本身份"),
    ({"scope": "formal"}, "样本身份"), ({"use_until": "2020-01-01T00:00:00+00:00"}, "到期"), ({"use_until": "2099-01-01T00:00:00"}, "时区"),
    ({"use_until": "2027-01-15T08:00:10+00:00"}, "授权期限"),
    ({"depth_map": "near-black"}, "条件图"), ({"canny": [50, 200]}, "条件图"), ({"near": 0}, "深度范围"), ({"depth_pins": []}, "校验点"),
    ({"depth_pins": [[100, 10, 200, 5000.], [100, 200, 40, 3000.]]}, "校验点")])
def test_unapproved_input_refused(tmp_path, change, match, monkeypatch):
    if match == "授权期限":  # 固定“现在”，只检验运行时刻晚于期限的情形
        class Clock(anon.datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 12, 26, tzinfo=tz)
        monkeypatch.setattr(anon, "datetime", Clock)
    refused(*made(tmp_path, lambda meta: meta.update(change)), match)


def test_input_package_is_bound_to_the_approved_digest(tmp_path):
    folder, inputs, approved = made(tmp_path)
    refused(folder, inputs, "0" * 64, "获准摘要")
    refused(folder, inputs, approved.upper(), "格式")
    second = tmp_path / "second"
    refused(folder, second, an_input(second, lambda meta: meta.update(nonce="another")), "不是这份输入清单")
    (inputs / "mask.png").write_bytes((inputs / "canny.png").read_bytes())
    refused(folder, inputs, approved, "与清单不符")
    (inputs / "extra.txt").write_text("x")
    refused(folder, inputs, approved, "文件不符")


@pytest.mark.parametrize("run,match", [
    ({"common": {"commit": "0" * 40}}, "提交号"), ({"common": {"commit": "main"}}, "提交号"), ({"lock": "other"}, "同一次运行"),
    ({"synthetic": None}, "来源"), ({"failure": "cuda_oom"}, "失败字段"), ({"total_s": 9000.}, "总耗时"), ({"peak_allocated": -1}, "显存峰值"),
    ({"telemetry": [{"device_used_mib": "FAKE"}]}, "采样"), ({"output": "0" * 64}, "摘要")])
def test_inconsistent_run_refused(tmp_path, run, match):
    last = {k: v for k, v in run.items() if k == "synthetic"}
    folder, inputs, approved = made(tmp_path, **{k: v for k, v in run.items() if k != "synthetic"})
    if last:
        rows = [json.loads(x) for x in (folder / "attempts.jsonl").read_text().splitlines()]
        rows[-1].update(last)
        (folder / "attempts.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    refused(folder, inputs, approved, match)


def test_real_run_needs_budget_and_anonymous_operator(tmp_path):
    folder, inputs, approved = made(tmp_path)
    refused(folder, inputs, approved, "预算", budget=None)
    refused(folder, inputs, approved, "测试批准编号", budget={**BUDGET, "approval_ref": "FIXTURE"})
    refused(folder, inputs, approved, "匿名编号", operator="someone")
    (folder / "failure.json").write_text("{}")
    refused(folder, inputs, approved, "人工核对")


def test_linked_sources_refused(tmp_path):
    folder, inputs, approved = made(tmp_path)
    try:
        (folder / "link.txt").symlink_to(inputs / "input.json")
    except OSError:
        pytest.skip("本机不能建符号链接")
    refused(folder, inputs, approved, "链接")


def summary(tmp_path, budget=BUDGET, **run):
    files = anon.load_run(*made(tmp_path, **run), OPERATOR, budget)
    assert b"FAKE" not in b"".join(files.values())
    return json.loads(files["summary.json"]), files["attempts.csv"].decode().splitlines()


@pytest.mark.parametrize("last,recorded", [
    ({"failure": "cuda_oom", "stage": "denoise_decode"}, "cuda_oom,inference"), ({"failure": "FAKE text", "stage": "FAKE"}, "crash,inference"),
    ({"failure": "worker_exit", "stop_reason": "timeout"}, "hang,"), ({"failure": "ValueError", "stage": "preprocess"}, "condition,preprocess"),
    ({"failure": "preflight_expired", "stage": "preflight"}, "interrupted,validate")])
def test_failures_stay_in_the_denominator(tmp_path, last, recorded):
    s, table = summary(tmp_path, count=3, status="failed", **last)
    assert s["counts"] == {"planned": 6, "started": 3, "succeeded": 2, "failed": 1, "not_started": 3}
    assert not s["comparable"] and s["arm_difference"] is None and f"canny,cold,failed,{recorded}" in table[-1]
    assert ("父进程观测" in s["notice"]) is (last["failure"] == "worker_exit")


def test_simulated_or_unpaired_runs_are_not_compared(tmp_path):
    for name, budget, run, word in (("a", None, {"synthetic": True}, "模拟"), ("b", BUDGET, {"noise": "other"}, "noise"),
                                    ("c", BUDGET, {"condition": "canny"}, "控制条件"), ("d", BUDGET, {"embedding": None}, "embedding"),
                                    ("e", BUDGET, {"common": {"commit": "b" * 40}}, None)):
        (tmp_path / name).mkdir()
        s, _ = summary(tmp_path / name, budget, **run)
        assert s["mode"] == ("simulation" if name == "a" else "real")
        if word is None:  # 提交号不同不拒绝，但须标明不是核对过的版本
            assert s["comparable"] and not s["entry"]["matches_reviewed"]
        else:
            assert not s["comparable"] and s["arm_difference"] is None and any(word in x for x in s["refusals"])


def chunk(kind, data=b"", crc=None):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) if crc is None else crc)


SIGN, IEND = b"\x89PNG\r\n\x1a\n", chunk(b"IEND")
IHDR = chunk(b"IHDR", struct.pack(">IIBBBBB", 512, 512, 8, 2, 0, 0, 0))


def lines(rgb, kind=0):
    """未压缩的扫描行。kind 为 0 不滤波，为 2 则减去上一行。"""
    up = rgb if kind == 0 else rgb - np.vstack([np.zeros_like(rgb[:1]), rgb[:-1]])
    return b"".join(bytes([kind]) + row.tobytes() for row in up)


def packed(data, *cuts):
    """按给定位置切开压缩流，组成只有三种块的 PNG。"""
    edges = [0, *cuts, len(data)]
    return SIGN + IHDR + b"".join(chunk(b"IDAT", data[a:b]) for a, b in zip(edges, edges[1:])) + IEND


def repack(folder, change, names=None):
    """用 change(像素) 的字节替换输出图，同时更新日志里的摘要。"""
    rows = [json.loads(x) for x in (folder / "attempts.jsonl").read_text().splitlines()]
    for row in rows:
        path = folder / f"{row['arm']}-{row['run']}.png"
        if names is None or path.stem in names:
            path.write_bytes(change(config.png_array(path.read_bytes())))
            row["output"] = sha256(path.read_bytes()).hexdigest()
    (folder / "attempts.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")


@pytest.mark.parametrize("encode", [
    lambda a: packed(zlib.compress(lines(a), 0)), lambda a: packed(zlib.compress(lines(a), 1)), lambda a: packed(zlib.compress(lines(a, 2), 9)),
    lambda a: packed(zlib.compress(lines(a), 6), 1, 2, 2, 700)], ids=["stored", "fast", "up-filter", "split"])
def test_other_compression_of_the_same_pixels_is_accepted(tmp_path, encode):
    """换压缩级别、滤波和分块都不影响汇总，原文件不变。严格导出入口照旧拒绝。"""
    folder, inputs, approved = made(tmp_path)
    plain = json.loads(anon.load_run(folder, inputs, approved, OPERATOR, BUDGET)["summary.json"])
    repack(folder, encode)
    before = snapshot(folder)
    files = anon.load_run(folder, inputs, approved, OPERATOR, BUDGET)
    assert snapshot(folder) == before and json.loads(files["summary.json"]) == plain and plain["comparable"]
    want = sha256(before["N-cold.png"]).hexdigest()
    assert want in files["attempts.csv"].decode()
    with pytest.raises(config.ConfigError, match="编码版本不同"):
        report.output(folder, {"evidence_ref": "N-cold.png", "output_sha256": want})


def test_identical_pixels_are_noticed_across_encodings(tmp_path):
    """两组像素相同、压缩流不同，仍须认出控制可能没有生效。"""
    folder, inputs, approved = made(tmp_path)
    same = config.png_array((folder / "N-cold.png").read_bytes())
    repack(folder, lambda _: packed(zlib.compress(lines(same), 1)), {"C-cold"})
    s = json.loads(anon.load_run(folder, inputs, approved, OPERATOR, BUDGET)["summary.json"])
    assert not s["comparable"] and any("完全相同" in x for x in s["refusals"])


RGB = np.random.default_rng(0).integers(0, 256, (512, 512, 3), np.uint8)
FLAT = lines(RGB)
DATA = zlib.compress(FLAT, 1)
IDAT = chunk(b"IDAT", DATA)


def header(*fields):
    return SIGN + chunk(b"IHDR", struct.pack(">IIBBBBB", *fields)) + IDAT + IEND


def preset():
    c = zlib.compressobj(zdict=b"FAKE-private")
    return c.compress(FLAT) + c.flush()


BAD = {
    "text": (SIGN + IHDR + chunk(b"tEXt", b"k\0FAKE-private") + IDAT + IEND, "附加块"),
    "exif": (SIGN + IHDR + IDAT + chunk(b"eXIf", b"FAKE") + IEND, "附加块"),
    "unknown": (SIGN + IHDR + chunk(b"prVt", b"FAKE") + IDAT + IEND, "附加块"),
    "palette": (SIGN + IHDR + chunk(b"PLTE", b"\0\0\0") + IDAT + IEND, "附加块"),
    "tail": (SIGN + IHDR + IDAT + IEND + b"FAKE", "尾随"),
    "long-tail": (SIGN + IHDR + IDAT + IEND + b"PK\3\4" + b"x" * 40, "尾随"),
    "second-png": (packed(DATA) + SIGN + IHDR + chunk(b"IDAT") + IEND, "尾随"),
    "second-end": (SIGN + IHDR + IDAT + IEND + IEND, "次序"),
    "after-end": (SIGN + IHDR + IDAT + IEND + chunk(b"IDAT", b"FAKE"), "次序"),
    "no-end": (SIGN + IHDR + IDAT, "次序"),
    "no-data": (SIGN + IHDR + IEND, "次序"),
    "late-header": (SIGN + IDAT + IHDR + IEND, "次序"),
    "two-headers": (SIGN + IHDR + IHDR + IDAT + IEND, "次序"),
    "end-with-data": (SIGN + IHDR + IDAT + chunk(b"IEND", b"FAKE"), "结束块"),
    "header-crc": (SIGN + IHDR[:-1] + bytes([IHDR[-1] ^ 1]) + IDAT + IEND, "校验和"),
    "data-crc": (SIGN + IHDR + chunk(b"IDAT", DATA, 0) + IEND, "校验和"),
    "end-crc": (SIGN + IHDR + IDAT + chunk(b"IEND", crc=0), "校验和"),
    "cut": (packed(DATA)[:-20], "不完整"),
    "huge-length": (SIGN + IHDR + b"\xff\xff\xff\xffIDAT" + DATA + IEND, "不完整"),
    "not-png": (b"\xff\xd8\xff\xe0" + DATA, "不是 PNG"),
    "size": (header(511, 512, 8, 2, 0, 0, 0), "尺寸或格式"),
    "giant": (header(2 ** 31 - 1, 2 ** 31 - 1, 8, 2, 0, 0, 0), "尺寸或格式"),
    "rgba": (header(512, 512, 8, 6, 0, 0, 0), "尺寸或格式"),
    "sixteen-bit": (header(512, 512, 16, 2, 0, 0, 0), "尺寸或格式"),
    "interlaced": (header(512, 512, 8, 2, 0, 0, 1), "尺寸或格式"),
    "stream-tail": (packed(DATA + b"FAKE-private"), "多余数据"),
    "two-streams": (packed(DATA + zlib.compress(b"FAKE")), "多余数据"),
    "empty-second-stream": (packed(DATA + zlib.compress(b"")), "多余数据"),
    "extra-row": (packed(zlib.compress(FLAT + b"FAKE", 1)), "多余数据"),
    "short": (packed(zlib.compress(FLAT[:-1], 1)), "不完整"),
    "unfinished": (packed(DATA[:-4]), "不完整"),
    "bomb": (packed(zlib.compress(bytes(64 << 20), 9)), "多余数据"),
    "adler": (packed(DATA[:-1] + bytes([DATA[-1] ^ 1])), "损坏"),
    "raw-deflate": (packed(DATA[2:-4]), "损坏"),
    "dictionary": (packed(preset()), "损坏"),
    "filter": (packed(zlib.compress(b"\5" + FLAT[1:], 1)), "滤波"),
    "oversized": (packed(DATA) + bytes(1 << 20), "过大"),
}


@pytest.mark.parametrize("name", BAD)
def test_malicious_png_refused(tmp_path, name, capsys):
    """日志摘要都与文件相符，只靠结构检查拦截。命令行也须拒绝，且不留下任何输出。"""
    raw, match = BAD[name]
    folder, inputs, approved = made(tmp_path)
    repack(folder, lambda _: raw, {"D-warm"})
    before = snapshot(folder)
    refused(folder, inputs, approved, match)
    args = ["--run", str(folder), "--inputs", str(inputs), "--digest", approved, "--operator", OPERATOR, "--budget", "CNY", "1", "10", "APP-12345"]
    assert anon.main([*args, "--to", str(tmp_path / "out")]) == 2 and not (tmp_path / "out").exists()
    assert snapshot(folder) == before and "FAKE" not in "".join(capsys.readouterr())


def test_output_path_and_digest_are_fixed(tmp_path):
    folder, _, _ = made(tmp_path)
    row = json.loads((folder / "attempts.jsonl").read_text().splitlines()[0])
    assert anon.read_output(folder, row) == (folder / "N-cold.png").read_bytes()
    outside = tmp_path / "N-cold.png"
    outside.write_bytes((folder / "N-cold.png").read_bytes())
    for change, match in (({"output": "0" * 64}, "摘要"), ({"arm": "../N"}, "路径"), ({"run": "../cold"}, "路径"), ({"run": "third"}, "路径")):
        with pytest.raises(config.ConfigError, match=match):
            anon.read_output(folder, {**row, **change})
    (folder / "N-cold.png").unlink()
    with pytest.raises(config.ConfigError, match="缺失"):
        anon.read_output(folder, row)
    try:
        (folder / "N-cold.png").symlink_to(outside)
    except OSError:
        return  # 本机不能建符号链接
    with pytest.raises(config.ConfigError, match="路径"):
        anon.read_output(folder, row)


@pytest.mark.skipif(not (A_GPU / "run.py").is_file(), reason="PR #54 尚未合入")
def test_same_input_rules_as_the_real_entry(tmp_path):
    """用 #54 的代码核对虚构输入包和记录格式。只调用 CPU 检查函数，不执行 main，也不碰主机绑定。"""
    from packages.A.GPU import analysis, run as entry
    folder, inputs, approved = made(tmp_path, common={"config": analysis.CONFIG_SHA})
    meta, images = analysis.inputs(inputs, approved)
    entry.authorize_input(meta, images)
    analysis.export(folder, images)
    assert json.loads(anon.load_run(folder, inputs, approved, OPERATOR, BUDGET)["summary.json"])["comparable"]
    demo = tmp_path / "demo"
    want = handoff.write_package(config.load_sample("house-demo-01-pad512"), demo)
    with pytest.raises(ValueError, match="unapproved sample"):  # 真实入口仍不放行自制样本
        entry.authorize_input(*analysis.inputs(demo, want))
