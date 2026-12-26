# -*- coding: utf-8 -*-
"""在 Rhino 中生成自制住宅，导出透视和平行两张视口图及说明。

只能在空白文档里运行，步骤见 Export.md。写法兼容 Rhino 7 的 IronPython 2.7 和 Rhino 8、9 的 Python 3。
尚未在真实 Rhino 中运行过。
"""
import datetime
import hashlib
import json
import os

import clr
clr.AddReference("System.Drawing")
import Rhino
import System
import System.Drawing

TOOL = {"name": "archflow-export-rhino", "version": "0.1"}
# 自制住宅，毫米，每项为一个长方体的两个对角。门洞在南墙 x 2700 到 3600，左右不对称
BOXES = [
    ((0, 0, 0), (2700, 200, 5800)), ((3600, 0, 0), (11400, 200, 5800)), ((2700, 0, 2100), (3600, 200, 5800)),
    ((0, 9400, 0), (11400, 9600, 5800)), ((0, 200, 0), (200, 9400, 5800)), ((11200, 200, 0), (11400, 9400, 5800)),
    ((0, 0, 5800), (11400, 9600, 6000)),
]
# 与 W710-Prep 的 projection.csv 相同
POINTS = [(u"A1 西南地面角", (0, 0, 0)), (u"A2 东南屋顶角", (11400, 0, 6000)),
          (u"A3 门洞顶角", (3600, 0, 2100)), (u"A4 西北屋顶角", (0, 9600, 6000))]
EYE, AIM = (-8700, -14400, 13000), (5700, 4800, 3000)
LENS = 24.0  # 毫米，四点都在图内。默认透视视口是 50，会截掉 A1
VIEWS = [("PERSP", "perspective", "perspective"), ("PARALLEL", "parallel", "axon")]


def point(p):
    return Rhino.Geometry.Point3d(p[0], p[1], p[2])


def numbers(v):
    return [v.X, v.Y, v.Z]


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def write(folder, name, data):
    with open(os.path.join(folder, name), "wb") as f:
        f.write(json.dumps(data, indent=1, sort_keys=True).encode("ascii"))


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def aim(viewport, kind):
    viewport.SetCameraLocations(point(AIM), point(EYE))
    if kind == "perspective":
        require(viewport.ChangeToPerspectiveProjection(True, LENS), u"无法切换到透视")
    else:
        require(viewport.ChangeToParallelProjection(True), u"无法切换到平行投影")
    # 切换投影可能移动相机，所以再设一次
    viewport.SetCameraLocations(point(AIM), point(EYE))
    viewport.CameraUp = Rhino.Geometry.Vector3d(0, 0, 1)
    if kind == "perspective":
        # 文档写明视口原本就是透视时会忽略上面的镜头参数，所以单独设置并读回
        viewport.Camera35mmLensLength = LENS
        require(abs(viewport.Camera35mmLensLength - LENS) < 1e-6, u"镜头没有设成功，请检查视口投影是否锁定")
    if kind == "parallel":
        box = Rhino.Geometry.BoundingBox(point((0, 0, 0)), point((11400, 9600, 6000)))
        require(viewport.ZoomBoundingBox(box), u"无法缩放到住宅")


def describe(doc, viewport, name, kind, view_type, batch, model_sha256):
    """只读回宿主的实际值，不写预设值。"""
    info = Rhino.DocObjects.ViewportInfo(viewport)
    if viewport.IsTwoPointPerspectiveProjection:
        actual = "two_point"
    else:
        actual = "perspective" if viewport.IsPerspectiveProjection else "parallel"
    require(actual == kind, u"投影类型没有设成功")
    return {
        "rhino_version": str(Rhino.RhinoApp.Version), "exporter": TOOL, "view_name": name, "view_type": view_type,
        "source_model_sha256": model_sha256, "export_batch": batch, "variant_id": None,
        "image_size": {"width": viewport.Size.Width, "height": viewport.Size.Height}, "projection": actual,
        "model_unit": doc.ModelUnitSystem.ToString(), "camera_location": numbers(viewport.CameraLocation),
        "camera_direction": numbers(viewport.CameraDirection), "camera_up": numbers(viewport.CameraUp),
        "frustum": {"left": info.FrustumLeft, "right": info.FrustumRight, "bottom": info.FrustumBottom,
                    "top": info.FrustumTop, "near": info.FrustumNear},
        # CameraAngle 是较小视角的一半。run 已要求横向视口，所以就是纵向半角
        "half_vertical_angle": info.CameraAngle if actual == "perspective" else None,
    }


