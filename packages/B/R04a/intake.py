"""离线核对导出脚本产生的文件夹。只读文件并打印结果，不联网，不写文件。

用法（仓库根目录）：
  整包：python -B -m packages.B.R04a.intake <导出文件夹> <独立台账中的 registration.json>
  单图：同上，再加 --view PERSP
"""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import sys

from packages.B.R04a import common

HOSTS = {"rhino": "packages.B.R04a.rhino", "sketchup": "packages.B.R04b.sketchup"}
MODELS = {"rhino": "house.3dm", "sketchup": "house.skp"}
VERSIONS = {"rhino": "rhino_version", "sketchup": "sketchup_version"}
VIEWS = {"PERSP": "perspective", "PARALLEL": "orthographic"}
TARGET = {"width": 1024, "height": 1024}
# 宿主点偏差超过此值时提示人工查看。只是提示线，不是验收标准，真实宿主的正常偏差还不知道
REVIEW_PX = 2.0
NOTE = "只核对文件与数值，不代表真实宿主验收"


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text("utf-8"))


def gap(camera, size, world, points):
    """各点与 IF 相机投影的最大偏差，原图像素。点数不齐、有空值或投影不到时返回 None，不当作 0。"""
    if not world or not isinstance(points, list) or len(points) != len(world) or not all(common.is_vector(p, 2) for p in points):
        return None
    shown = [common.project(camera, size, w) for w in world]
    if None in shown:
        return None
    return round(max(abs(a - b) for q, p in zip(shown, points) for a, b in zip(q, p)), 3)


def check(folder, name, ledger):
    """核对一张图。返回（摘要、common.adapt 的结果），不涉及另一张图和模型文件。"""
    folder = Path(folder)
    export, raw = read(folder / f"{name}.view.json"), (folder / f"{name}.png").read_bytes()
    if export["format"] != "archflow-view-export/1":
        raise ValueError("导出格式版本不符")
    host = import_module(HOSTS[export["host"]])
    measured = read(folder / "measured.json")[name]
    anchors = [{**w, "source": measured[w["label"]]} for w in export["world"] if measured.get(w["label"])]
    # 归档记录只在内存中临时构造，正式记录由 R16c 产生
    _, stored, orientation = common.open_png(raw)
    now = datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    asset = {"contract": "asset", "contract_version": "1.0", "asset_id": "ast_intake00001", "project_id": "prj_intake00001",
             "role": "original", "filename": f"{name}.png", "media_type": "image/png", "sha256": sha256(raw).hexdigest(),
             "byte_length": len(raw), "pixel_size": stored, "exif_orientation": orientation,
             "origin": {"type": "upload", "declared_source": "自制住宅"},
             "rights": {"local_use": "allowed", "external_processing": "denied", "authorization_ref": "LOCAL-ONLY",
                        "expires_at": None, "revoked_at": None}, "created_at": now}
    ids = {"source_view_id": "viw_intake00001", "normalized_asset_id": "ast_intake00002", "created_at": now}
    result = host.adapt(asset, raw, export["description"], ledger.get(name), anchors, ids, TARGET)
    view = result["source_view"]
    camera, size = view and view["camera"], export["description"]["image_size"]
    world = [w["world"] for w in export["world"]]
    host_gap = gap(camera, size, world, export.get("host_points")) if camera else None
    row = {"view": name, "status": view["verification"]["status"] if view else "refused",
           "reasons": [f"{e['code']} {e['field']} {e['message']}" for e in result["errors"]] or result["pending"],
           "image_size": stored, "exif_orientation": orientation,
           "host_vs_if_px": host_gap,
           "host_check": "missing" if host_gap is None else "needs_review" if host_gap > REVIEW_PX else "near",
           "measured_vs_if_px": gap(camera, size, [a["world"] for a in anchors], [a["source"] for a in anchors]) if camera else None}
    return row, result


