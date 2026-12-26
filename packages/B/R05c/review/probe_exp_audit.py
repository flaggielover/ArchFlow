"""核对 #54 的 exp_audit：登记是否对应现行 #56，改动过的模拟记录是否都被拒绝。只用 CPU。

用法：python -B probe_exp_audit.py <联测目录>
先在临时目录跑一次 #56 的模拟演练（自制样本，约半分钟），再逐个改动副本。不读取任何已有的实验目录。
只适用于固定提交，版本不符时退出码为 2。旧提交用历史探针，见 PR54-Review.md。
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from common import Report, target


def journal(folder):
    return folder / "journal.jsonl"


def edit(path, change):
    path.write_text(change(path.read_text("utf-8")), "utf-8", newline="\n")


def flip(folder):
    path = sorted((folder / "attempts").rglob("*.png"))[2]
    raw = bytearray(path.read_bytes())
    raw[-20] ^= 1
    path.write_bytes(raw)


def rechain(folder, change=lambda kind, body: None):
    """改动后重算整条日志链，看语义检查是否仍能拒绝。"""
    from packages.B.EXP import records
    rows = [json.loads(x) for x in journal(folder).read_text("utf-8").splitlines()]
    journal(folder).unlink()
    log = records.Journal(journal(folder))
    for row in rows:
        body = {k: v for k, v in row.items() if k not in ("seq", "at", "previous", "prev", "sha256", "hash", "kind", "digest")}
        change(row["kind"], body)
        log.add(row["kind"], **body)


def event(**new):
    def change(kind, body):
        if kind == "attempt":
            body["event"] = dict(body["event"], **new)
    return change


def noise(kind, body):
    if kind == "attempt" and body.get("detail"):
        body["detail"] = dict(body["detail"], noise_sha256=body["event"]["run_id"])


CASES = (  # 名称，改动，拒绝理由（None 为应接受）
    ("原样", lambda d: None, None),
    ("只重算日志链（对照）", rechain, None),
    ("图片改一字节", flip, "摘要不符"),
    ("缺一张图", lambda d: sorted((d / "attempts").rglob("*.png"))[0].unlink(), "输出文件缺失"),
    ("配置种子改动", lambda d: edit(d / "config.json", lambda s: s.replace("42", "41", 1)), "plan mismatch"),
    ("日志改标真实", lambda d: edit(journal(d), lambda s: s.replace('"simulation"', '"real"')), "被改动或缺行"),
    ("日志改标真实并重算链", lambda d: rechain(d, event(mode="real")), "only successful simulation allowed"),
    ("各次噪声不同并重算链", lambda d: rechain(d, noise), "unpaired"),
    ("截断尾行", lambda d: journal(d).write_bytes(journal(d).read_bytes()[:-30]), "incomplete session"))


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    root, r = target(sys.argv[1]), Report()
    from packages.A.GPU import exp_audit
    from packages.B.EXP import config
    source = config.HERE / "configs/abc-512-smoke.json"
    plan = config.make_plan(source, "mock")
    current = (plan.experiment_id, config.text_sha256(config.HERE / "report.py"), config.text_sha256(config.HERE / "handoff.py"))

    def audit(folder):
        try:
            return None, exp_audit.audit(folder)
        except (ValueError, OSError) as exc:
            return str(exc), None

    def command(folder):
        return subprocess.run([sys.executable, "-X", "utf8", "-B", "-m", "packages.A.GPU.exp_audit", str(folder)], cwd=root, capture_output=True).returncode

    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        (temp / "sim").mkdir()
        subprocess.run([sys.executable, "-X", "utf8", "-B", "-m", "packages.B.EXP.runner", "run", "--config", str(source), "--out", str(temp / "sim"),
                        "--operator", "OP-001", "--confirm", plan.experiment_id], cwd=root, check=True, stdout=subprocess.DEVNULL)
        made = next(p.parent for p in (temp / "sim").rglob("journal.jsonl"))
        print("一、登记")
        r.check("计划编号与两个代码摘要已登记", current in exp_audit.REVIEWED, f"{current[0]} {current[1][:12]} {current[2][:12]}")
        registered = exp_audit.REVIEWED
        exp_audit.REVIEWED = registered - {current}
        r.check("去掉这条登记就拒绝", (why := audit(made)[0]) == "unreviewed EXP revision", why)
        exp_audit.REVIEWED = registered
        print("二、模拟记录")
        for n, (name, change, reason) in enumerate(CASES):
            folder = temp / str(n)
            shutil.copytree(made, folder)
            change(folder)
            why, result = audit(folder)
            if reason:
                r.check(f"{name}：拒绝", why is not None and reason in why, why)
            else:
                r.check(f"{name}：接受，并标为模拟、不可比较、未授权显卡", why is None and result["verified_outputs"] == 6
                        and (result["simulation"], result["comparable"], result["gpu_authorized"]) == (True, False, False), why or "")
        r.check("命令行退出码：原样为 0，改图为 2", (command(temp / "0"), command(temp / "2")) == (0, 2))
    return r.code()


if __name__ == "__main__":
    sys.exit(main())
