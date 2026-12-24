# R04a · Rhino 导图适配（含 R04a/b 共用核验）

状态：B 线离线实现，已随 #41 合入 main，A 线在 Windows 复算通过。**没有运行过 Rhino，不是 R04a 的宿主验收。**

对应条款 W78-04、用例 UC04。基线 main `2870ffb`，契约 [IF 1.0.1](../../../contracts/v1/README.md)，未改动契约和 A 线文件。

通过条件：用带定位点的样例核对方向、长宽比及逆映射，原图不变。目前只在自制夹具上满足。

## 文件

|文件|归属|内容|
|---|---|---|
|`common.py`|R04a、R04b 共用|摘要、PNG、EXIF、归一、正逆映射、投影和定位点核验。不含任何宿主字段|
|`rhino.py`|仅 R04a|视口说明换算为 IF 相机|
|`pair.py`|R04a、R04b 共用|比较两张已核验视图的固定相机和归一参数|
|`export_rhino.py`、`intake.py`|导出与核对|自制住宅的导出脚本和离线核对命令，用法见 [Export.md](Export.md)|
|`fixtures.py`|测试共用|按 [W710-Prep](../W710-Prep/README.md) 的虚构相机画图|
|`test_r04a.py`、`test_pair.py`、`test_export_rhino.py`|测试|共用部分、固定相机比对与 Rhino 部分，最后一项用替身运行导出脚本|

`common.py`、`rhino.py` 和 `pair.py` 是纯函数，不读写数据库，不联网。保存文件和记录由 A 线负责。

```python
from packages.B.R04a import rhino
result = rhino.adapt(asset, raw, description, registration, anchors, ids, target, crop=None)
```

`asset` 是 R16c 的归档记录，`raw` 是原件字节。返回 `source_view`、`normalized_asset`、`normalized_png`、`errors`、`pending`。`normalized_asset` 继承原件的使用权限。

## 四种结果

|结果|含义|例子|标准图|
|---|---|---|---|
|`verified`|证据齐全且一致|四点投影误差都不超过 1 像素|有|
|`pending`|证据不全，补齐后重做|没有预登记，相机未知，定位点不足 4 个或缺三维坐标|有，仅供查看|
|`rejected`|证据互相矛盾|登记摘要不符，镜像，定位点越界或共线|无|
|不产出记录|输入不可用|文件损坏、不是 PNG、无权限、字段缺失|无|

IF 只允许 `verified` 进入生成和配对，所以未知相机不会混入。

## 核验内容

**预登记摘要。** 登记须含编号、摘要、登记时间、视图名和导出批次，时间须早于归档记录的 `created_at`。这样能拦住导入后反填，也能拦住把甲视图的图配上乙视图的说明。登记时间是否属实，仍要靠独立台账保证。

**EXIF。** 先归正方向，再裁切和核对尺寸。八种方向得到的标准图逐像素相同。

**归一。** 按 W710-Prep 的规则取整。先裁切再缩放，否则插值会混入裁切区外的像素。留边与透明处为白色，缩放用 Lanczos。

**正逆映射。** `forward` 与 `inverse` 互逆。留边里的点也能算出原图坐标，但没有意义，所以先用 `locate` 区分 `content`、`padding` 和 `outside`。定位点的报错也区分“在原图之外”和“在裁切区之外”。

**定位点。** 用相机把三维点投影到图上，与图上量得的位置比较，因此能发现镜像、旋转和横纵互换。只比较两组二维坐标做不到这一点。要求至少四个不同位置，不能都在一条直线上，三点共线加一点在外可以。

“不共线”的判据是点集最窄处至少 4 个归一图像素。沿任一轴镜像时，至少一点移动 4 像素，折到横向或纵向不少于 2.8 像素；扣除每点 1 像素的量取误差，仍超过 1 像素容差。1 像素容差是 IF 暂定值，待 Q07。

**本来就能通过的错误。** 相机移动 1 mm 时四点最多偏 0.016 像素，定位点查不出。固定相机的对照须比较字段，见下一节。

## 固定相机比对

```python
from packages.B.R04a import pair
errors = pair.compare_views(view_a, original_a, view_b, original_b)
```

`view` 是源视图记录，`original` 是各自导图原件的归档记录。返回空列表表示两张图可以作固定相机对照。交换两侧，结论不变。

单张图都通过时，两张图的相机仍可能差 1 mm，或裁切差 1 像素，定位点和 IF 都查不出，所以要直接比较字段。

|次序|检查|错误码与位置|
|---|---|---|
|1|每侧格式正确，原件属于该视图，摘要与登记相符|`SCHEMA_INVALID`、`PROJECT_MISMATCH`、`SOURCE_MISMATCH`、`DIGEST_MISMATCH`，位置以 `/a`、`/b` 开头，格式错误除外|
|2|每侧都已核验，相机和投影类型都已知。两侧都未知也拒绝|`COMPARISON_INVALID`，`/a/…`、`/b/…`|
|3|相机数值有效|`PARAMETER_INVALID`，`/a/camera`、`/b/camera`|
|4|同一项目|`PROJECT_MISMATCH`，`/project_id`|
|5|归正 EXIF 后的原图尺寸、相机、裁切、缩放、留边和目标尺寸相同|`COMPARISON_INVALID`，列出全部不同之处|

