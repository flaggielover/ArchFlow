"""在本机生成复核页，或由原件和操作记录重放出确认清单。"""
import argparse
import json
from pathlib import Path
import sys

from packages.A.R03a.__main__ import read_image
from .review import page, review


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("重复键")
    return result


def read_json(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("需要本地文件")
    with path.open("rb") as stream:
        raw = stream.read(2**20+1)
    if len(raw) > 2**20:
        raise ValueError("记录过大")
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)


def main(argv=None):
    parser = argparse.ArgumentParser(description="R03c 本机校对（非盲标）")
    parser.add_argument("--single-view", action="store_true", required=True,
                        help="已经人工确认单幅且独立盲标已结束")
    parser.add_argument("--receipt", type=Path, help="重放该回执并导出最终 JSON")
    for name in ("image", "layer", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args(argv)
    try:
        raw, layer = read_image(args.image), read_json(args.layer)
        if args.receipt is None:
            result = page(raw, layer, single_view=args.single_view)
            suffix = ".html"
        else:
            doc = review(raw, layer, read_json(args.receipt), single_view=args.single_view)
            result = json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False)
            suffix = ".json"
        if args.output.suffix.lower() != suffix:
            raise ValueError("输出格式不匹配")
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(result)
    except (ValueError, OSError, TypeError, RecursionError):
        print("未完成。请检查输入、单幅确认、候选与回执，输出须使用新文件。", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
