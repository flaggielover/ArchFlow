"""用替身模块跑一遍导出脚本，检查字段、文件格式和收件核验能否衔接。

替身按官方文档的签名手写，不能证明脚本在真实 Rhino 中可用。
"""
import json
import math
from pathlib import Path
import runpy
import sys
from types import ModuleType, SimpleNamespace as NS

import numpy as np
import pytest

from packages.B.R04a import fixtures as fx, intake

SCRIPT = Path(__file__).with_name("export_rhino.py")
W, H = 1600, 900


def vec(p):
    return NS(X=float(p[0]), Y=float(p[1]), Z=float(p[2]))


def arr(v):
    return np.array([v.X, v.Y, v.Z])


class Viewport:
    """最小相机。投影用矩阵另写，不调用 common.project。"""
    IsTwoPointPerspectiveProjection = False

    def __init__(self, size):
        self.Size, self.IsPerspectiveProjection = NS(Width=size[0], Height=size[1]), True
        self.near, self.half_height, self.CameraUp = 100.0, 50.0, vec((0, 0, 1))

    def SetCameraLocations(self, target, location):
        self.CameraLocation, self.CameraDirection = location, vec(arr(target) - arr(location))

    def ChangeToPerspectiveProjection(self, symmetric, lens):
        self.IsPerspectiveProjection, self.half_height = True, self.near * 12 / lens
        return symmetric

    def ChangeToParallelProjection(self, symmetric):
        self.IsPerspectiveProjection = False
        return symmetric

    def ZoomBoundingBox(self, box):
        self.half_height = 9750.0
        return True

    def WorldToClient(self, p):
        w, h = self.Size.Width, self.Size.Height
        back = -arr(self.CameraDirection) / np.linalg.norm(arr(self.CameraDirection))
        right = np.cross(arr(self.CameraUp), back)
        right /= np.linalg.norm(right)
        x, y, z = np.array([right, np.cross(back, right), back]) @ (arr(p) - arr(self.CameraLocation))
        k = self.near / -z if self.IsPerspectiveProjection else 1
        return NS(X=float((x * k / (self.half_height * w / h) + 1) * w / 2), Y=float((1 - y * k / self.half_height) * h / 2))


def install(monkeypatch, size=(W, H), objects=0):
    viewport = Viewport(size)

    class Info:
        def __init__(self, v):
            self.FrustumTop, self.FrustumNear = v.half_height, v.near
            self.FrustumBottom = -v.half_height
            self.FrustumRight = v.half_height * v.Size.Width / v.Size.Height
            self.FrustumLeft, self.CameraAngle = -self.FrustumRight, math.atan(v.half_height / v.near)

    class Capture:
        def CaptureToBitmap(self, view):
            points = [viewport.WorldToClient(vec(a["world"])) for a in fx.anchors("RH-P")]
            image = fx.drawing((self.Width, self.Height), [(p.X, p.Y) for p in points])
            return NS(Save=lambda path, kind: Path(path).write_bytes(fx.png(image)))

    def save(path, options):
        Path(path).write_bytes(b"model")
        return True

    doc = NS(Objects=NS(Count=objects, AddBrep=lambda b: None), Views=NS(ActiveView=NS(ActiveViewport=viewport, Redraw=lambda: None)),
             AdjustModelUnitSystem=lambda unit, scale: None, ModelUnitSystem=NS(ToString=lambda: "Millimeters"), WriteFile=save)
    rhino = ModuleType("Rhino")
    rhino.RhinoDoc, rhino.UnitSystem = NS(ActiveDoc=doc), NS(Millimeters=2)
    rhino.RhinoApp = NS(Version="替身")
    rhino.Geometry = NS(Point3d=lambda *p: vec(p), Vector3d=lambda *p: vec(p), BoundingBox=lambda a, b: (a, b),
                        Box=lambda b: NS(ToBrep=lambda: b))
    rhino.FileIO, rhino.DocObjects = NS(FileWriteOptions=lambda: None), NS(ViewportInfo=Info)
    rhino.Display = NS(ViewCapture=Capture, DisplayModeDescription=NS(FindByName=lambda n: n))
    system, drawing = ModuleType("System"), ModuleType("System.Drawing")
    system.Drawing, drawing.Imaging = drawing, NS(ImageFormat=NS(Png="png"))
    clr = ModuleType("clr")
    clr.AddReference = lambda name: None
    for name, module in {"Rhino": rhino, "System": system, "System.Drawing": drawing, "clr": clr}.items():
        monkeypatch.setitem(sys.modules, name, module)
    return runpy.run_path(str(SCRIPT))["run"]


def measure(folder):
    """从图上量标记重心，代替人工量点。"""
    from PIL import Image
    data = json.loads((folder / "measured.json").read_text("utf-8"))
    for name in data:
        export = json.loads((folder / f"{name}.view.json").read_text("utf-8"))
        with Image.open(folder / f"{name}.png") as im:
            data[name] = {w["label"]: fx.centre(im, p) for w, p in zip(export["world"], export["host_points"])}
    (folder / "measured.json").write_text(json.dumps(data), "utf-8")


def test_export_then_intake(monkeypatch, tmp_path, capsys):
    install(monkeypatch)(str(tmp_path))
    assert intake.main(tmp_path, tmp_path / "registration.json") == 1  # 还没量点
    assert "定位点不足 4 个" in capsys.readouterr().out
    measure(tmp_path)
    assert intake.main(tmp_path, tmp_path / "registration.json") == 0
    for name, projection in (("PERSP", "perspective"), ("PARALLEL", "orthographic")):
        row, result = intake.check(tmp_path, name, intake.read(tmp_path / "registration.json"))
        assert row["status"] == "verified" and result["source_view"]["projection"] == projection
        assert row["host_vs_if_px"] < 0.001 and row["measured_vs_if_px"] < 1.1


def test_replaced_image_is_rejected(monkeypatch, tmp_path):
    install(monkeypatch)(str(tmp_path))
    measure(tmp_path)
    (tmp_path / "PERSP.png").write_bytes((tmp_path / "PARALLEL.png").read_bytes())
    row, _ = intake.check(tmp_path, "PERSP", intake.read(tmp_path / "registration.json"))
    assert row["status"] == "rejected" and row["reasons"][0].startswith("DIGEST_MISMATCH")


@pytest.mark.parametrize("options", [{"objects": 1}, {"size": (900, 1600)}])
def test_refuses_existing_model_and_portrait_view(monkeypatch, tmp_path, options):
    with pytest.raises(RuntimeError):
        install(monkeypatch, **options)(str(tmp_path))
    assert not list(tmp_path.iterdir())


def test_refuses_non_empty_folder(monkeypatch, tmp_path):
    (tmp_path / "x").touch()
    with pytest.raises(RuntimeError):
        install(monkeypatch)(str(tmp_path))
