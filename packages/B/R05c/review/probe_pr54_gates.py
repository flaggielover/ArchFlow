"""PR #54 的备份、入口门禁、超时与失败分母反例。只用 CPU、自造夹具和临时目录，不联网，不需要权重。

用法：python -B probe_pr54_gates.py <联测目录>
只适用于固定提交，版本不符时退出码为 2。旧提交用历史探针，见 PR54-Review.md。

夹具用仓库里的自制场景，改名为 AF-H02 只为走到相应检查，不是住宅样例。
- 主机公钥是编造的字节串，不读取本机的公钥文件，也不查询本机显卡。
- 现行入口把获准清单和主机绑在一起，自造夹具必然被拒，这一条单独核对。要查它之后的门禁，只能在本进程内替换绑定检查，
  调度也换成空函数。替换不写入文件，不说明绑定可以绕过。
"""
import argparse
import ast
import contextlib
import json
import os
import shutil
import signal
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

from common import SAMPLE, Report, target

ROOT = target(sys.argv[1] if len(sys.argv) > 1 else ".")
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from packages.A.GPU import analysis as qa, preflight, restore_check, run, weights  # noqa: E402

SOURCE = ROOT / "packages/B/EXP/inputs" / SAMPLE
DEVICE = "NVIDIA GeForce RTX 4090 D, x, 1, 24564, 10, 24000, 0"
HOST_KEY = "/etc/ssh/ssh_host_ed25519_key.pub"
TEMP = Path(tempfile.gettempdir())  # 子进程导入本文件时不建目录，main 里再换成专用目录


def refusal(call, *args):
    try:
        call(*args)
    except Exception as exc:  # 反例只看是否拒绝以及理由
        return f"{type(exc).__name__}: {exc}"
    return None


# ---- 一、备份 ----

def backup(change, damaged=False):
    """返回（拒绝理由，是否建了恢复目录）。"""
    folder = Path(tempfile.mkdtemp(dir=TEMP))
    source, base, copy = folder / "server", folder / "base.json", folder / "backup"
    (source / "sub").mkdir(parents=True)
    (source / "a.json").write_text('{"n":1}')
    (source / "attempts.jsonl").write_text('{"n":1}\n' + ('{"n"' if damaged else ""))
    Image.new("L", (3, 2)).save(source / "sub/x.png")
    pin = restore_check.snapshot(source, base)
    shutil.copytree(source, copy)
    change(copy, base)
    return refusal(restore_check.restore, copy, folder / "new", folder / "record.json", base, pin), (folder / "new").exists()


def link(b, _):
    (b / "a.json").rename(b.parent / "o")
    (b / "a.json").symlink_to(b.parent / "o")


def forge(b, base):
    (b / "a.json").unlink()
    base.unlink()
    restore_check.snapshot(b, base)


def backups(r):
    r.check("完整备份通过", backup(lambda b, m: None) == (None, True))
    for name, change, reason in (
            ("缺一件", lambda b, m: (b / "a.json").unlink(), "source differs"), ("等长篡改", lambda b, m: (b / "a.json").write_text('{"n":2}'), "source differs"),
            ("多一件", lambda b, m: (b / "extra").write_text("x"), "source differs"), ("改名", lambda b, m: (b / "a.json").rename(b / "b.json"), "source differs"),
            ("截断日志", lambda b, m: (b / "attempts.jsonl").write_text(""), "source differs"), ("子目录缺件", lambda b, m: (b / "sub/x.png").unlink(), "source differs"),
            ("换成符号链接", link, "link"), ("缺件并重做清单", forge, "untrusted baseline")):
        try:
            why, made = backup(change)
        except OSError:
            print(f"  跳过 {name}：本机不能建符号链接")
            continue
        r.check(f"{name}：拒绝且不建恢复目录", why is not None and reason in why and not made, why)
    why, made = backup(lambda b, m: None, damaged=True)
    r.check("源端日志本就残缺：恢复出原字节，但不予验收", why is not None and "byte recovery verified" in why and made, why)


# ---- 二、入口 ----

