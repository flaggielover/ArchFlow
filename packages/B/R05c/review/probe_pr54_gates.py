"""PR #54 门禁与失败路径的反例。只用 CPU、合成夹具和临时目录，不联网，不需要权重。

用法：python -B probe_pr54_gates.py <PR #54 检出目录> <PR #53 的 inputs/house-demo-01-pad512>
夹具改名为 AF-H02 只为测试门禁，不是住宅样例。末尾标“缺口”的行是现状，不代表预期行为。
"""
import argparse, ast, contextlib, io, json, os, shutil, signal, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
import numpy as np
from PIL import Image
from packages.A.GPU import analysis as qa, preflight, restore_check as rc, run, weights

T = Path(tempfile.mkdtemp())
DEVICE = "NVIDIA GeForce RTX 4090 D, x, 1, 24564, 10, 24000, 0"
PACKAGES = [{"name": "torch", "version": "2.6.0+cu124"}]


def outcome(f, *a, **k):
    try:
        return "接受", f(*a, **k)
    except Exception as x:
        return f"拒绝 {type(x).__name__}: {x}", None


def show(name, result):
    print(f"  {name}：{result}")


# ---- 子进程替身，spawn 时重新导入本文件 ----
def row(arm, r, **k):
    return dict(arm=arm, run=r, status="ok", **k)

def hang(arm, a, c): time.sleep(600)
def stubborn(arm, a, c): signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(600)
def crash_warm(arm, a, c): run.append(a.output, row(arm, "cold")); os.kill(os.getpid(), signal.SIGSEGV)
def torn(arm, a, c):
    run.append(a.output, row(arm, "cold"))
    with (a.output / "attempts.jsonl").open("a") as f: f.write('{"arm": "N", "ru')
    os._exit(9)
def hang_after_success(arm, a, c):
    run.append(a.output, row(arm, "cold")); run.append(a.output, row(arm, "warm"))
    if arm == "D": time.sleep(600)


def dispatch(worker, seconds=4, gate=False):
    out = Path(tempfile.mkdtemp(dir=T)); a = argparse.Namespace(stop_epoch=time.time() + 20 + seconds, output=out)
    old = run.worker, run.reserve
    run.worker = worker
    if not gate: run.reserve = lambda *x: None
    qa.counts(out); t = time.time()
    try:
        try: run.dispatch(a, {})
        finally: qa.counts(out)
        end = "正常返回"
    except Exception as x: end = f"{type(x).__name__}: {x}"
    run.worker, run.reserve = old
    log = out / "attempts.jsonl"
    last = log.read_text().splitlines()[-1] if log.exists() else "无"
    c = json.loads((out / "counts.json").read_text())
    return f"{time.time() - t:.0f} 秒，{end[:60]}；计划 {c['planned']} 未开始 {c['not_started']} 尝试 {c['attempts']} 成功 {c['ok']}；末行 {last[:130]}"


# ---- 输入包 ----
def package(source, flip=False, **change):
    d = Path(tempfile.mkdtemp(dir=T)); z = np.array(Image.open(source / "depth.png")); m = np.array(Image.open(source / "mask.png"))
    if flip: z = np.where(m > 0, 256 - z.astype(int), 0).clip(0, 255).astype("uint8")
    Image.fromarray(z).save(d / "depth.png")
    for a, b in (("normalized", "input"), ("canny", "canny"), ("mask", "mask")): shutil.copy(source / f"{a}.png", d / f"{b}.png")
    ys, xs = np.nonzero(m); v = z[ys, xs]; hi, lo = v.argmax(), v.argmin()
    pins = [[int(ys[i]), int(xs[i]), int(v[i])] for i in (hi, lo)]
    meta = dict(sample="AF-H02", rights_ref="owner-20261226-one-instance-technical", scope="technical-only", resolution=512,
                use_until="2099-01-01T00:00:00+00:00", depth_source="same-camera CPU projection, axial mm", near=10, far=20, canny=[100, 200],
                valid_pixels=int((m > 0).sum()), depth_map="inverse near-white, invalid black", depth_pins=pins,
                files={k: qa.sha((d / f"{k}.png").read_bytes()) for k in qa.NAMES})
    meta.update(change); meta = {k: v for k, v in meta.items() if v is not None}
    (d / "input.json").write_text(json.dumps(meta))
    return d, qa.sha((d / "input.json").read_bytes())


def main(pkg, real_device=False, packages=PACKAGES, report=None, **change):
    """跑 run.main 到调度前一步。返回是否走到调度。"""
    d, digest = pkg; w = Path(tempfile.mkdtemp(dir=T)); reached = []
    body = dict(status="probe_ok", time=time.time() - 60, mounted=True, os="Ubuntu 22.04", python="3.11.9", gpu_pids="", gpu=DEVICE,
                listeners="x", processes="x", https={"huggingface.co": None}, packages=PACKAGES, idle=[0] * 5,
                cuda=dict(runtime="12.4", name="NVIDIA GeForce RTX 4090 D"), environment="e")
    body.update(report or {}); (w / "r.json").write_text(json.dumps(body))
    a = argparse.Namespace(**{**dict(stop_epoch=int(time.time()) + 3600, inputs=d, digest=digest, revision="1b57f3e97549025e848c371f182d136788e0ebc8",
                                     report=w / "r.json", models=w, phase="smoke", smoke=None, output=w / "out"), **change})
    saved = preflight.device, preflight.cmd, preflight.package_list, weights.verify, run.dispatch, qa.export, os.umask(0o077)
    preflight.package_list, weights.verify = (lambda: packages), (lambda f: [{}])
    if not real_device: preflight.device, preflight.cmd = (lambda: DEVICE), (lambda *x: "")
    run.dispatch, qa.export = (lambda *x: reached.append(1)), (lambda *x: None)
    try: end = outcome(run.main, a)[0]
    finally: preflight.device, preflight.cmd, preflight.package_list, weights.verify, run.dispatch, qa.export = saved[:6]; os.umask(saved[6])
    return f"{'走到调度' if reached else '未调度'}，{end}，输出目录{'已建' if (w / 'out').exists() else '未建'}"


