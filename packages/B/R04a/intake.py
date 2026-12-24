"""离线核对导出脚本产生的文件夹。只读文件并打印结果，不联网，不写文件。

用法（仓库根目录）：python -B -m packages.B.R04a.intake <导出文件夹> <独立台账中的 registration.json>
"""
from datetime import datetime, timezone
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import sys

from packages.B.R04a import common

HOSTS = {"rhino": "packages.B.R04a.rhino", "sketchup": "packages.B.R04b.sketchup"}
TARGET = {"width": 1024, "height": 1024}


def read(path):
    return json.loads(Path(path).read_text("utf-8"))


def gap(camera, size, world, points):
    """各点与 IF 相机投影的最大偏差，原图像素。"""
    out = 0.0
    for w, p in zip(world, points):
        q = common.project(camera, size, w)
        if q is None or p is None:
            return None
        out = max(out, abs(q[0] - p[0]), abs(q[1] - p[1]))
    return round(out, 3)


def check(folder, name, registration):
    """返回（摘要、common.adapt 的结果）。"""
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
    result = host.adapt(asset, raw, export["description"], registration.get(name), anchors, ids, TARGET)
    view = result["source_view"]
    camera, size = view and view["camera"], export["description"]["image_size"]
    world = [w["world"] for w in export["world"]]
    return {"view": name, "status": view["verification"]["status"] if view else "refused",
            "reasons": [f"{e['code']} {e['field']} {e['message']}" for e in result["errors"]] or result["pending"],
            "image_size": stored, "exif_orientation": orientation,
            "host_vs_if_px": gap(camera, size, world, export["host_points"]) if camera else None,
            "measured_vs_if_px": gap(camera, size, [a["world"] for a in anchors], [a["source"] for a in anchors]) if camera and anchors else None,
            }, result


def main(folder, ledger):
    registration = read(ledger)
    names = sorted(p.name[:-len(".view.json")] for p in Path(folder).glob("*.view.json"))
    rows = [check(folder, n, registration)[0] for n in names]
    print(json.dumps(rows, ensure_ascii=False, indent=1))
    return 0 if rows and all(r["status"] == "verified" for r in rows) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(*sys.argv[1:]))
