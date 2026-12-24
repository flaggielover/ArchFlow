"""自制夹具：按 W710-Prep 的虚构相机画出四个定位标记。R04a 和 R04b 的测试共用。

图和数值都由本文件生成，没有来自任何宿主或真实项目。
"""
import csv
from hashlib import sha256
import importlib.util
from io import BytesIO
import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[3]
PREP = ROOT / "packages" / "B" / "W710-Prep"
CONTRACTS = ROOT / "contracts" / "v1"
IDS = {"source_view_id": "viw_viewone0001", "normalized_asset_id": "ast_normrhinoone0001", "created_at": "2026-12-24T04:00:00Z"}
UNDO = {2: 0, 3: 3, 4: 1, 5: 5, 6: 2, 7: 6, 8: 4}  # EXIF 方向对应的逆操作（Image.Transpose 的编号）


def table(name):
    with open(PREP / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def anchors(view):
    """该视图的四个定位点。Rhino 取 V1，SketchUp 没有变体，表中写作“-”。"""
    found = [{"label": r["anchor"], "source": [float(r["source_x"]), float(r["source_y"])],
             "world": [float(r[k]) for k in ("wx", "wy", "wz")]}
            for r in table("projection.csv") if r["view"] == view and r["variant"] in ("V1", "-")]
    assert len(found) == 4
    return found


def drawing(size, points, mode="RGB"):
    """白底，每个定位点画一个 21 像素的黑色圆点。"""
    im = Image.new(mode, size, "white")
    pen = ImageDraw.Draw(im)
    for x, y in points:
        pen.ellipse((round(x) - 10, round(y) - 10, round(x) + 10, round(y) + 10), fill="black")
    return im


def png(im, orientation=None):
    """编码为 PNG。给出方向时先反向存放，再写入 EXIF 标记。"""
    data, options = BytesIO(), {}
    if orientation is not None:
        if orientation in UNDO:
            im = im.transpose(Image.Transpose(UNDO[orientation]))
        exif = Image.Exif()
        exif[274] = orientation
        options["exif"] = exif
    im.save(data, "PNG", **options)
    return data.getvalue()


def centre(im, near, radius=16):
    """标记的黑度重心，坐标按像素 i 覆盖 [i, i+1)。"""
    total = sx = sy = 0
    gray = im.convert("L")
    for y in range(int(near[1]) - radius, int(near[1]) + radius + 1):
        for x in range(int(near[0]) - radius, int(near[0]) + radius + 1):
            w = 255 - gray.getpixel((x, y))
            total, sx, sy = total + w, sx + w * (x + .5), sy + w * (y + .5)
    return sx / total, sy / total


def archived(raw, stored, orientation=None):
    """照 R16c 的格式写一条归档记录。"""
    return {"contract": "asset", "contract_version": "1.0", "asset_id": "ast_rhinoone0001", "project_id": "prj_house0001",
            "role": "original", "filename": "view.png", "media_type": "image/png", "sha256": sha256(raw).hexdigest(),
            "byte_length": len(raw), "pixel_size": {"width": stored[0], "height": stored[1]}, "exif_orientation": orientation,
            "origin": {"type": "upload", "declared_source": "自制夹具"},
            "rights": {"local_use": "allowed", "external_processing": "denied", "authorization_ref": "AUTH-DEMO-01",
                       "expires_at": None, "revoked_at": None}, "created_at": "2026-12-24T03:00:00Z"}


def registered(raw):
    return {"ref": "REG-DEMO-1", "sha256": sha256(raw).hexdigest(), "registered_at": "2026-12-24T02:00:00Z",
            "view_name": "南侧人视", "export_batch": "EXP-1"}


def contract_errors(asset, result):
    """把产物连同示例项目和变体交给冻结的 IF 检查器。"""
    spec = importlib.util.spec_from_file_location("archflow_contract_check", CONTRACTS / "check.py")
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    example = json.loads((CONTRACTS / "examples" / "valid.json").read_text("utf8"))["records"]
    rows = [r for r in example if r["contract"] in ("project", "variant")]
    return check.validate(rows + [asset] + [r for r in (result["normalized_asset"], result["source_view"]) if r], IDS["created_at"])