def package(flip=False, **change):
    """自造输入包。校验点的毫米深度由灰度按倒数公式反算。返回（目录，清单摘要）。"""
    folder = Path(tempfile.mkdtemp(dir=TEMP))
    depth_meta = json.loads((SOURCE / "sample.json").read_text("utf-8"))["control_params"]["depth"]["depth"]
    near, far = depth_meta["near"], depth_meta["far"]
    z, mask = np.array(Image.open(SOURCE / "depth.png")), np.array(Image.open(SOURCE / "mask.png"))
    if flip:
        z = np.where(mask > 0, 256 - z.astype(int), 0).clip(0, 255).astype("uint8")
    Image.fromarray(z).save(folder / "depth.png")
    for old, new in (("normalized", "input"), ("canny", "canny"), ("mask", "mask")):
        shutil.copy(SOURCE / f"{old}.png", folder / f"{new}.png")
    ys, xs = np.nonzero(mask)
    values = z[ys, xs]
    pins = []
    for i in (values.argmax(), values.argmin()):
        v = int(values[i])
        pins.append([int(ys[i]), int(xs[i]), v, min(far, max(near, 1 / (v / 255 * (1 / near - 1 / far) + 1 / far)))])
    meta = dict(sample="AF-H02", rights_ref="owner-20261226-one-instance-technical", scope="technical-only", resolution=512,
                use_until="2099-01-01T00:00:00+00:00", depth_source="same-camera CPU projection, axial mm", near=near, far=far, canny=[100, 200],
                valid_pixels=int((mask > 0).sum()), depth_map="inverse near-white, invalid black", depth_pins=pins,
                files={k: qa.sha((folder / f"{k}.png").read_bytes()) for k in qa.NAMES})
    meta = {k: v for k, v in {**meta, **change}.items() if v is not None}
    (folder / "input.json").write_text(json.dumps(meta), "utf-8")
    return folder, qa.sha((folder / "input.json").read_bytes())


def locked():
    """linux.lock 对应的完整包清单。"""
    from urllib.parse import unquote
    out = []
    for line in (qa.HERE / "linux.lock").read_text("utf-8").splitlines():
        name, _, url = line.partition(" @ ")
        name, version = (name, unquote(url.rsplit("/", 1)[1]).split("-")[1]) if url else line.split()[0].split("==")
        out.append({"name": name, "version": version})
    return out


class FakeKey:
    def is_symlink(self): return False
    def is_file(self): return True
    def stat(self): return SimpleNamespace(st_uid=0)
    def read_bytes(self): return b"ssh-ed25519 FAKE-not-a-key fixture"


@contextlib.contextmanager
def swapped(*changes):
    old = [(owner, name, getattr(owner, name)) for owner, name, _ in changes]
    for owner, name, value in changes:
        setattr(owner, name, value)
    try:
        yield
    finally:
        for owner, name, value in old:
            setattr(owner, name, value)


def enter(pkg, bound=False, device=DEVICE, installed=None, report=None, age=60, verify_s=0, prepare_s=0, **change):
    """跑 run.main，停在调度处。verify_s、prepare_s 是权重核验和写目录假装花掉的秒数。返回（是否调度，拒绝理由，是否建了输出目录）。"""
    work, reached, late, packages = Path(tempfile.mkdtemp(dir=TEMP)), [], [0], locked()
    body = dict(status="probe_ok", time=time.time() - age, mounted=True, os="Ubuntu 22.04", python="3.11.9", gpu_pids="", gpu=DEVICE, listeners="x",
                processes="x", https={}, packages=packages, idle=[0] * 5, cuda=dict(runtime="12.4", name="NVIDIA GeForce RTX 4090 D"), environment="e")
    (work / "r.json").write_text(json.dumps({**body, **(report or {})}), "utf-8")
    args = argparse.Namespace(**{**dict(stop_epoch=int(time.time()) + 7200, inputs=pkg[0], digest=pkg[1], revision="1" * 40, report=work / "r.json",
                                        models=work, phase="smoke", smoke=None, output=work / "out"), **change})
    counts = qa.counts

    def verify(_):
        late[0] += verify_s
        return [{}]

    def count(folder):
        late[0] += prepare_s
        return counts(folder)
    patches = [(run, "Path", lambda p: FakeKey() if str(p) == HOST_KEY else Path(p)), (run, "dispatch", lambda *_: reached.append(1)),
               (run, "time", SimpleNamespace(time=lambda: time.time() + late[0])), (qa, "export", lambda *_: None), (qa, "counts", count),
               (weights, "verify", verify), (preflight, "package_list", lambda: packages if installed is None else installed),
               (preflight, "device", lambda: device), (preflight, "cmd", lambda *_: "")]
    if not bound:
        patches.append((run, "check_binding", lambda *_: None))
    mask = os.umask(0o077)
    try:
        with swapped(*patches):
            why = refusal(run.main, args)
    finally:
        os.umask(mask)
    return bool(reached), why, (work / "out").exists()


