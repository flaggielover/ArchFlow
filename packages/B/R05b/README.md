# R05b · 深度条件图

状态：B 线离线实现，已在云端 Linux 自测，待 A 线在 Windows 复算。**深度来自自制的虚构体块，没有宿主导出，不是 R05b 的正式验收。**

对应条款 W910-03、用例 UC05。基线 main `759b4ba`，契约 [IF 1.0.1](../../../contracts/v1/README.md)，换算规则取自 [PX](../../../docs/management/Phase-02-PoC-Supplement.md)“条件图规则”。未改动契约和 A 线文件。

通过条件：近远方向可核查，相对深度不得标为工程距离。目前只在自制夹具上满足。

**只接收宿主深度通道。** 估计深度要引入新模型权重，按 P3-14 须先批准，本包没有入口。

## 用法

```python
from packages.B.R05b import depth
r = depth.prepare(view, original, source, raw, description, registration, probes, ids, span=None)
errors = depth.recheck(r["control"], r["control_asset"], r["control_png"],
                       view, original, source, raw, description, registration, probes)
```

`view` 与 `original` 是已核验的源视图和导图原件记录。`source` 与 `raw` 是深度文件的归档记录和字节，`registration` 是深度文件自己的预登记，格式同 [R04a](../R04a/README.md)。`probes` 是模型中的已知点，`[{"label", "world"}]`，坐标用相机单位。全部是纯函数，不读写文件，不联网。

|结果|含义|条件图|
|---|---|---|
|`errors` 非空|证据矛盾或输入不可用|无|
|只有 `pending` 非空|证据不全，补齐后重做|无|
|两者都空|通过|有|

PX 规定方向不明不得入组，所以待补时也不给预览图。

## 深度说明

键须全部写出，未知填 `null`。

|字段|说明|
|---|---|
|`view_name`、`export_batch`、`source_model_sha256`、`variant_id`、`image_size`|须与源视图一致。前两项必填|
|`scale`|`metric` 有单位，`relative` 只知先后|
|`unit`、`near`、`far`|灰度两端对应的数值。仅 `metric` 填写，`relative` 须全为 `null`|
|`near_is`|近处是 `white` 还是 `black`|
|`measure`|`z_depth` 沿视线深度，`ray_distance` 到相机的直线距离|
|`curve`|`linear` 灰度与深度成线性，`inverse` 灰度与深度的倒数成线性|
|`invalid_code`|没有打到物体的像素所用编码，没有则为 `null`|

文件只收 PNG：8 或 16 位灰度，或三通道相等的 RGB。尺寸须与源视图原图相同，不得带旋转标记。

## 换算

1. **有单位。** 先还原深度。直线距离按像素中心换成沿视线深度，仅限透视。再取倒数线性归一，近白远黑：`255 × (1/z − 1/far) / (1/near − 1/far)`，四舍五入。
2. **相对。** 不知道零点，不能取倒数，只对灰度线性拉伸并统一为近白远黑。单位、近、远都为 `null`。**两种换算的明暗分布不同，不应混在同一组比较。** `params.transform` 记录用了哪一种。
3. **归一范围。** 缺省取有效内容的最小、最大值。要比较两张图时，用 `span` 给出同一范围。范围没有覆盖全部有效深度就拒绝，不静默截断。
4. **对位。** 沿用源视图的裁切、缩放和留边，取最近像素。插值会在前后物体之间造出不存在的中间深度。
5. **掩膜。** 有效处 255，无效像素和留边为 0，条件图对应处填黑。最远的有效像素也是黑色，所以须用掩膜区分。IF 没有掩膜的字段和文件角色，因此单独返回字节，像素摘要写进 `params`。

**条件图不能用来量距离。** 记录里的 `metric`、`unit`、`near`、`far` 说明原始深度的单位和归一范围，图上灰度与距离不成线性。IF 没有字段说明这一点，按线性去读会读错。

## 探针

光看灰度无法知道方向是否正确，所以要求至少 4 个不同位置的已知点。程序用相机把点投到图上，再与该处深度比较。

- **有单位**：该处 3×3 邻域内应有对应数值，允许差一级灰度。单位写错、近远端填错、直线距离冒充沿视线深度都会被拒绝。
- **相对**：只比较先后次序。
- **探针须能分辨方向。** 程序把深度图左右、上下、旋转 180 度和黑白颠倒后各试一次，若仍然通过，说明这组点证明不了方向，记为待补。
- 选可见墙面、屋顶或地面的中部，不要选被遮挡的点或轮廓线上的点。轮廓处邻域跨越前后物体，判断会变松。

**查不出的偏差。** 不足一级灰度的误差，以及相机的微小移动，例如 W710-Prep 的 C06 只移动 1 mm。8 位深度在 75 m 范围内一级约 0.3 m，建议导出 16 位。

## 拒绝的错配

|情况|错误码|
|---|---|
|批次、视图名、模型、变体或尺寸与源视图不同，把导图当深度图|`CONTROL_MISMATCH`|
|探针不符：镜像、旋转、近远颠倒、单位或标度错误|`CONTROL_MISMATCH`|
|相对深度写了单位或数值，有单位的深度没写单位|`SCALE_UNKNOWN`|
|源视图未核验|`STATE_INCONSISTENT`|
|文件与记录或登记摘要不符|`DIGEST_MISMATCH`|
|跨项目|`PROJECT_MISMATCH`|
|没有许可、已到期或撤回|`AUTH_DENIED`|

## 共用部分

`packages/B/R04a/control.py` 由 R05a 和 R05b 共用。它是单独一个提交，两个分支都含同一提交，按任意顺序合并都不会冲突。

## 核对方法

仓库根目录，使用 CI 锁定环境：

```bash
python -B -m pytest -q -p no:cacheprovider packages/B/R05b
```

2026-12-24 在 Linux、Python 3.13.18、NumPy 2.5.5 上 63 项通过，产出的记录也交给 `check.py` 核过。已核对 W710-Prep 的 `projection.csv` 深度列，以及 `pixels.csv` 的正确、镜像、平移三列，结论与 `edge-depth.csv` 相同。

比较像素，不要比较 PNG 文件摘要。

## 宿主未验

1. Rhino 深度通道的导出方式、位数、近远颜色，以及灰度与深度是线性还是倒数关系。没有核实前 `curve`、`near_is` 应填 `null`，结果为待补。
2. SketchUp 能否导出深度通道。不能时该来源的深度臂记缺测。
3. 没有打到物体的像素用什么编码。
4. 真实模型的探针误差。
