"""Windows 独立验收，使用仓库外新目录，不接受已有数据库。"""
import argparse
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
from urllib.request import urlopen

from PIL import Image


def available():
    with socket.socket() as client:
        client.settimeout(0.5)
        return client.connect_ex(("127.0.0.1", 8789)) == 0


def check(folder, phase):
    log = folder / (phase + ".txt")
    if available():
        raise RuntimeError("8789 已占用，请勿连接其他实例")
    with log.open("wb") as output:
        server = subprocess.Popen(
            [sys.executable, "-B", "-m", "packages.A.R16b.demo",
             "--workbench", str(folder / "data")],
            stdout=output, stderr=output,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        try:
            for _ in range(150):
                if available() or server.poll() is not None:
                    break
                time.sleep(.2)
            if server.poll() is not None or not available():
                raise RuntimeError("测试服务未就绪")
            with urlopen("http://127.0.0.1:8789/api/projects", timeout=5) as response:
                if response.status != 200:
                    raise RuntimeError("项目接口不可用")
            subprocess.run(["node", "packages/A/R16b/workbench.mjs", phase,
                            str(Path(sys.prefix).parent), str(folder)],
                           timeout=50, check=True)
        finally:
            if server.poll() is None:
                server.send_signal(signal.CTRL_BREAK_EVENT)
                server.wait(timeout=10)
    raw = log.read_bytes()
    if (available() or b"Application shutdown complete" not in raw
            or b"Traceback" in raw or b"Exception in callback" in raw):
        raise RuntimeError("退出异常，请检查对应阶段日志")


def main():
    if sys.platform != "win32":
        raise SystemExit("此脚本只验证 Windows 控制台退出")
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--rounds", type=int, choices=range(1, 11), default=5)
    args = parser.parse_args()
    root = args.output.resolve()
    if root.is_relative_to(Path(__file__).resolve().parents[3]) or str(root).startswith("\\\\"):
        parser.error("请选择仓库外的本机新目录")
    root.mkdir()
    for i in range(args.rounds):
        folder = root / str(i + 1)
        folder.mkdir()
        Image.new("RGB", (120, 80), "#317369").save(folder / "test.png")
        for phase in ("create", "restart"):
            check(folder, phase)
        print(f"通过第 {i + 1} 轮", flush=True)


if __name__ == "__main__":
    main()
