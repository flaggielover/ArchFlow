"""三个对接探针共用：固定被查代码的版本，禁止联网和使用显卡，只放行仓库里的自制夹具。"""
import hashlib
import json
import os
import socket
import sys
from pathlib import Path

SAMPLE = "house-demo-01-pad512"
SOURCES = "#54 200febc、#56 582d8fc、#57 12cffbe、#50 d06fe53"
for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(errors="replace")  # 控制台编码不支持中文时不因打印而中断
OLD = "旧提交请改用历史探针，见 PR54-Review.md 的“历史提交”一节"


def digest(path):
    """按 LF 计算，Windows 检出的 CRLF 不影响结果。"""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def offline():
    """在导入 torch 之前调用。-1 使 CUDA 看不到任何设备。"""
    os.environ.update(CUDA_VISIBLE_DEVICES="-1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")

    def refuse(*_, **__):
        raise AssertionError("探针不应联网")
    socket.socket.connect = socket.create_connection = socket.getaddrinfo = refuse


def target(argument):
    """核对联测目录。返回目录，并放进导入路径。任何一个文件不是固定版本就退出，退出码为 2。"""
    root = Path(argument).resolve()
    pins = json.loads(Path(__file__).with_name("pins.json").read_text("utf-8"))
    wrong = [name for name, want in pins.items() if not (root / name).is_file() or digest(root / name) != want]
    if wrong:
        print(f"联测目录与固定版本不符（{SOURCES}），共 {len(wrong)} 个文件：{'、'.join(wrong[:5])}\n{OLD}", file=sys.stderr)
        sys.exit(2)
    offline()
    sys.path.insert(0, str(root))
    return root


class Report:
    """逐项打印“符合”或“不符”。最后用 code() 作退出码。"""

    def __init__(self):
        self.good = self.bad = 0

    def check(self, name, ok, note=""):
        self.good, self.bad = self.good + bool(ok), self.bad + (not ok)
        print(f"  {'符合' if ok else '不符'} {name}{f'：{note}' if note != '' else ''}", flush=True)

    def code(self):
        print(f"合计：{self.good} 项符合，{self.bad} 项不符")
        return 1 if self.bad else 0
