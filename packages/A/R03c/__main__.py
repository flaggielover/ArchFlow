"""在本机生成复核页，或由原件和操作记录重放出确认清单。"""
import argparse
import json
import os
from tempfile import TemporaryDirectory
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
    stage = "读取原件或标记层"
    try:
        raw, layer = read_image(args.image), read_json(args.layer)
        if args.receipt is None:
            stage = "核对候选（请排除弃判、原图或版本不符）"
            result = page(raw, layer, single_view=args.single_view)
            suffix = ".html"
        else:
            stage = "回放记录（请核对来源、顺序、动作和漏项）"
            doc = review(raw, layer, read_json(args.receipt), single_view=args.single_view)
            result = json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False)
            suffix = ".json"
        stage = "发布新文件（请检查后缀、可用空间和同名文件）"
        if args.output.suffix.lower() != suffix:
            raise ValueError("输出格式不匹配")
        with TemporaryDirectory(dir=args.output.parent, prefix=".r03c-") as tmp:
            pending = Path(tmp) / "pending"
            with pending.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(result)
                stream.flush()
                os.fsync(stream.fileno())
            if os.name == "nt":
                pending.rename(args.output)
            else:
                os.link(pending, args.output)
    except (ValueError, OSError, TypeError, RecursionError):
        print(f"{stage}失败，未确认完成。", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
