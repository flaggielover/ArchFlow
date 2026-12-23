# <img src="docs/assets/archflow.svg" width="38" height="38" align="absmiddle" alt=""> ArchFlow

**从建筑设计意图到空间表达。**

ArchFlow 是一项面向住宅设计与建筑教学的软件工程毕业设计。我们计划搭建一个 Web 工作台，让学生和设计者对照原始草图、CAD 平面或参数化模型，核查 AI 生成图中发生的变化。

[English](README.md) · [流程](#设计流程) · [架构](#系统架构) · [研究](#研究方向) · [路线图](#路线图) · [文档](#文档导航)

![庭院住宅的平面图、轴测线框与带庭院树木的剖切效果图](docs/assets/courtyard-house.png)

*庭院住宅 · AI 生成的概念图*

> **Phase 2 前置规划 · 2026 年 12 月 23 日**
>
> [第一阶段调研文档](docs/management/Phase-01-Report.md)已合并，学校原件待核，整体验收仍为部分通过。下文展示设计方案，尚无可运行应用或项目实验结果。

## 设计流程

学生拿着庭院住宅的效果图参加评图。老师喜欢新的木饰面，却发现厨房的窗变成了一扇门。学生有没有改模型？变化是否只出现在生成图里？

要回答这个问题，需要从成图追到生成参数、提示、相机和模型变体，再回到有尺度依据的原始平面。**图像可以提出设计建议，图纸变更必须经过设计者确认。**

![两条设计路径。原始视图和简报用于受控生成，平面图经独立标定和构件复核后交付 DXF。两者保留版本记录。](docs/assets/design-workflow.svg)

### 推敲立面

1. **记录意图。** 明确场地、视角、材料和不可改动的区域。逐项核对多模态模型识别出的门窗，保留原始观测和人工修订。
2. **改变一个参数。** 在 Rhino 与 Grasshopper 中只改层高，固定相机导出 A、B 两版。SketchUp 的透视与正投影视图单独验证。
3. **比较生成结果。** 固定 A、提示和底模，对照无控制、ControlNet 边缘、深度三组。先看窗列与屋顶轮廓，再比饰面效果。
4. **整理评图材料。** 在图上重新描改，发起下一轮生成。分别比较材质、风格、光影和视角。把选定图和标记交给 Illustrator，复开检查字体、链接和裁切。

### 校准平面与场景

单张透视图无法可靠给出门洞宽度。制图从已知长度开始标定，另用第二条尺寸检查畸变。尺度不足时只保留像素草图。确认墙、门窗宿主、房间与通行关系后，再分层导出 DXF，依次做内部审计、另进程读回和目标软件独立复开。

三维设计可以从对象表开始，也可以映射到平面构件。Blender 与 Unreal Engine 分别检查单位、坐标轴、对象和材质。一次移墙可能令旧版图纸与效果图失效，[信息流](docs/architecture/Information-Flow.md)说明了如何回溯。

## 系统架构

[现状审计](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/architecture/Implementation-Audit.md)列出提交、仓库内容与缺失证据。当前没有产品源码、数据库迁移、API 契约文件或运行时依赖清单。

目标架构以本机模块化单体为起点，另设一个执行进程处理推理和文件交换。一个移墙动作牵涉开口、房间与撤销历史，可集中核验后提交。工作台只提交带项目和版本的操作，助手不能直接改图。

|层次|候选技术|拟自主开发的部分|
|---|---|---|
|工作台|TypeScript、Vue|拾取、捕捉、差异叠显和撤销历史|
|应用与执行进程|Python、FastAPI、模型与文件适配器|类型化操作、模型能力核对、任务恢复及约束复验|
|持久化|SQLite、私有文件目录|项目隔离、版本索引、实验记录和恢复机制|

技术选型待评审。[系统边界与十个模块](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/architecture/Target-Architecture.md) · [领域模型与数据交换](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/architecture/Spatial-Model.md) · [设计与助手交互](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/workflows/Design-and-Agent.md)

## 研究方向

三项必须覆盖的应用拓展是 **CAD 辅助制图、AI 三维制景、设计学习助手**。[三个科研方向](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/research/Research-Roadmap.md)可以用同一扇门来解释。

![同一扇门的三步研究示例。先记录两间房的通行关系，再标出生成图中误封的门洞，最后复核保留通道的三维模型。](docs/assets/research-tracks.svg)

1. **理解空间。** 将图纸、模型视图和自然语言对齐。候选建筑空间图 ASG 记录几何、语义、拓扑、约束、置信与来源，是否采纳仍待批准。
2. **保留约束。** 优先研究结构匹配、违反定位和局部修正。每次改动须检查模型能力、授权和影响范围，再按同一规则复验。
3. **支持可编辑成果。** 将确认后的改动映射到 CAD 与三维对象，增量更新关联关系，保留跨版本的人工决定。

[核心算法图与回验路径](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/architecture/Core-Algorithms.md) · [23 项算法规格](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/research/Algorithm-Specifications.md) · [六个优先包与已有研究](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/research/Contribution-Matrix.md)

高级置信校准和自适应 Agent 优化分别冻结。当前优先准备下面的几何研究。

### 这是门洞还是断墙？

![相同宽度的三个缺口。有门扇开启证据时保留通道，参照图显示连续墙时建议修补，证据缺失时交由设计者判断。](docs/assets/door-or-gap.svg)

只看缺口宽度可能把真实门洞封死。[几何实验设计](docs/research/Geometry-Study.md)提出联合检查宿主、方向、投影和通行关系。关键在于**断墙修复率和自动决策覆盖率相近时，能否减少真门洞误封**，同时不增加斜墙变形和开口错挂。

## 评价与复现

[实验协议](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/research/Evaluation-Framework.md)要求按母图划分数据集，登记许可、模型版本、条件、失败和人工修改。几何对照包含原状、距离规则、增加开口符号保护的规则及多证据方法，并分别去掉方向、宿主和转人工机制。

|问题|拟验证方法|
|---|---|
|空间控制有效吗|比较三组控制的开口与轮廓偏移。另对 GPT Image、Nano Banana、Stable Diffusion 建能力档案，按同一简报比较有资格实测的模型|
|能否定位并撤销非预期改动|对比静态文件与浏览器联动复核，记录定位用时、错配和撤销完整性|
|学生能否解释设计取舍|Coze 助手拟引用授权资料、优化提示并给出阶段反馈。获批后以同难度任务、匿名评分分别保留自评、互评和教师意见|

## 路线图

项目周期为 2026 年 11 月 2 日至 2027 年 5 月 9 日。[前十周](docs/requirements/Weekly-Coverage.csv)共 33 条，直接覆盖 40 条需求，另 32 条的正式周次待核。

|周次|重点|交付与核查对象|
|---|---|---|
|1–2|调研与需求|[基线](docs/requirements/Requirements-Baseline.md)、调查及[部分验收记录](docs/management/Phase-01-Acceptance.md)|
|3–4|模型比较和系统设计|同题实测、结构化提示、架构与选型|
|5–6|Web 基础|项目隔离、上传预览、任务、适配器和模板|
|7–8|模型视图迭代|两种来源分别验证、分支恢复与跨模型比较|
|9–10|参数变体与控制|GH 追溯、条件对照、材质风格与光影|

[并行计划与甘特图](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-Plan.md)预计在 2027 年 1 月 4 日前完成 5 项设计与资料，难以实现此前完成全部十周任务的内部目标。基准情景下，第 3–10 周任务排至 2 月 25 日，必做任务和答辩准备排至 4 月 22 日。全量情景排至 5 月 14 日，比原终点晚 5 天。**上述日期均为待批准的估算。**

- **开工前** · [启动条件](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-Start.md) · [工作包与分工](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-Packages.csv) · [早期可行性试验](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-PoC.md) · [资源与门禁](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-Gates.md) · [风险台账](docs/management/Risk-Register.md)
- **复核排期** · [30 条排期](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-Schedule.csv) · [任务依赖](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-DAG.md) · [情景预测](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-Forecast.csv) · [容量与复算](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-Replay.md) · [复审入口](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-Review.md)

正式开发、模型下载、付费调用和教学数据采集仍需另行批准。

## 开始阅读

先看[需求与证据映射](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/requirements/Architecture-Traceability.md)。也可用 Git 获取已合并的基线，评审中的内容请查看相应分支。

```sh
git clone https://github.com/flaggielover/ArchFlow.git
cd ArchFlow
git status --short --branch
git ls-files
```

**配置与质量检查。** 阅读无需密钥、环境变量或模型下载。尚无应用启动脚本、自动化测试入口或 CI 工作流。文档修改可用 `git diff --check` 检查格式，并核对相对链接和 Mermaid 渲染。产品集成另行验收。

## 文档导航

|目录|入口|
|---|---|
|[需求](docs/requirements/)|[72 条需求](docs/requirements/Requirements-Traceability-Matrix.csv)对应[29 个用例](docs/requirements/Use-Cases.md)，包括 59 条必覆盖、9 条待核及 4 条自主候选。另见[业务分析](docs/requirements/Domain-Analysis.md)与[功能规格](docs/requirements/Functional-Requirements.md)|
|[架构](docs/architecture/)|[架构草案](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/architecture/Phase-02-Architecture.md)、[空间结构](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/architecture/Spatial-Model.md)与[核心算法](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/architecture/Core-Algorithms.md)|
|[研究](docs/research/)|[文献综述](docs/research/Literature-Review.md)、[36 篇题录](docs/research/Literature-Library.csv)、[BibTeX](docs/research/References.bib)、[28 条技术路线](docs/research/Technology-Survey.md)、[62 个仓库](docs/research/Project-Evaluation-Matrix.csv)及[另列的 7 个商业产品](docs/research/Open-Source-Landscape.md)，参见[证据处置](docs/research/Evidence-Review.md)|
|[管理](docs/management/)|[来源](docs/management/Source-Register.md)、[执行日志](docs/management/Phase-01-Execution-Log.md)及[验收记录](docs/management/Phase-01-Acceptance.md)|

**追踪示例。** 从周表 `W910-04` 找到需求 `R18a` 和用例 `UC24`，可查一张图如何追到 GH 参数，以及同尺寸但来自错误变体的条件图为何应被拒绝。

## 第三方组件与限制

[候选许可核查](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/architecture/Implementation-Audit.md)列出固定版本的上游许可。几何原语、文件编解码、基础模型和宿主渲染属于复用能力，权重、数据、资产和服务须另查授权。本项目不承担结构安全验算、施工合规认证或任意 DWG 无损编辑。

## 许可

仓库公开可见，尚未授予开源许可。请依照[协作规则](AGENTS.md)，用[证据复核模板](.github/ISSUE_TEMPLATE/evidence.md)报告差异。学校原件、私人图纸、个人信息和凭据留在仓库外。
