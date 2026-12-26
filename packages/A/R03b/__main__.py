"""本机只读原图。每次写入一个新目录，避免覆盖旧证据。"""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from packages.A.R03a.__main__ import read_image
from .markers import locate, overlay


def main(argv=None):
    parser = argparse.ArgumentParser(description="在已授权的建筑图上定位可见要素候选")
    parser.add_argument("--single-view", action="store_true", help="已人工确认是单幅视图")
    parser.add_argument("image", type=Path)
    parser.add_argument("output", type=Path, help="必须是本机尚不存在的目录")
    args = parser.parse_args(argv)
    try:
        raw = read_image(args.image)
        layer = locate(raw, single_view=args.single_view)
        png = overlay(raw, layer, single_view=args.single_view)
        if args.output.exists() or args.output.is_symlink():
            raise FileExistsError
        with TemporaryDirectory(prefix=".r03b-", dir=args.output.parent) as scratch:
            stage = Path(scratch) / "new"
            stage.mkdir()
            with (stage / "overlay.png").open("xb") as stream:
                stream.write(png)
            with (stage / "markers.json").open("x", encoding="utf-8", newline="\n") as stream:
                json.dump(layer, stream, ensure_ascii=False, indent=2, allow_nan=False)
            if args.output.exists() or args.output.is_symlink():
                raise FileExistsError
            stage.rename(args.output)
    except (OSError, ValueError):
        print("生成失败，请核对输入和输出目录。未写完整的结果不可使用。", file=sys.stderr)
        return 2
    print(layer["abstention"] or f"待复核候选数 {len(layer['markers'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
