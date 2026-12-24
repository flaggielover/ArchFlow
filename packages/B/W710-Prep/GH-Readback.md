# GH 单变量解算与读回 · 离线核对用例

状态：B 线准备资料，待 A 线独立复算。基线 main `3cebd77`，契约 [IF 1.0.1](../../../contracts/v1/README.md)。

**没有打开过 Rhino 或 Grasshopper。** 预期几何是算术结果，读回记录是手写的，每条都标了 `origin: synthetic`。本资料不能作为 R06b、R06c 或 HOST 的验收证据。

[工作包清单](../../../docs/management/Phase-02-Packages.csv)规定 R06b 须等 HOST。所以这里只有说明和 CSV，不建 `packages/B/R06b/`，不交付 `.gh` 文件，也不写宿主脚本。

## 已有的和补上的

|内容|已有|本次补充|
|---|---|---|
|参数格式、范围、单位|R06a，含边界与非法值|不重复|
|轴线、标高、参数摘要|`gh-variant.csv` 的 G0 至 G7|只改进深、跨数变化、小数层高、上下限、进深调换，共 6 例|
|可在 Rhino 里量的几何|无|`gh-solve.csv`，每例给出轴线端点、层轮廓、体块对角和应当变化的几何|
|解算状态与读回判定|无|`gh-readback.csv`，31 条|
|原生组件与接线|无|`gh-components.csv`，28 个组件实例，14 种|
|IF 对解算状态、宿主版本的检查|只查过定义摘要变化（I25）|`gh-if101.csv`，6 条|

CSV 的编码和读取方法同 [README](README.md)。

## 最小组件清单

只用原生组件，不装插件，不用脚本组件。`wires` 列写成 `输入端<来源昵称.输出端`，多条用分号隔开。端口名是便于阅读的写法，可能与界面上的缩写不同。

|用途|组件|个数|
|---|---|---|
|输入|Number ×3、Integer ×1|4|
|常数 0|Number|1|
|轴线位置与总长|Mass Addition ×2、Merge ×2|4|
|标高与总高|Series、Addition、Multiplication|3|
|点|Construct Point|7|
|几何|Line ×2、XY Plane、Rectangle、Box 2Pt|5|
|读回|Curve ×3、Brep ×1|4|

三处取舍：

