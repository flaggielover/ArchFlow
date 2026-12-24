# R04b · SketchUp 导图适配

状态：B 线离线实现，已随 #42 合入 main，A 线在 Windows 复算通过。**没有运行过 SketchUp，不是 R04b 的宿主验收。**

对应条款 W78-03、用例 UC04。契约 [IF 1.0.1](../../../contracts/v1/README.md)，未改动契约和 A 线文件。

通过条件：透视和正投影分别保留相机类型，未知字段显式为空。目前只在自制夹具上满足。

摘要、EXIF、归一、正逆映射和定位点核验都用 [R04a 的共用模块](../R04a/README.md)，规则和四种结果见那里。本目录只有 SketchUp 的字段换算、[导出脚本](Export.md)和测试。

## 场景说明

键须全部写出，未知填 `null`。漏写键会被拒绝，不当作 `null`。

|字段|来源|说明|
|---|---|---|
|`perspective`|`perspective?`|`true` 透视，`false` 平行|
|`is_2d`|`is_2d?`|两点透视或照片匹配|
|`eye`、`target`、`up`|同名方法|长度按英寸取数值，定位点的 `world` 也用英寸|
|`fov`、`fov_is_height`|`fov`、`fov_is_height?`|仅透视填写，度|
|`height`|`height`|仅平行填写，英寸|
|`aspect_ratio`|`aspect_ratio`|0 表示跟随视口|
|`viewport_size`、`image_size`|导出程序|视口与导出图的像素宽高|
|其余|导出程序|版本、导出工具、场景名、批次、模型摘要、视图类型|

字段含义依据 [SketchUp Camera 文档](https://ruby.sketchup.com/Sketchup/Camera.html)。

## 处理规则

- **相机整体为空，投影类型仍保留。** IF 的相机只能整体为 `null`。缺少任一相机字段，相机记为 `null`，`projection` 照写，原因写入 `verification.reason`，状态为 `pending`。
- **不适用与未知分开。** 透视填了平行高度，或平行填了视角，属于自相矛盾，直接拒绝。
- **横向视角换算为纵向。** `fov_is_height` 为假时，按导出图长宽比换算。误把横向当纵向，四个定位点会对不上。
- **长宽比不同时不推定。** 相机或视口的长宽比与导出图相差超过 1 像素，可能有遮幅，相机记为未知。
- `variant_id` 固定为 `null`，这是 IF 的规定。

## 宿主未验

以下只能由 A 线在 SketchUp 中核实：

1. 导出尺寸与视口长宽比不同时，图像是加遮幅还是改变视野。目前一律记为未知。
2. 横向视角换算用导出图还是视口的长宽比。两者相同时没有区别。
3. 实际导出的 PNG 是否带透明底、色彩配置，以及定位点误差。
4. 导出脚本 `export_sketchup.rb` 能否运行，见 [Export.md](Export.md)。

## 核对方法

仓库根目录，使用 CI 锁定环境：

```bash
python -B -m pytest -q -p no:cacheprovider packages/B/R04a packages/B/R04b
```

2026-12-24 在 Linux、Python 3.13.18、Pillow 13.0.0 上，本包 38 项通过，R04a 77 项通过。已核对 `projection.csv` 的 SketchUp 行和 `host-camera.csv` 的 H3、H4、H5。

Windows 复算由 A 线 Codex 直接回传（2026-12-24）：#42 和 main `759b4ba` 各跑通 349 项。项数含仓库其他测试。没有验真实宿主，也不代表负责人签收。