前三步每侧只报第一个问题，有问题就不再比较两图。

**容差。** 取自 [W710-Prep](../W710-Prep/README.md)，三项分别核验，任一超差即拒绝：

|项目|容差|怎样比较|
|---|---|---|
|位置、平行高度|0.001 mm|统一为毫米。位置按 X、Y、Z 分别比，不是比直线距离|
|右、上、前三个单位向量|1e-9|九个分量分别比|
|纵向视角|1e-9 度|直接比|

- **边界算通过。** 长度和角度按十进制写法精确计算，恰好 0.001 mm 通过，0.0010001 mm 拒绝。若用浮点相减，8700 与 8699.999 之差会略大于 0.001，结果时过时不过。方向含开方，只能保证边界两侧判断正确。
- **方向比长度严得多。** 目标点不动而位置移 0.0005 mm，长度合格，视线却转了约 2e-8，仍会拒绝。这是有意偏严，避免漏放。
- 目标点不直接比较。它沿视线移动不改变画面，只比较由它算出的方向。`up` 同理，长度和等价写法不影响结果。

**只适用离线数值。** 真实宿主读回的相机会有多大误差还不知道，这些容差很可能过严，须由 A 线实测后另定。通过也不代表宿主验收。

**不比较的内容。** 变体、求解状态、模型摘要、宿主版本、视图名和视图类型。这些属于 R06c、R18a，本包没有启动它们。同一条记录与自己比较也会通过，是否为两个不同变体由调用方判断。

## Rhino 视口说明

键须全部写出，未知填 `null`。

|字段|来源|说明|
|---|---|---|
|`projection`|三个 `Is…Projection` 属性|`parallel`、`perspective`、`two_point`|
|`model_unit`|文档单位名|支持毫米、厘米、米、英寸、英尺|
|`camera_location`、`camera_direction`、`camera_up`|同名属性|模型单位。目标点取位置加方向，不用 `CameraTarget`|
|`frustum`|`GetFrustum`|`left right bottom top near`|
|`half_vertical_angle`|`GetCameraAngle`，或横向视口的 `ViewportInfo.CameraAngle`|仅透视使用|
|`image_size`|导出程序|导出图宽高|
|其余|导出程序|版本、导出工具、视图名、批次、模型摘要、变体编号、视图类型|

下列情况把相机记为 `null`，投影类型仍保留：两点透视、视锥不对称、视锥与图的长宽比不同、单位不支持、字段缺失。

## 宿主未验

以下只能由 A 线在 Rhino 中核实：

1. **角度单位和视锥位置。** [RhinoViewport 文档](https://developer.rhino3d.com/api/rhinocommon/type/rhino.display.rhinoviewport/)没有写 `GetCameraAngle` 的单位，[ViewportInfo](https://developer.rhino3d.com/api/rhinocommon/rhino.docobjects.viewportinfo) 的同类方法把参数命名为 `…Radians`，可作旁证。两处都没有说明 `GetFrustum` 的四边在近平面上量取。代码按弧度和近平面假设，要求两者算出的半角相差不超过 1e-6，否则相机记为未知。假设不成立时会得到 `pending`，不会用错相机。
2. 导出图像时，视口与导出尺寸不同会怎样改变视锥。说明应取导出那一刻的值。
3. 实际导出的 PNG 是否带透明底、色彩配置或 EXIF。
4. 真实图的定位点误差，以及 1 像素容差是否合适。
5. 导出脚本 `export_rhino.py` 能否运行，见 [Export.md](Export.md)。

## 核对方法

仓库根目录，使用 CI 锁定环境：

```bash
python -B -m pytest -q -p no:cacheprovider packages/B/R04a
```

2026-12-24 在 Linux、Python 3.13.18、Pillow 13.0.0 上 77 项通过。已核对 `letterbox.csv`、`letterbox-points.csv`、`projection.csv` 的 Rhino 行、`host-camera.csv` 的 H1 和 H2，产出的记录也交给 `check.py` 核过。

`test_pair.py` 是之后增加的，2026-12-25 在同一环境通过，待 A 线在 Windows 复验。W710-Prep 的 `cameras.csv` 17 例全部执行。

跨平台请比较像素或测试结论，**不要比较标准图的文件摘要**，不同构建的 PNG 压缩结果可能不同。

Windows 复算由 A 线 Codex 直接回传（2026-12-24）：#41 跑通 311 项，main `759b4ba` 跑通 349 项，另有 Edge 两轮和 80 个离线联测通过。项数含仓库其他测试。没有验真实宿主，也不代表负责人签收。

## 已知缺口

- 相机未知时一律为 `pending`，没有人工确认方向的入口。IF 允许这类单图标为已核验，本包更严。A 线 Codex 于 2026-12-24 回传同意保留这一做法。
- 不做色彩管理，标准图丢弃色彩配置。16 位灰度图不接收，留给 R05b。
- `adapt` 只核单张图，两版相机用 `pair.compare_views` 比较。同一文件对应两个变体不在本包检查。
- 斜轴测和镜头偏移没有 IF 字段，只能记为未知。
