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
        self.near, self.CameraUp, self.locked = 100.0, vec((0, 0, 1)), False
        self.Camera35mmLensLength = 50.0  # Rhino 默认透视视口

    def SetCameraLocations(self, target, location):
        self.CameraLocation, self.CameraDirection = location, vec(arr(target) - arr(location))

    @property
    def Camera35mmLensLength(self):
        return self.near * 12 / self.half_height

    @Camera35mmLensLength.setter
    def Camera35mmLensLength(self, lens):
        if not self.locked:
            self.half_height = self.near * 12 / lens

    def ChangeToPerspectiveProjection(self, symmetric, lens):
        # 按 RhinoCommon 文档：原本就是透视时忽略镜头参数
        if not self.IsPerspectiveProjection:
            self.IsPerspectiveProjection, self.Camera35mmLensLength = True, lens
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


def install(monkeypatch, size=(W, H), objects=0, **state):
    viewport = Viewport(size)
    vars(viewport).update(state)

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
             AdjustModelUnitSystem=lambda unit, scale: None, ModelUnitSystem=NS(ToString=lambda: "Millimeters"), Write3dmFile=save)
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
    assert intake.main([str(tmp_path), str(tmp_path / "registration.json")]) == 1  # 还没量点
    assert "定位点不足 4 个" in capsys.readouterr().out
    measure(tmp_path)
    assert intake.main([str(tmp_path), str(tmp_path / "registration.json")]) == 0
    for name, projection in (("PERSP", "perspective"), ("PARALLEL", "orthographic")):
        row, result = intake.check(tmp_path, name, intake.read(tmp_path / "registration.json"))
        assert row["status"] == "verified" and result["source_view"]["projection"] == projection
        assert row["host_vs_if_px"] < 0.001 and row["measured_vs_if_px"] < 1.1


@pytest.mark.parametrize("perspective", [True, False])
@pytest.mark.parametrize("size", [(W, H), (1200, 1100), (1900, 500)])
def test_lens_and_points_do_not_depend_on_the_starting_view(monkeypatch, tmp_path, size, perspective):
    install(monkeypatch, size, IsPerspectiveProjection=perspective)(str(tmp_path))
    export = intake.read(tmp_path / "PERSP.view.json")
    assert export["description"]["half_vertical_angle"] == pytest.approx(math.atan(12 / 24))
    assert all(0 <= x <= size[0] and 0 <= y <= size[1] for x, y in export["host_points"])


def test_locked_lens_stops_before_any_image(monkeypatch, tmp_path):
    with pytest.raises(RuntimeError, match="镜头"):
        install(monkeypatch, locked=True)(str(tmp_path))
    assert [p.name for p in tmp_path.iterdir()] == ["house.3dm"]


def test_points_outside_the_image_stop_the_export(monkeypatch, tmp_path):
    monkeypatch.setattr(Viewport, "ZoomBoundingBox", lambda self, box: setattr(self, "half_height", 2000.0) or True)
    with pytest.raises(RuntimeError, match="图外"):
        install(monkeypatch)(str(tmp_path))
    assert not (tmp_path / "PARALLEL.png").exists() and not (tmp_path / "registration.json").exists()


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


# ---- 整包反例。每次只改一项 ----

@pytest.fixture
def package(monkeypatch, tmp_path):
    folder = tmp_path / "导出"
    folder.mkdir()
    install(monkeypatch)(str(folder))
    measure(folder)
    ledger = tmp_path / "registration.json"  # 独立台账中的一份
    ledger.write_bytes((folder / "registration.json").read_bytes())
    return folder, ledger


def change(folder, ledger, name, edit, reseal=True):
    """改一份视图说明。reseal 同步台账摘要，避免摘要错误掩盖真正要测的问题。"""
    path = folder / f"{name}.view.json"
    data = intake.read(path)
    edit(data)
    path.write_text(json.dumps(data), "utf-8")
    if reseal:
        rows = intake.read(ledger)
        rows["files"][path.name] = intake.digest(path)
        ledger.write_text(json.dumps(rows), "utf-8")


def outcome(folder, ledger, capsys, *options):
    code = intake.main([str(folder), str(ledger), *options])
    return code, json.loads(capsys.readouterr().out)


def test_good_package_is_complete(package, capsys):
    code, out = outcome(*package, capsys)
    assert code == 0 and out["scope"] == "package" and out["status"] == "complete" and not out["reasons"]
    assert "真实宿主" in out["note"]


@pytest.mark.parametrize("name", ["PARALLEL.view.json", "PERSP.png", "house.3dm", "measured.json"])
def test_missing_file(package, capsys, name):
    folder, ledger = package
    (folder / name).unlink()
    code, out = outcome(folder, ledger, capsys)
    assert code == 1 and out["status"] == "pending" and any(name in r for r in out["reasons"])