def entrance(r):
    good = package()

    def refused(name, reason, pkg=good, made=False, **options):
        reached, why, out = enter(pkg, **options)
        r.check(f"{name}：拒绝，{'不调度' if made else '不建输出目录'}", not reached and why is not None and reason in why and out is made, why)

    print("二、授权")
    refused("字段齐全的自造夹具", "unapproved manifest or host", bound=True)
    r.check("只替换绑定检查时能走到调度（对照，证明下列拒绝各有其因）", enter(good) == (True, None, True))
    refused("无 rights_ref", "unapproved sample", package(rights_ref=None))
    refused("rights_ref 写错", "unapproved sample", package(rights_ref="owner"))
    refused("自制样本名", "scope", package(sample=SAMPLE))
    refused("过期", "expired", package(use_until="2020-01-01T00:00:00+00:00"))
    refused("有效期无时区", "TypeError", package(use_until="2099-01-01T00:00:00"))
    refused("清单摘要不符", "input manifest", (good[0], "0" * 64))
    extra = package()
    (extra[0] / "note.txt").write_text("x")
    refused("目录多一个文件", "input set", extra)
    right = json.loads((good[0] / "input.json").read_text("utf-8"))["depth_pins"]
    refused("深度颠倒，校验点正确", "depth polarity", package(flip=True, depth_pins=right))
    swap = [[*a[:3], b[3]] for a, b in zip(right, right[::-1])]
    refused("校验点近远写反", "axial range", package(depth_pins=swap))
    r.check("已知局限：深度图颠倒且校验点按颠倒图反算时，绑定之后的检查发现不了，要靠获准清单摘要", enter(package(flip=True))[0])

    print("三、环境与回执时效")
    refused("读不到显卡", "device changed", device=None)
    refused("当前包清单与回执不同", "runtime changed", installed=[])
    odd = [dict(p, version="0.0.1") if p["name"] == "transformers" else p for p in locked()]
    refused("回执与当前一致，但与 linux.lock 不符", "package outside lock", installed=odd, report={"packages": odd})
    refused("提交号为 40 个 0", "revision", revision="0" * 40)
    refused("启动时回执已过期", "preflight", age=1801)
    refused("权重核验期间回执过期", "preflight", age=200, verify_s=1700)
    refused("建好目录后、调度前回执过期", "preflight", made=True, age=200, prepare_s=1700)
    refused("离线回执的模型摘要不符", "installed models changed", report={"model_transport": "offline-installed", "local_assets": {"sha256": "0" * 64}})
    r.check("离线回执的模型摘要相符时能走到调度",
            enter(good, report={"model_transport": "offline-installed", "local_assets": {"sha256": run.fingerprint([{}])}}) == (True, None, True))
    refused("正式批次没有冒烟记录", "smoke missing", phase="paired")
    uses = {}
    for path in (ROOT / "packages/A/GPU").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            names = [x.name for x in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            for name in names:
                if name.split(".")[0] in ("subprocess", "socket", "requests", "http", "paramiko", "huggingface_hub", "pickle") or name == "urllib.request":
                    uses.setdefault(name, set()).add(path.name)
    r.check("联网模块只出现在五个下载脚本里，外部命令只出现在 preflight.py", uses == {
        "urllib.request": {"weights.py", "staging.py", "cdn_transfer.py", "official_object.py", "wheel_ranges.py"},
        "subprocess": {"preflight.py"}}, {k: sorted(v) for k, v in uses.items()})


# ---- 四、超时与失败分母。子进程替身，spawn 时重新导入本文件 ----

def row(arm, name):
    now = time.time()
    return dict(arm=arm, run=name, status="ok", start=now, end=now)


def hang(arm, a, c):
    time.sleep(600)


def stubborn(arm, a, c):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    time.sleep(600)


def crash_warm(arm, a, c):
    run.append(a.output, row(arm, "cold"))
    os._exit(139)


def torn(arm, a, c):
    run.append(a.output, row(arm, "cold"))
    with (a.output / "attempts.jsonl").open("a") as f:
        f.write('{"arm": "N", "ru')
    os._exit(9)


def hang_after_success(arm, a, c):
    run.append(a.output, row(arm, "cold"))
    run.append(a.output, row(arm, "warm"))
    if arm == "D":
        time.sleep(600)


def dispatch(worker, seconds=4, gate=False):
    """seconds 是留给三个臂的总秒数。返回（异常，计数，末行，failure.json）。"""
    out = Path(tempfile.mkdtemp(dir=TEMP))
    args = argparse.Namespace(stop_epoch=time.time() + 20 + seconds, output=out)
    with swapped((run, "worker", worker), *([] if gate else [(run, "reserve", lambda *_: None)])):
        qa.counts(out)
        why = refusal(run.dispatch, args, {})
        qa.counts(out)
    log = out / "attempts.jsonl"
    count = json.loads((out / "counts.json").read_text())
    failure = json.loads((out / "failure.json").read_text()) if (out / "failure.json").exists() else {}
    return why, (count["planned"], count["not_started"], count["attempts"], count["ok"]), log.read_text().splitlines()[-1] if log.exists() else "", failure.get("failure")


def denominators(r):
    print("四、超时与失败分母（计划，未开始，尝试，成功）")
    for name, worker, options, want, last, failure in (
            ("挂死", hang, {}, (6, 5, 1, 0), '"stop_reason": "timeout"', None),
            ("挂死且不理会终止信号", stubborn, {}, (6, 5, 1, 0), '"stop_reason": "timeout"', None),
            ("第二次异常退出", crash_warm, {"seconds": 60}, (6, 4, 2, 1), '"stop_reason": "exit"', None),
            ("调度前预算已不足", hang, {"gate": True}, (6, 6, 0, 0), "", None),
            ("日志写到一半被杀，未开始数记为未知", torn, {"seconds": 60}, (6, None, 1, 1), '{"arm": "N", "ru', "truncated_log"),
            ("全部成功后退出时挂死", hang_after_success, {"seconds": 25}, (6, 0, 6, 6), '"warm"', "worker_exit")):
        why, count, tail, noted = dispatch(worker, **options)
        r.check(name, why is not None and count == want and last in tail and noted == failure, f"{count} {noted or ''}")


def records(r):
    print("五、记录校验")
    from packages.A.GPU.test_gpu import synthetic
    r.check("原样接受", refusal(qa.validate, synthetic()) is None)
    for name, change, reason in (
            ("缺 synthetic 标志", lambda x: x.pop("synthetic"), "synthetic"), ("synthetic 为真", lambda x: x.update(synthetic=True), "synthetic"),
            ("噪声不同", lambda x: x.update(noise="x"), "unpaired"), ("只有第一次输出与别组相同", lambda x: x.update(output=synthetic()[0]["output"]), "identical arms"),
            ("注意力实现不同", lambda x: x.update(attention=["other"]), "unpaired attention"), ("TF32 不同", lambda x: x.update(tf32=True), "unpaired tf32"),
            ("提交号不同", lambda x: x.update(commit="other"), "unpaired commit")):
        rows = synthetic()
        change(rows[2])
        why = refusal(qa.validate, rows)
        r.check(f"{name}：拒绝", why is not None and reason in why, why)


def main():
    global TEMP
    r = Report()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        TEMP = Path(temp)
        print("一、备份")
        backups(r)
        entrance(r)
        denominators(r)
        records(r)
    return r.code()


if __name__ == "__main__":
    sys.exit(main())