def try_check(folder, name, ledger):
    """同 check，文件缺失或损坏时返回 refused，不中断。"""
    try:
        return check(folder, name, ledger)
    except common.Refused as exc:
        reason = exc.error["message"]
    except FileNotFoundError as exc:
        reason = f"缺少文件 {Path(exc.filename).name}"
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        reason = f"导出文件格式不符（{type(exc).__name__}）"
    return {"view": name, "status": "refused", "reasons": [reason], "host_vs_if_px": None, "host_check": "missing",
            "measured_vs_if_px": None}, None


def host_reason(row):
    return {"missing": f"{row['view']} 没有可用的宿主对照点", "near": None,
            "needs_review": f"{row['view']} 的宿主对照点与 IF 相机相差 {row['host_vs_if_px']} 像素，待人工核查"}[row["host_check"]]


def check_package(folder, ledger):
    """核对整包：两张图各自成立，并且同宿主、同批次、同模型，文件与台账一致。"""
    folder = Path(folder)
    wrong, missing, exports = [], [], {}
    checked = {name: try_check(folder, name, ledger) for name in VIEWS}
    for name, (row, result) in checked.items():
        if row["status"] != "verified":
            (missing if row["status"] == "pending" or any(r.startswith("缺少文件") for r in row["reasons"]) else wrong).extend(
                f"{name}：{r}" for r in row["reasons"])
        if result is None:
            continue
        if host_reason(row):
            missing.append(host_reason(row))
        exports[name] = read(folder / f"{name}.view.json")
        view = result["source_view"]
        if view and view["projection"] != VIEWS[name]:
            wrong.append(f"{name} 的投影类型不是 {VIEWS[name]}")

    kinds = {e["host"] for e in exports.values()}
    if len(kinds) > 1:
        wrong.append("两图的宿主不同")
    elif len(exports) == len(VIEWS):
        kind = next(iter(kinds))
        for field, text in ((VERSIONS[kind], "宿主版本"), ("exporter", "导出工具"), ("export_batch", "批次"), ("source_model_sha256", "模型摘要")):
            first, second = (e["description"].get(field) for e in exports.values())
            if first != second:
                wrong.append(f"两图的{text}不同")
            elif first is None:
                missing.append(f"两图都没有填写{text}")
        model = folder / MODELS[kind]
        if not model.is_file():
            missing.append(f"缺少文件 {model.name}")
        elif any(e["description"].get("source_model_sha256") not in (None, digest(model)) for e in exports.values()):
            wrong.append("模型文件与视图说明的模型摘要不符")

    # 图片摘要由 common 核对，这里核对说明和模型
    files = ledger.get("files") or {}
    names = [f"{n}.view.json" for n in VIEWS] + [MODELS[k] for k in kinds]
    for name in names:
        if name not in files:
            missing.append(f"台账没有登记 {name} 的摘要")
        elif (folder / name).is_file() and digest(folder / name) != files[name]:
            wrong.append(f"{name} 与台账摘要不符")
    return {"scope": "package", "status": "rejected" if wrong else "pending" if missing else "complete",
            "reasons": wrong + missing, "note": NOTE, "views": [row for row, _ in checked.values()]}


def main(argv):
    parser = argparse.ArgumentParser(description="离线核对导出文件夹")
    parser.add_argument("folder")
    parser.add_argument("ledger", help="独立台账中的 registration.json")
    parser.add_argument("--view", choices=VIEWS, help="只核对一张图")
    args = parser.parse_args(argv)
    ledger = read(args.ledger)
    if args.view:
        row, _ = try_check(args.folder, args.view, ledger)
        out = {"scope": "single", "status": row["status"], "reasons": [r for r in (*row["reasons"], host_reason(row)) if r],
               "note": "只核对这一张图，不代表整包齐全。" + NOTE, "views": [row]}
        passed = row["status"] == "verified" and row["host_check"] == "near"
    else:
        out = check_package(args.folder, ledger)
        passed = out["status"] == "complete"
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
