# 第 7–10 周准备 · 导图与条件图测试向量

状态：B 线准备资料。A 线已在 Windows 独立复算 233 项断言，全部通过，由 A 线 Codex 于 2026-12-24 直接回传。向量基线 main `0a501a2`，契约 [IF 1.0.1](../../../contracts/v1/README.md)。

依据[启动契约](../../../docs/management/Phase-02-Start.md)中“第 7–10 周可前移的独立准备”。本目录只有说明和 CSV，没有实现代码。

**数据全部是手写的数值，没有打开过 Rhino、SketchUp 或 Grasshopper，也没有真实导图。不能作为 R04a/b、R05a/b、R06b/c 的宿主验收证据。** “RH”“SU”只表示按该宿主的字段和单位习惯设计的虚构相机。

## 文件

|文件|内容|行数|
|---|---|---|
|`cameras.csv`|4 个基准相机，17 个相机变更及应接受或拒绝|21|
|`projection.csv`|四点从三维到原图、归一图的坐标，以及深度|24|
|`anchor-mutants.csv`|四点遇到镜像、旋转、横纵互换时的误差|20|
|`letterbox.csv`、`letterbox-points.csv`|5 组缩放留边参数，35 个正逆映射点|5、35|
|`host-camera.csv`|宿主原生相机字段换算到 IF 字段|5|
|`pixels.csv`、`edge-depth.csv`|6 行 8 列的灰度与深度，及边缘比较结果|48、3|
|`gh-variant.csv`|改一项、改两项、不改和非法值|8|
|`if101-replay.csv`|在 IF 正例上改字段，记录 `check.py` 的实际结果|28|

另有 GH 解算与读回的离线核对用例和最小组件清单，见 [GH-Readback.md](GH-Readback.md)。那一部分是 2026-12-24 后加的，不在上述 233 项复算范围内。

CSV 为 UTF-8 无 BOM、LF。Excel 直接双击可能显示乱码，请用“从文本导入”或按 UTF-8 读取。检出时换行可能变成 CRLF，应比较字段值，不比较文件摘要。

## 计算规则

**相机。** 右手系，Z 轴向上。C 为位置，T 为目标，W、H 为原图宽高：

```text
f = 单位化(T − C)    r = 单位化(f × up)    u = r × f    d = P − C
z = d·f
透视：s = (H / 2) / tan(vertical_fov_deg / 2) / z
平行：s = H / parallel_height
x = W / 2 + s (d·r)
y = H / 2 − s (d·u)
```

坐标是连续值，左上角为原点，像素 i 覆盖 [i, i+1)。

**归一。** 正变换照 IF：`x' = (x − crop.x) × scaled.width / crop.width + offset.x`，y 同理，横纵系数分别计算。IF 没有规定取整，本向量建议：

1. 比例取 `min(目标宽 / 裁切宽, 目标高 / 裁切高)`。
2. 缩放后尺寸四舍五入，恰为 0.5 时进位。Python 的 `round` 会把 250.5 变成 250，见 N4。
3. 留边先除以 2 向下取整，多出的 1 像素放右侧或下侧。

**深度。** `z_depth` 是沿视线方向的距离，`ray_distance` 是到相机的直线距离，两者不能混用。灰度以 20000 和 40000 mm 为近远界，`255 × (远 − z) / (远 − 近)` 四舍五入，近处为白。近黑则取反向比例。深度单位同相机单位。

**相机是否相同。** 建议先换算单位，再比较投影类型、原图尺寸、位置、`r u f` 三个方向、视角或平行高度。方向容差 1e-9，长度 0.001 mm，角度 1e-9 度。这些容差只适合手写数值，真实宿主的容差要等实测后再定。

**边缘。** 只比较上下、左右相邻像素：灰度差不小于 50 或深度差不小于 0.5，记一条边。这不是 Canny，不能拿来验收 R05a。`probe_mismatches` 是在（行, 列）为 (0,1)、(1,7)、(4,2)、(3,7) 的四个探针处，与 `depth` 列不同的个数。

**GH 单变量。** 参数和规格沿用 [R06a](../R06a/README.md)，摘要由 `parameters` 数组按 RFC 8785 计算。轴线和标高是算术累加，不是 GH 求解结果。`floor_area_m2` 为开间总长 × 进深总长 × 层数。

## 值得先看的几条

