# R04a · Rhino 导出与离线核对

状态：脚本已写好，**从未在真实 Rhino 中运行**。自测使用手写替身，只能证明字段和文件格式衔接得上。待 A 线在获准的宿主中运行。

脚本在空白文档里生成一栋自制住宅（11400 × 9600 × 6000 mm，门洞偏在南墙一侧），导出透视和平行各一张图。相机位置和四个定位点沿用 [W710-Prep](../W710-Prep/README.md)，视角与缩放以宿主读回值为准，因此像素坐标不与该表相同。

## 步骤

1. 新建空白文档，视口调成横向。文档里有任何物件时脚本会拒绝运行。
2. 建一个空文件夹，可用环境变量 `ARCHFLOW_EXPORT_DIR` 指定，否则运行时弹窗选择。
3. 用 `RunPythonScript`（Rhino 7）或 `ScriptEditor`（Rhino 8、9）运行 `export_rhino.py`，成功时输出 `OK` 和批次号。
4. **立即**把 `registration.json` 复制到独立台账。以后核对都用台账里的那份，不用导出文件夹里的。它登记了两张图、两份视图说明和模型文件的摘要。
5. 在两张 PNG 上量出四个定位点，填入 `measured.json`。左上角为原点，像素 i 覆盖 `[i, i+1)`，所以像素中心要加 0.5。没量的留 `null`。
6. 在仓库根目录、CI 锁定环境中运行：

```bash
python -B -m packages.B.R04a.intake <导出文件夹> <台账中的 registration.json>
```

默认核对**整包**，全部成立时 `status` 为 `complete`，退出码为 0。加 `--view PERSP` 只核**单图**，结果不代表整包齐全。命令只读文件并打印结果。

透视固定用 24 mm 镜头。镜头设不上，或有定位点落在图外时，脚本会报错停止，此时换一个空文件夹重来。

脚本不联网，会改动当前文档的单位、显示模式和相机，不保存或关闭原文档，只在所选文件夹写入文件。用完直接关闭文档，不保存。

## 怎样看结果

|整包状态|含义|
|---|---|
|`complete`|两张图都为 `verified`，且同宿主、同版本、同批次、同模型；透视和平行各一；模型文件、视图说明与台账摘要一致；宿主对照点无异常|
|`pending`|缺文件、缺登记、缺宿主对照点，或对照点偏差过大待人工核查|
|`rejected`|两图的批次或模型不同，文件与台账或模型摘要不符，或单图被拒|

|单图字段|含义|说明了什么|
|---|---|---|
|`status`|四种结果，见 [README](README.md)|只看这一张图。1 像素容差按 1024 归一图计算|
|`host_vs_if_px`|宿主自己算出的点位，与按 IF 相机算出的点位相差多少原图像素|字段换算是否正确。没有可用数据时为 `null`，不是 0|
|`host_check`|`near`、`needs_review` 或 `missing`|后两种都使整包为 `pending`|
|`measured_vs_if_px`|图上量得的点位与 IF 相机相差多少|导出图是否镜像、裁切或变形，也含量点误差|

`needs_review` 的提示线是 2 个原图像素。**这不是验收标准**，只用来提醒人工查看。真实宿主的正常偏差还不知道，须由 A 线实测后另定。

`complete` 也只说明文件和数值对得上，不代表真实宿主验收。

`host_points` 不能抄进 `measured.json`。它没有看过图，抄进去就查不出导出图的错误。

## 依据与待核

|用到的接口|官方文档|待宿主核实|
|---|---|---|
|`ViewportInfo` 的 `Frustum…`|[ViewportInfo](https://developer.rhino3d.com/api/rhinocommon/rhino.docobjects.viewportinfo)|四边是否在近平面量取。公开的 openNURBS（rhino3dm 9.2.0）中成立|
|`CameraAngle`|同上，写明是较小视角的一半|文档没写单位。同类方法 `GetCameraAngles` 的参数名带 `Radians`，rhino3dm 9.2.0 中为弧度|
|`ChangeToPerspectiveProjection`、`Camera35mmLensLength`|同下。前者写明原本就是透视时忽略镜头参数，所以另行设置镜头|读回值是否为 24|
|`WorldToClient`、相机与投影|[RhinoViewport](https://developer.rhino3d.com/api/rhinocommon/type/rhino.display.rhinoviewport/)|高分屏下与截图像素是否一致|
|`ViewCapture`|[ViewCapture](https://developer.rhino3d.com/api/rhinocommon/rhino.display.viewcapture)|同尺寸截图是否保持视锥|

半角与视锥对不上时，相机记为未知，单图和整包都为 `pending`。这时请保留整个文件夹，不要改数值。