@pytest.mark.parametrize("name", ["house.3dm", "PERSP.view.json"])
def test_changed_file_differs_from_ledger(package, capsys, name):
    folder, ledger = package
    with open(folder / name, "ab") as f:
        f.write(b"\n")
    code, out = outcome(folder, ledger, capsys)
    assert code == 1 and out["status"] == "rejected" and any(name in r for r in out["reasons"])


def test_model_file_must_match_both_views_even_if_ledger_agrees(package, capsys):
    folder, ledger = package
    (folder / "house.3dm").write_bytes(b"other")
    rows = intake.read(ledger)
    rows["files"]["house.3dm"] = intake.digest(folder / "house.3dm")
    ledger.write_text(json.dumps(rows), "utf-8")
    code, out = outcome(folder, ledger, capsys)
    assert code == 1 and out["status"] == "rejected" and "模型文件与视图说明的模型摘要不符" in out["reasons"]


@pytest.mark.parametrize("field,value,text", [
    ("source_model_sha256", "0" * 64, "模型摘要"), ("export_batch", "RH-OTHER", "批次"), ("rhino_version", "9", "宿主版本"),
])
def test_views_must_agree(package, capsys, field, value, text):
    folder, ledger = package
    change(folder, ledger, "PARALLEL", lambda d: d["description"].update({field: value}))
    code, out = outcome(folder, ledger, capsys)
    assert code == 1 and out["status"] == "rejected" and any(f"两图的{text}不同" in r for r in out["reasons"])


def test_unknown_model_digest_is_pending(package, capsys):
    folder, ledger = package
    for name in ("PERSP", "PARALLEL"):
        change(folder, ledger, name, lambda d: d["description"].update(source_model_sha256=None))
    code, out = outcome(folder, ledger, capsys)
    assert code == 1 and out["status"] == "pending"


def test_two_perspectives_are_not_a_package(package, capsys):
    folder, ledger = package
    source = intake.read(folder / "PERSP.view.json")["description"]
    change(folder, ledger, "PARALLEL", lambda d: d["description"].update({**source, "view_name": "PARALLEL"}))
    code, out = outcome(folder, ledger, capsys)
    assert code == 1 and out["status"] == "rejected" and any("投影类型" in r for r in out["reasons"])


@pytest.mark.parametrize("points", [[], None, "drop", [[1, 2]], [None] * 4, [[float("nan"), 1]] * 4])
def test_missing_host_points_are_not_zero(package, capsys, points):
    folder, ledger = package
    change(folder, ledger, "PERSP", lambda d: d.pop("host_points") if points == "drop" else d.update(host_points=points))
    code, out = outcome(folder, ledger, capsys)
    row = next(r for r in out["views"] if r["view"] == "PERSP")
    assert code == 1 and out["status"] == "pending"
    assert row["host_vs_if_px"] is None and row["host_check"] == "missing" and row["status"] == "verified"


def test_shifted_host_points_need_review(package, capsys):
    folder, ledger = package
    change(folder, ledger, "PERSP", lambda d: d.update(host_points=[[x + 50, y] for x, y in d["host_points"]]))
    code, out = outcome(folder, ledger, capsys)
    row = next(r for r in out["views"] if r["view"] == "PERSP")
    assert code == 1 and out["status"] == "pending" and row["host_check"] == "needs_review"
    assert row["host_vs_if_px"] == pytest.approx(50, abs=0.01)


def test_single_view_says_it_is_not_the_package(package, capsys):
    folder, ledger = package
    (folder / "PARALLEL.view.json").unlink()
    code, out = outcome(folder, ledger, capsys, "--view", "PERSP")
    assert code == 0 and out["scope"] == "single" and out["status"] == "verified" and "不代表整包" in out["note"]
    assert outcome(folder, ledger, capsys, "--view", "PARALLEL")[0] == 1


@pytest.mark.parametrize("name,data", [("PERSP.png", b"broken"), ("PERSP.view.json", b"{"), ("PERSP.view.json", b"[]"), ("measured.json", b"{}"),
                                       ("PERSP.view.json", b'{"format":"archflow-view-export/1","host":"rhino","description":{"image_size":null}}')])
def test_broken_files_are_reported(package, capsys, name, data):
    folder, ledger = package
    (folder / name).write_bytes(data)
    code, out = outcome(folder, ledger, capsys)
    assert code == 1 and out["status"] != "complete"


def test_old_ledger_without_file_digests_is_pending(package, capsys):
    folder, ledger = package
    rows = intake.read(ledger)
    del rows["files"]
    ledger.write_text(json.dumps(rows), "utf-8")
    code, out = outcome(folder, ledger, capsys)
    assert code == 1 and out["status"] == "pending"
