"""诊断：本机 CPU 能不能跑 FP16 卷积。每种组合各起一个子进程，原生崩溃不会带走父进程。

用法：python -B probe_cpu_precision.py
输入是随机张量，不读模型，不联网，不用显卡。退出码：0 两种精度都能跑，3 只有 FP16 失败，1 FP32 也失败。
本结果只说明这台机器的 CPU 运算库，与真机 FP16 推理无关。
"""
import platform
import re
import subprocess
import sys

from common import offline

CASES = [(p, m) for p in ("float16", "float32") for m in ("on", "off")]


def child(precision, mkldnn):
    offline()
    import torch
    torch.set_num_threads(1)
    torch.manual_seed(0)
    with torch.backends.mkldnn.flags(enabled=mkldnn == "on"), torch.inference_mode():
        for name, args in (("3x3", (4, 16, 3, 1, 1)), ("步长 2", (16, 32, 3, 2, 1)), ("1x1", (32, 32, 1))):
            print("  开始", name, flush=True)  # 先打印再计算，崩溃时能看出停在哪一步
            layer = torch.nn.Conv2d(*args).to(getattr(torch, precision))
            out = layer(torch.randn(2, args[0], 64, 64, dtype=layer.weight.dtype))
            assert out.dtype is layer.weight.dtype and torch.isfinite(out).all()


def outcome(code):
    """子进程自己只会返回 0 或 1，其余都是被系统终止。"""
    return "正常" if code == 0 else "Python 异常" if code == 1 else f"原生崩溃，退出码 {code}（0x{code & 0xFFFFFFFF:08X}）"


def without_folders(line):
    """调用栈只留文件名，不带出本机目录和用户名。"""
    return re.sub(r'"[^"]*[\\/]([^"\\/]+)"', r'"\1"', line)


def main():
    import torch
    print(platform.platform(), platform.machine(), "Python", platform.python_version(), "torch", torch.__version__,
          "指令集", torch.backends.cpu.get_cpu_capability(), "MKLDNN", torch.backends.mkldnn.is_available())
    codes = {}
    for case in CASES:
        done = subprocess.run([sys.executable, "-X", "faulthandler", "-X", "utf8", "-B", __file__, *case], capture_output=True, text=True, encoding="utf-8", errors="replace")
        codes[case] = done.returncode
        steps = [line.strip() for line in done.stdout.splitlines()]
        print(f"{case[0]} MKLDNN {case[1]}：{outcome(done.returncode)}{'' if done.returncode == 0 else f'，停在 {steps[-1:]}'}")
        if done.returncode:
            print("\n".join("    " + without_folders(line) for line in done.stderr.splitlines()[:8]))
    if any(codes[c] for c in CASES if c[0] == "float32"):
        return 1
    return 3 if any(codes.values()) else 0


if __name__ == "__main__":
    sys.exit(child(*sys.argv[1:]) if len(sys.argv) > 1 else main())
