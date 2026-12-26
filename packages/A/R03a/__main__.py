"""读取负责人已批准的本地 PNG。当前工作目录和文件路径不写入报告。"""
import argparse
import json
from pathlib import Path
import sys

from .recognize import recognize, recognize_grid


def read_image(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("需要本地文件")
    with path.open("rb") as source:
        raw = source.read(16 * 1024**2 + 1)
    if len(raw) > 16 * 1024**2:
        raise ValueError("文件过大")
    return raw


def main(argv=None):
    parser = argparse.ArgumentParser(description="识读已授权的单张正投影图，或已分区的四幅拼版")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--single-view", action="store_true", help="已核实单幅，未确认时只量测并弃判")
    mode.add_argument("--grid", action="store_true", help="按行优先提供四个独立分区")
    parser.add_argument("images", type=Path, nargs="+")
    args = parser.parse_args(argv)
    if len(args.images) != (4 if args.grid else 1):
        parser.error("单图需一个路径，拼版需四个路径")
    try:
        data = [read_image(p) for p in args.images]
        result = recognize_grid(data) if args.grid else recognize(data[0], single_view=args.single_view)
    except (ValueError, OSError):
        print("拒绝读取。请核对本地图像、格式、方向和大小。", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