- **只看定位点不够。** C06 把相机移动 1 mm，四点最多偏 0.016 像素。C15 让平行相机后退 65 mm，像素完全不动，深度却全部变化。所以固定相机须比较字段，不能只靠 1 像素容差。
- **数值不同也可能是同一相机。** C02 至 C05 和 C17 分别改了单位、目标距离和 up 写法，画面不变，应接受。
- **边缘和深度不等价。** 同一相机下，灰度边 11 条、深度边 13 条，只有 5 条重合。墙面换色只出现在灰度里，前后同色的墙只出现在深度里。
- **总尺寸不够。** G3 只调换中间轴距，总宽仍为 11400 mm，轴线却从 7200 移到 7800。
- **层高改动能在图上核对。** V1 到 V2 只改层高，地面角和门洞角坐标不变，只有两个屋顶角移动。

## IF 1.0.1 覆盖情况

`change_json` 作用在 `contracts/v1/examples/valid.json` 的 `records` 上，路径首段是记录序号。`if101_result` 是 `check.py` 的实际输出，`prep_expected` 是本文建议的结果，`suggested_code` 都取自 IF 已有错误码。

28 例中 13 例两者一致，15 例 IF 放行而本文建议拒绝。**这不等于 IF 有错**：有些检查本来就属于适配器或配对逻辑。本包不提契约变更。

|IF 不检查的内容|向量|建议由谁检查|
|---|---|---|
|两版对照时相机是否相同，相机是否未知|I02 I03 I05|R06c、R18a 配对时|
|四点落在一条斜线上，或只有两个不同位置|I08 I09|R04a/b|
|原图与定位点一起镜像|I10|R04a/b，用已知三维点投影对照|
|定位点落在裁切区或原图之外|I12|R04a/b|
|留边偏 1 像素，恰在容差之内|I13|R04a/b 的归一函数测试|
|深度图内容与视图不符，或近远颜色标反|I21 I22|R05b，用已知深度的探针|
|只允许改一项，定义文件和参数范围不变，且确有变化|I24 I25 I26 I28|R06b、R18a|
|单位改写但实长不变，仍算作变化|I27|R06b，先统一单位再比较|

还有几项没有字段可记，本向量也不覆盖：

- 双点透视、镜头偏移和斜轴测的剪切方向。R04a/b 遇到时应把相机记为未知。
- 相机所对应的原图尺寸与宿主视口不同，例如 SketchUp 设了固定宽高比后出现的遮幅。
- 深度是沿视线距离还是直线距离。IF 只记近远颜色和标度。
- 归一时的取整和插值方法。

EXIF 方向、遮挡、镜头畸变、Canny 实际输出、缩放后的像素值和模型生成效果也不在本次范围内。

## 宿主字段的依据

- SketchUp：[Camera 文档](https://ruby.sketchup.com/Sketchup/Camera.html)写明 `fov` 为度，`fov_is_height?` 表示是否按纵向量取，平行投影的 `height` 为英寸。
- Rhino：[RhinoViewport 文档](https://developer.rhino3d.com/api/rhinocommon/type/rhino.display.rhinoviewport/)给出 `GetCameraAngle` 的三个半角和 `GetFrustum`，但没有写角度单位。H1 按弧度设计，**须在宿主中核实**。

## 复算

A 线请按上面的公式自行编写，不要只读回预期值。坐标容差 1e-6，`ray_distance`、`anchor-mutants.csv` 的误差列和 `max_anchor_shift_px` 只存 6 位小数，用 2e-6，`max_depth_change_mm` 用 2e-5。契约回放在仓库根目录执行：

```python
import csv, json, sys
sys.path.insert(0, "contracts/v1")
import check
ex = json.load(open("contracts/v1/examples/valid.json", encoding="utf-8"))
for r in csv.DictReader(open("packages/B/W710-Prep/if101-replay.csv", encoding="utf-8", newline="")):
    got = check.validate(check.apply(ex["records"], {"change": json.loads(r["change_json"])}), ex["as_of"])
    text = ";".join(f"{a} {b}" for a, b in sorted(set(got)))
    print(r["case"], "一致" if text == r["if101_errors"] else f"不符：{text}")
```

B 线自查：投影和归一的预期值用有理数算出，再由另一份脚本改用 4×4 矩阵和浮点数从 CSV 复算，224 项全部相符。环境为 Linux、Python 3.13.18。

A 线复验（2026-12-24，Windows）：233 项断言通过，IF 回放 28 例一致，并确认上表对应的 15 个缺口。此结论由 A 线 Codex 直接回传，不代表负责人签收。A 的脚本和原始输出不在本目录。宿主仍未验收。
