"""只读导入 PR #54 匿名样本 AF-H02 的输出目录，写出不含图像的本机技术汇总。

与 handoff.py 分开，两种样本不能互换。原输入包、经批准的清单摘要都由调用方在本机提供，本包不保存。
不连接服务器，不调用 run.py，也不替 run.py 放行任何输入。
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import struct
import sys
import zlib
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from packages.B.EXP import handoff, report
from packages.B.EXP.config import INPUTS, ROOT, ConfigError, digest, load_json, make_plan, need, pixels_sha256, png_array
from packages.B.EXP.runner import write_new

SAMPLE = "AF-H02"
RIGHTS = "owner-20261226-one-instance-technical"  # 与 run.py 的 authorize_input 相同
ENTRY = "ccb012f448866a7eb9a5e32d0428cd9fb226397e"  # 对接时核对过的 PR #54 提交
NAMES = ("input", "canny", "depth", "mask")
SHARED = ("noise", "scheduler", "initial", "latent", "embedding", "steps")
COLUMNS = ("arm", "run_phase", "status", "failure", "failure_stage", "elapsed_ms", "load_ms", "preprocess_ms", "denoise_ms", "decode_ms",
           "save_ms", "peak_allocated_mib", "peak_reserved_mib", "peak_device_mib", "output_sha256")
SIDE, PNG_LIMIT = 512, 1 << 20  # 输出边长；512 见方的 RGB 不压缩也只有约 770 KiB


def public_pixels():
    """仓库内自制样本的像素摘要。用它们冒充匿名样本时拒绝。"""
    found = set()
    for path in INPUTS.glob("*/sample.json"):
        files = load_json(path)["files"]
        found |= {files[k]["pixels_sha256"] for k in ("normalized.png", "canny.png", "depth.png")}
    return found


def number(value):
    return type(value) in (int, float)


def check_pins(meta, images):
    """两个校验点须近白远黑，灰度与轴向距离符合倒数关系。只能发现方向错误，不能证明相机配准。"""
    near, far, pins = meta["near"], meta["far"], meta["depth_pins"]
    need(number(near) and number(far) and 0 < near < far, "深度范围不符")
    need(isinstance(pins, list) and len(pins) == 2 and all(isinstance(p, list) and len(p) == 4 for p in pins), "深度校验点不符")
    for y, x, value, mm in pins:
        need(all(type(v) is int for v in (y, x, value)) and 0 <= y < 512 and 0 <= x < 512 and number(mm) and near <= mm <= far, "深度校验点不符")
        need(int(255 * (1 / mm - 1 / far) / (1 / near - 1 / far) + .5) == value, "深度校验点与距离不符")
        need(images["mask"][y, x] and int(images["depth"][y, x]) == value, "深度校验点与图不符")
    need(pins[0][2] > pins[1][2] and pins[0][3] < pins[1][3], "深度方向不符")


def check_input(folder, approved):
    """核对原输入包。清单字节须等于调用方给出的获准摘要，图须与清单一致，且不是仓库里的公开样本。"""
    need(isinstance(approved, str) and re.fullmatch(r"[0-9a-f]{64}", approved), "清单摘要格式不符")
    need(folder.is_dir() and {p.name for p in folder.iterdir()} == {"input.json", *(f"{k}.png" for k in NAMES)}
         and not any(p.is_symlink() for p in (folder, *folder.iterdir())), "输入包文件不符")
    need(sha256((folder / "input.json").read_bytes()).hexdigest() == approved, "输入清单与获准摘要不符")
    meta = load_json(folder / "input.json")
    need(meta["sample"] == SAMPLE and meta["rights_ref"] == RIGHTS and meta["scope"] == "technical-only", "样本身份或授权范围不符")
    need(meta["resolution"] == 512 and meta["canny"] == [100, 200] and meta["depth_source"] == "same-camera CPU projection, axial mm"
         and meta["depth_map"] == "inverse near-white, invalid black", "条件图说明不符")
    until = datetime.fromisoformat(meta["use_until"])
    need(until.tzinfo is not None and datetime.now(timezone.utc) < until, "授权已到期或没有时区")
    need(set(meta["files"]) == set(NAMES), "清单文件不符")
    images, public = {}, public_pixels()
    for name in NAMES:
        raw = (folder / f"{name}.png").read_bytes()
        need(sha256(raw).hexdigest() == meta["files"][name], "输入图与清单不符")
        need(pixels_sha256(raw) not in public, "公开自制样本不能改名导入")
        images[name] = png_array(raw)
        need(images[name].shape == ((512, 512, 3) if name == "input" else (512, 512)), "输入图尺寸不符")
    check_pins(meta, images)
    return meta, until


def check_png(raw):
    """只认 512 见方的 8 位 RGB PNG，不要求压缩流与本机相同。凡能夹带附加数据的结构都拒绝。"""
    need(raw[:8] == b"\x89PNG\r\n\x1a\n", "输出不是 PNG")
    at, kinds, body = 8, [], []
    while at < len(raw):
        need(len(raw) - at >= 12, "PNG 块不完整或有尾随数据")
        size, kind = struct.unpack_from(">I4s", raw, at)
        need(kind in (b"IHDR", b"IDAT", b"IEND"), "PNG 含附加块或尾随数据")
        need(size <= len(raw) - at - 12, "PNG 块不完整")
        data, end = raw[at + 8:at + 8 + size], at + 12 + size
        need(zlib.crc32(kind + data) == int.from_bytes(raw[end - 4:end], "big"), "PNG 块校验和不符")
        if kind == b"IHDR":
            need(data == struct.pack(">IIBBBBB", SIDE, SIDE, 8, 2, 0, 0, 0), "输出图尺寸或格式不符")
        elif kind == b"IDAT":
            body.append(data)
        else:
            need(size == 0, "PNG 结束块含数据")
        kinds.append(kind)
        at = end
    need(body and kinds == [b"IHDR", *[b"IDAT"] * len(body), b"IEND"], "PNG 块次序不符")
    line = 1 + SIDE * 3
    stream = zlib.decompressobj()
    try:
        # 多给一个字节：既能读到流尾的校验和，又能发现超长。解压量不会超过这个上限
        pixels = stream.decompress(b"".join(body), SIDE * line + 1)
    except zlib.error as exc:
        raise ConfigError("PNG 压缩流损坏") from exc
    need(len(pixels) == SIDE * line and stream.eof and not stream.unused_data and not stream.unconsumed_tail, "PNG 压缩流不完整或有多余数据")
    need(max(pixels[::line]) <= 4, "PNG 行滤波类型不符")
    try:
        image = png_array(raw)
    except (OSError, SyntaxError, ValueError) as exc:
        raise ConfigError("PNG 像素不能解码") from exc
    need(image.shape == (SIDE, SIDE, 3) and image.dtype == "uint8", "输出图尺寸不符")


def read_output(folder, row):
    """只读一张输出图，核对路径、原摘要和 PNG 结构。只供不写图像的本机汇总使用，导出图像仍走 report.output。"""
    path = folder / f"{row['arm']}-{row['run']}.png"
    need(row["arm"] in handoff.ARMS and row["run"] in handoff.RUNS and not path.is_symlink() and path.is_file()
         and path.resolve().parent == folder.resolve(), "输出文件缺失或路径不符")
    with path.open("rb") as f:
        raw = f.read(PNG_LIMIT + 1)
    need(len(raw) <= PNG_LIMIT, "输出文件过大")
    need(sha256(raw).hexdigest() == row["output"], f"{path.name} 与记录摘要不符")
    check_png(raw)
    return raw


def measure(folder, row):
    """一次尝试的允许字段。没有列出的字段一律不带出。返回（记录，输出图或 None）。"""
    out = dict.fromkeys(COLUMNS)
    out.update(arm=handoff.ARMS[row["arm"]], run_phase=row["run"], status="failed", elapsed_ms=round(row["total_s"] * 1000))
    if row["status"] == "failed":
        out["failure"], out["failure_stage"] = handoff.failure(row)
        return out, None
    raw = read_output(folder, row)
    allocated, reserved = row["peak_allocated"], row["peak_reserved"]
    need(type(allocated) is int and type(reserved) is int and 0 < allocated <= reserved <= 24576 << 20, "显存峰值不符")
    out.update({f"{k}_ms": round(row[f"{k}_s"] * 1000) for k in ("load", "preprocess", "denoise", "decode", "save")})
    out.update(peak_allocated_mib=-(-allocated >> 20), peak_reserved_mib=-(-reserved >> 20),
               peak_device_mib=max((t["device_used_mib"] for t in row["telemetry"]), default=None), output_sha256=row["output"])
    if handoff.blank(raw):
        out.update(failure="blank_output", failure_stage="decode")
        return out, None
    return {**out, "status": "succeeded"}, raw


def refusals(plan, rows, images, synthetic):
    """不能比较的理由。空列表才给出组间差异。"""
    out, ok = ["含模拟记录，不能作为对照结果"] if synthetic else [], [r for r in rows if r["status"] == "ok"]
    if len(images) < len(handoff.ARMS) * len(handoff.RUNS):
        out.append("六次运行没有全部成功")
    for k in SHARED:
        if any(not r.get(k) for r in ok) or len({json.dumps(r.get(k)) for r in ok}) > 1:
            out.append(f"{k} 缺失或在组间不同")
    c = plan.config
    if any(r["steps"] != int(c["settings"]["steps"] * c["settings"]["strength"]) for r in ok):
        out.append("实际步数与配置不符")
    for r in ok:
        kind = None if r["arm"] == "N" else handoff.ARMS[r["arm"]]
        if (r.get("condition"), r.get("control")) != (kind, kind and c["control"]):
            out.append(f"{handoff.ARMS[r['arm']]} 的控制条件与配置不符")
    for run in handoff.RUNS:
        made = [pixels_sha256(raw) for (_, n), raw in images.items() if n == run]  # 压缩流可以不同，只比像素
        if len(set(made)) < len(made):
            out.append(f"{run} 有两组输出完全相同，控制可能没有生效")
    return list(dict.fromkeys(out))


def load_run(folder: Path, inputs: Path, approved: str, operator: str, budget=None):
    """核对后返回 {文件名: 字节}。只读两个目录，不写回任何内容。"""
    report.check_operator(operator)
    report.check_budget(budget)
    need(folder.is_dir() and not any(p.is_symlink() for p in (folder, *folder.iterdir())), "输出目录不能含链接")
    need(not (folder / "failure.json").exists(), "父进程记录了不完整或异常退出，须人工核对")
    meta, until = check_input(inputs, approved)
    # 计划只用来取配置和权重清单。其中的自制样本不参与核对，也不写进结果
    plan, rows = make_plan(handoff.CONFIG, "a-gpu"), handoff.read_rows(folder)
    run = handoff.check_rows(plan, folder, rows)
    need(run["inputs"] == approved and load_json(folder / "input.json") == meta, "输出目录用的不是这份输入清单")
    need(all(row.get(k) == v for row in rows for k, v in run.items()), "同一目录内的记录不属于同一次运行")
    need(isinstance(run.get("commit"), str) and re.fullmatch(r"[0-9a-f]{40}", run["commit"]) and set(run["commit"]) != {"0"}, "提交号不符")
    need(rows[-1]["end"] < until.timestamp(), "运行晚于授权期限")
    synthetic = handoff.source(rows)
    report.check_budget(budget, real=not synthetic)

    table, images = [], {}
    for row in rows:
        line, raw = measure(folder, row)
        table.append(line)
        if raw:
            images[line["arm"], line["run_phase"]] = raw
    why, arms = refusals(plan, rows, images, synthetic), tuple(handoff.ARMS.values())
    pairs = (("canny", "none"), ("depth", "none"), ("canny", "depth"))
    notice = "模拟结果，只证明导入可用，不是实验证据" if synthetic else "单场景、单种子的技术试验，只说明流程能否跑通，不说明哪组更好"
    if any(r.get("failure") == "worker_exit" for r in rows):
        notice += "。子进程异常退出的耗时是父进程观测区间，并非推理耗时"
    result = {
        "schema": "exp-anon 0.1", "import_id": "anon-" + digest([run, handoff.stamp(rows[0]["start"])])[:12], "sample_id": SAMPLE,
        "mode": "simulation" if synthetic else "real", "phase": run["phase"], "seed": plan.config["seeds"][0], "notice": notice,
        "started_at": handoff.stamp(rows[0]["start"]), "ended_at": handoff.stamp(rows[-1]["end"]), "operator": operator, "budget": budget,
        "actual_cost": None, "entry": {"commit": run["commit"], "source": "operator-supplied", "matches_reviewed": run["commit"] == ENTRY},
        "counts": {"planned": 6, "started": len(rows), "succeeded": len(images), "failed": len(rows) - len(images), "not_started": 6 - len(rows)},
        "comparable": not why, "refusals": why,
        "repeat_difference": {a: report.difference(images[a, "cold"], images[a, "warm"]) for a in arms if (a, "cold") in images and (a, "warm") in images},
        "arm_difference": None if why else {f"{x}-{y}": report.difference(images[x, "cold"], images[y, "cold"]) for x, y in pairs},
        "structural_accuracy": None,
        "contract_records": {"status": "not_issued", "reason": "匿名样本没有登记项目、简报、视图和模型几何参照，不借用自制样本的记录"}}
    text = io.StringIO()
    writer = csv.DictWriter(text, COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(table)
    return {"summary.json": report.pretty(result), "attempts.csv": text.getvalue().encode()}


def save(target: Path, files: dict, *sources: Path):
    """只写新目录。目录不能在仓库内，也不能在只读来源内。"""
    real = target.resolve()
    need(not target.exists() and target.parent.is_dir(), "须写入尚不存在的新目录")
    need(not any(real.is_relative_to(p.resolve()) for p in (ROOT, *sources)), "不能写入仓库或来源目录")
    target.mkdir()
    listing = report.pretty({"files": {k: sha256(v).hexdigest() for k, v in files.items()}})
    for name, raw in {**files, "manifest.json": listing}.items():
        write_new(target / name, raw)


def main(argv=None):
    p = argparse.ArgumentParser(description="只读导入匿名样本 AF-H02 的 run.py 输出，只写不含图像的本机汇总")
    p.add_argument("--run", type=Path, required=True, help="run.py 的输出目录，只读")
    p.add_argument("--inputs", type=Path, required=True, help="当时交给 run.py 的原输入包，只读")
    p.add_argument("--digest", required=True, help="另行保存的获准清单摘要，不要从输入包现算")
    p.add_argument("--operator", required=True, help="匿名代号，例如 OP-001")
    p.add_argument("--budget", nargs=4, metavar=("币种", "单次上限", "总上限", "批准编号"), help="真实运行必填，取自负责人的批准")
    p.add_argument("--to", type=Path, required=True, help="仓库之外的新目录")
    a = p.parse_args(argv)
    try:
        files = load_run(a.run, a.inputs, a.digest, a.operator, handoff.budget_from(a.budget))
        save(a.to, files, a.run, a.inputs)
    except (ConfigError, OSError, KeyError, ValueError, TypeError, OverflowError, IndexError, AttributeError) as exc:
        print("拒绝", "EXP_FILE" if isinstance(exc, OSError) else "EXP_IMPORT_INVALID", file=sys.stderr)
        return 2
    done = json.loads(files["summary.json"])
    print(json.dumps({k: done[k] for k in ("import_id", "mode", "comparable")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