- **输入用参数组件，不用滑块。** 官方文档写明 [SetSliderValue](https://developer.rhino3d.com/api/grasshopper/html/M_Grasshopper_Plugin_GH_RhinoScriptInterface_SetSliderValue.htm) 遇到越界值会截断。截断后的几何与截断值自洽，只看模型查不出来，见 P02。
- **层轮廓用 Rectangle 加 XY Plane，不用 Rectangle 2Pt。** 后者的[基准平面默认是 WorldXY](https://discourse.mcneel.com/t/strange-deconstruct-of-a-rectangle-2pt/59834)，各层可能都落在 Z=0，见 D04。
- **体块单独由总高生成，不从标高取。** 这样层数接错时，两处读数会互相矛盾。

`name_source` 列区分名称依据。“Primer 附录有条目”指在 [Grasshopper Primer 附录](https://modelab.gitbooks.io/grasshopper-primer/content/appendix/A-1/0_index-of-components.html)中查到了同名组件。其余名称凭一般使用知识填写，**没有查到官方条目**，请 A 在画布上搜索确认。若名称或端口不同，以宿主为准并回传。

## 判定次序

判定一条读回记录时，按下面的次序检查，报第一个问题。

**单版是否解算成功**

|次序|检查|错误码|
|---|---|---|
|1|求解器已启用|`HOST_FAILED`|
|2|文档状态为 [PostProcess](https://developer.rhino3d.com/api/grasshopper/html/T_Grasshopper_Kernel_GH_ProcessStep.htm)，即已完成且之后没有改动|`HOST_FAILED`|
|3|没有缺失组件|`COMPONENT_MISSING`|
|4|没有错误或警告|`HOST_FAILED`|
|5|运行前后定义文件的 SHA-256 相同|`DIGEST_MISMATCH`|
|6|Rhino 文档单位为 mm。GH [沿用 Rhino 的单位](https://modelab.gitbooks.io/grasshopper-primer/content/1-foundations/1-1/3_talking-to-rhino.html)|`PARAMETER_INVALID`|
|7|四个输入的读回值与请求逐项相等，含列表顺序。依次查开间、进深、层高、层数|`PARAMETER_INVALID`|
|8|几何与 `gh-solve.csv` 相符。依次查 `x_lines`、`y_lines`、`levels`、`mass`|`HOST_FAILED`|

比较几何时，线的先后和起止方向不计，**个数必须相等**，坐标容差建议 0.001 mm。真实宿主的容差须实测后再定。

**两版能否作单变量对照**

两版都要先解算成功。再依次核对定义摘要、Rhino 版本、GH 版本、几何来源（GH 或烘焙物件）是否相同，最后核对读回的输入恰有一项不同。任何一条不成立都报 `COMPARISON_INVALID`。对照时用**读回值**，不用请求值。

表中的错误码都是 IF 已有的。失败时写入 `solve.error`，`stage` 为 `host`，并按 [R15a](../R15a/Architecture.md) 保留上一个有效变体。

## 值得先看的几条

- **没有报错不等于算对。** P01 的参数根本没有写进去，几何自洽，GH 也不会报错。只有读回输入值才能发现。
- **包围盒不够。** D07 忘了清掉上一版烘焙物件，D08 跨数取少，体块都正确，要数轴线个数。
- **请求只改一项，实际可能改了两项。** P05 残留了上一次的层数，`changed_parameters` 照请求填写仍然看似正确。
- **不能把参数存进 `.gh`。** 存一次，定义摘要就变了，两版不能再配对，见 C02 和 S07。
- **改回基准也要跑一次。** B07 应与 B01 完全一致，用来证明没有残留状态。它本身不是变体对照。

## IF 1.0.1 的情况

`gh-if101.csv` 的列与 `if101-replay.csv` 相同。J01 至 J05 都被 IF 放行：变体求解失败、尚未求解、基准失败、Rhino 版本不同、组件清单不同时，已核验的视图仍可引用它。J06 被 IF 拒绝。

建议由 R06b、R06c 和 R18a 在配对时检查。这不等于契约有错，本包不提契约变更。IF 也没有字段保存警告、文档单位和读回的几何，R06b 需要另附日志。

## A 线获准宿主操作后怎样用

1. 新建毫米单位的空白文档，按清单搭好定义，默认值设为 G0。保存一次，记下 SHA-256。
2. 记录 Rhino 与 GH 的完整版本。原生组件统一登记为一项 Grasshopper，不留空数组，以免分不清“没有插件”和“没有检查”。
3. 依次跑 G0、G1、G8、G2、G3、G9、G10、G11、G12、G13，最后再跑 G0。每次只相对 G0 改动，改完立即读回，不保存定义。
4. 读回四个输入和四个 `OUT_` 参数，填成与 `readback_json` 相同的结构，`origin` 改为 `host`。
5. 至少对 G0 和 G1 另做一次烘焙并量取。烘焙前清空旧物件，与 GH 读回分开记录。
6. 再做三次故意出错：关闭求解器、把文档改成米、断开 Series 的输入。确认判定会拒绝。

## 待宿主核实

|事项|为什么重要|
|---|---|
|Mass Addition 的部分和是否从第一个数开始，不含 0|若已含 0，会多一条重复轴线，Merge 应去掉|
|Merge 后两个来源是否在同一分支|不同分支会改变轴线条数|
|Rectangle 的 X、Y 输入接数字时，是否从 0 到该值|若以原点为中心，轮廓会偏半个总宽|
|用脚本写入参数的方法|[Compute 源码](https://github.com/mcneel/compute.rhino3d/blob/f7c4be13857d3543b6d4130f4646fe311d7c22f2/src/compute.geometry/GrasshopperDefinition.cs)先清空参数并设为过期，再写入临时数据，然后用 `NewSolution(false)` 求解。[参数为真时会重算全部对象](https://developer.rhino3d.com/api/grasshopper/html/M_Grasshopper_Kernel_GH_Document_NewSolution_1.htm)，我推断临时数据可能被默认值覆盖|
|缺组件时占位符的表现，以及 `PostProcess` 是否照常出现|官方页面只说会[保留位置和接线](https://www.rhino3d.com/features/grasshopper/placeholders)|
|只读打开或求解是否会改写 `.gh`|决定摘要能否直接比较|

## 复算

请按上面的规则自行编写，不要读回预期列。

B 线自查：几何由生成脚本直接累加得出，另一份脚本改按 `gh-components.csv` 的接线逐个求值，两者相同。连同读回判定和 IF 回放共 108 项相符，环境为 Linux、Python 3.13.18。求值时假定上表前三项成立，所以这只说明**接线表与预期自洽**，不能证明 GH 真的这样运行。两份脚本都由 B 编写，不算独立验证。