def restores():
    def case(name, change, digest=None):
        d = Path(tempfile.mkdtemp(dir=T)); s = d / "server"; (s / "sub").mkdir(parents=True)
        (s / "a.json").write_text('{"n":1}'); (s / "attempts.jsonl").write_text('{"n":1}\n'); Image.new("L", (3, 2)).save(s / "sub/x.png")
        if name.startswith("源端日志"): (s / "attempts.jsonl").write_text('{"n":1}\n{"n"')
        base = d / "base.json"; pin = rc.snapshot(s, base); b = d / "backup"; shutil.copytree(s, b); change(b, base)
        end, n = outcome(rc.restore, b, d / "new", d / "rec.json", base, pin)
        show(name, f"{end}{f'，{n} 件' if n else ''}；新目录{'已建' if (d / 'new').exists() else '未建'}")
    case("完整备份", lambda b, m: None)
    case("缺一件", lambda b, m: (b / "a.json").unlink())
    case("等长篡改", lambda b, m: (b / "a.json").write_text('{"n":2}'))
    case("多一件", lambda b, m: (b / "extra").write_text("x"))
    case("改名", lambda b, m: (b / "a.json").rename(b / "b.json"))
    case("截断日志", lambda b, m: (b / "attempts.jsonl").write_text(""))
    case("子目录缺件", lambda b, m: (b / "sub/x.png").unlink())
    case("换成符号链接", lambda b, m: ((b / "a.json").rename(b.parent / "o"), (b / "a.json").symlink_to(b.parent / "o")))
    def forge(b, m): (b / "a.json").unlink(); m.unlink(); rc.snapshot(b, m)
    case("缺件并重做清单", forge)
    case("源端日志本就截断（缺口）", lambda b, m: None)


if __name__ == "__main__":
    S = Path(sys.argv[2])
    print("一、备份"); restores()
    print("二、授权门禁（合成夹具）"); good = package(S)
    show("字段齐全的改名夹具（缺口：代码不认内容）", main(good))
    show("无 rights_ref", main(package(S, rights_ref=None)))
    show("rights_ref 写错", main(package(S, rights_ref="owner")))
    show("其他样本名", main(package(S, sample="house-demo-01-pad512")))
    show("过期", main(package(S, use_until="2020-01-01T00:00:00+00:00")))
    show("有效期无时区", main(package(S, use_until="2099-01-01T00:00:00")))
    show("清单摘要不符", main((good[0], "0" * 64)))
    extra = package(S); (extra[0] / "note.txt").write_text("x"); show("目录多一个文件", main(extra))
    d, _ = good; pins = json.loads((d / "input.json").read_text())["depth_pins"]
    show("深度颠倒，沿用正确校验点", main(package(S, flip=True, depth_pins=pins)))
    show("深度颠倒，校验点取自颠倒图（缺口）", main(package(S, flip=True)))
    print("三、环境与真机隔离")
    show("本机无 GPU，伪造回执", main(good, real_device=True))
    show("包版本变了", main(good, packages=[]))
    show("回执过期", main(good, report=dict(time=time.time() - 1801)))
    odd = [{"name": "transformers", "version": "0.0.1"}]
    show("回执与当前一致，但与 linux.lock 不符（缺口）", main(good, packages=odd, report=dict(packages=odd)))
    show("提交号写成 40 个 0（缺口：不核对）", main(good, revision="0" * 40))
    src = Path(sys.argv[1]) / "packages/A/GPU"; uses = {}
    for p in src.glob("*.py"):
        for n in ast.walk(ast.parse(p.read_text())):
            for m in [x.name for x in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) else []:
                if m.split(".")[0] in ("subprocess", "socket", "urllib", "requests", "http", "paramiko", "huggingface_hub", "pickle"): uses.setdefault(p.name, set()).add(m)
    show("网络与子进程导入", uses); show("CI 工作流", [str(p) for p in Path(sys.argv[1]).glob(".github/workflows/*")] or "无")
    print("四、超时与失败分母")
    show("挂死", dispatch(hang)); show("挂死且不理会 SIGTERM", dispatch(stubborn)); show("第二次段错误", dispatch(crash_warm))
    show("调度前预算已不足", dispatch(hang, gate=True))
    show("日志写到一半被杀（缺口）", dispatch(torn)); show("全部成功后退出时挂死（缺口）", dispatch(hang_after_success))
    print("五、记录校验")
    from packages.A.GPU.test_gpu import synthetic
    def rec(name, **k): r = synthetic(); r[2].update(k); show(name, outcome(qa.validate, r)[0])
    r = synthetic(); show("原样", outcome(qa.validate, r)[0])
    r = synthetic(); r[2].pop("synthetic"); show("缺 synthetic 标志", outcome(qa.validate, r)[0])
    rec("synthetic 为真", synthetic=True); rec("噪声不同", noise="x"); rec("只有第一次输出与别组相同", output=synthetic()[0]["output"])
    rec("一组注意力实现或 TF32 不同（缺口）", attention=["other"], tf32=True); rec("一组提交号不同（缺口）", commit="other")
    shutil.rmtree(T)