def run(folder):
    doc = Rhino.RhinoDoc.ActiveDoc
    require(os.path.isdir(folder) and not os.listdir(folder), u"请选择一个已存在的空文件夹")
    require(doc.Objects.Count == 0, u"请在空白的新文档中运行，以免改动已有模型")
    view = doc.Views.ActiveView
    viewport = view.ActiveViewport
    size = viewport.Size
    require(size.Width > size.Height, u"请把视口调成横向")
    mode = Rhino.Display.DisplayModeDescription.FindByName("Shaded")
    require(mode is not None, u"找不到 Shaded 显示模式")

    doc.AdjustModelUnitSystem(Rhino.UnitSystem.Millimeters, False)
    for a, b in BOXES:
        doc.Objects.AddBrep(Rhino.Geometry.Box(Rhino.Geometry.BoundingBox(point(a), point(b))).ToBrep())
    model = os.path.join(folder, "house.3dm")
    # 不用 WriteFile：它会把当前文档改名为 house.3dm，之后误存会改掉已登记的模型
    require(doc.Write3dmFile(model, Rhino.FileIO.FileWriteOptions()), u"模型没有保存成功")
    model_sha256 = digest(model)
    batch = datetime.datetime.utcnow().strftime("RH-%Y%m%dT%H%M%SZ")
    viewport.DisplayMode = mode

    registrations = {"files": {"house.3dm": model_sha256}}
    for name, kind, view_type in VIEWS:
        aim(viewport, kind)
        view.Redraw()
        shown = [viewport.WorldToClient(point(p)) for _, p in POINTS]
        require(all(0 <= p.X <= size.Width and 0 <= p.Y <= size.Height for p in shown), u"有定位点落在图外")
        capture = Rhino.Display.ViewCapture()
        capture.Width, capture.Height = size.Width, size.Height  # 与视口同尺寸，避免视锥改变
        capture.DrawAxes = capture.DrawGrid = capture.DrawGridAxes = capture.TransparentBackground = False
        bitmap = capture.CaptureToBitmap(view)
        require(bitmap is not None, u"截图失败")
        image = os.path.join(folder, name + ".png")
        bitmap.Save(image, System.Drawing.Imaging.ImageFormat.Png)
        write(folder, name + ".view.json", {
            "format": "archflow-view-export/1", "host": "rhino",
            "description": describe(doc, viewport, name, kind, view_type, batch, model_sha256),
            "world": [{"label": label, "world": list(p)} for label, p in POINTS],
            # 宿主自己算出的位置，只作对照，不能当作图上量得的定位点
            "host_points": [[p.X, p.Y] for p in shown],
        })
        registrations[name] = {"ref": batch + "/" + name, "sha256": digest(image), "view_name": name, "export_batch": batch,
                               "registered_at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")}
        registrations["files"][name + ".view.json"] = digest(os.path.join(folder, name + ".view.json"))
    write(folder, "registration.json", registrations)
    write(folder, "measured.json", dict((name, dict((label, None) for label, _ in POINTS)) for name, _, _ in VIEWS))
    print("OK " + batch)


if __name__ == "__main__":
    target = os.environ.get("ARCHFLOW_EXPORT_DIR")
    if not target:
        import rhinoscriptsyntax
        target = rhinoscriptsyntax.BrowseForFolder(message=u"选择空的导出文件夹")
    if target:
        run(target)
