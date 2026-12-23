# 当前架构与证据审计

2026-12-23 · 审计对象为扩写前的 `a7fc791`。本页的文件数和分支状态固定在该快照。查阅[目标架构](Target-Architecture.md)时，请将规划和运行证据分开。

## 01　当前实现

当前没有可画成组件图的运行系统。下图只表示已跟踪文件之间的索引关系。箭头指向可核查的材料，不代表服务调用。

```mermaid
flowchart TD
  subgraph snapshot["a7fc791 · 文档仓库"]
    R["英文 README"] -->|引用| A["四份展示素材"]
    R -->|指向| B["需求基线与追踪主表"]
    B -->|按用例核对| C["功能规格与验收方法"]
    B -->|按条款核对| D["周表与规划草案"]
    R -->|索引| E["研究调查与几何试验设计"]
    D -->|约束| F["架构建议与资源门禁"]
    E -->|提供候选依据| F
  end
  N["仓库中没有产品运行节点或测试报告"]
  snapshot -.->|代码清点结论| N
```

|Git 证据|可复核结论|边界|
|---|---|---|
|`f7978cf` → `9efb9e4`，PR #1|Phase 1 研究与需求文档已合入 main，合并后的树与整改版本一致|[自验收](../management/Phase-01-Acceptance.md)的 P1-01 和总体仍为 PARTIAL，合并不能代替学校签核|
|`e482f7d`，Draft PR #2|[排期](../management/Phase-02-Plan.md)、[架构草案](Phase-02-Architecture.md)、[门禁](../management/Phase-02-Gates.md)和[复审入口](../management/Phase-02-Review.md)已有文本|该提交的范围说明只适用于 PR #2，规划未构成开发授权|
|`a7fc791`，Draft PR #3|35 个跟踪文件。含 README、协作规则、问题模板、编辑和忽略配置、研究与规划文档及四份配图|封面为概念图。未发现应用源码、数据库迁移、API 定义、依赖清单、测试套件、CI 工作流、产品运行记录或单独批准的 ADR|

### 复核方法

从仓库根目录执行。第一条报告当前工作区，后两条固定历史对象。查看 `git log --all --name-only --format=` 可补查本地已获取分支的历史路径。仓库外的个人脚本和学校材料不计入产品。

```sh
git status --short --branch
git ls-tree -r --name-only a7fc791
git diff --stat 9efb9e4 a7fc791
```

|状态|判定标准|本轮使用|
|---|---|---|
|Verified|实现和可复核验证证据同时存在|无产品项。文档可查不等于功能通过|
|Implemented|有可定位的实现，验证不足|无产品项|
|In Progress|有开发中的工作产物|仅架构与排期文档在评审，不计应用开发|
|Planned|已进入设计或交付范围|[十项逻辑职责](Target-Architecture.md)中的基础路径|
|Deferred|研究或可选能力尚未解冻|几何修正试验、联动编辑等，见[研究路线](../research/Research-Roadmap.md)|
|External|能力由外部工具或服务提供|模型推理、宿主求解、文件编解码等，接入仍须验证|

### README 声明如何查证

|声明|依据及核查方法|
|---|---|
|72 条需求、29 个用例|对[需求主表](../requirements/Requirements-Traceability-Matrix.csv)按 ID 去重、用例去重、优先级分组。对照[规格](../requirements/Functional-Requirements.md)，不得按通过数解释|
|33 条周计划、其中 30 条待验|[周表](../requirements/Weekly-Coverage.csv)前两周 3 条已有文档，其余与[排期](../management/Phase-02-Schedule.csv)按条款对照。节点前 5 项、顺延 25 项均为估算|
|36 篇文献、62 个仓库、28 条技术路径|分别查[文献库](../research/Literature-Library.csv)、[项目矩阵](../research/Project-Evaluation-Matrix.csv)、[技术调查](../research/Technology-Survey.md)的 L、O、T 行。[另列的 7 个商业产品](../research/Open-Source-Landscape.md)不计入仓库数|
|三项拓展和研究优先级|[范围](../requirements/Project-Scope.md)、[来源缺口](../management/Source-Register.md)、[本次对照与分歧](../requirements/Architecture-Traceability.md)分别说明工程目标、校方依据与后续建议|
|公开可见、尚未授予开源许可|核查时 GitHub 仓库元数据为 public、license 为空，树中无项目许可文件。参见[更正记录](../management/Phase-01-Execution-Log.md)|

## 第三方候选核对

没有已安装产品依赖可从锁文件审计。下表按项目矩阵中的提交逐份抽查许可原文，链接固定到所查快照。结果只描述候选代码。没有完成传递依赖、商业授权或分发兼容性审查。

|候选及许可证原文|代码许可|复用边界与待查项|
|---|---|---|
|O06 [huggingface/diffusers](https://github.com/huggingface/diffusers/blob/6edb1d812d10133d8f76ffe8c7cd2a823ca63798/LICENSE)|Apache-2.0|候选推理管线，底模与适配权重另查|
|O07 [lllyasviel/ControlNet](https://github.com/lllyasviel/ControlNet/blob/ed85cd1e25a5ed592f7d8178495b4483de0331bf/LICENSE)|Apache-2.0|候选条件控制代码，模型卡与控制权重另查|
|O17 [mozman/ezdxf](https://github.com/mozman/ezdxf/blob/d3c5de9d1202027d7c2fdca87782a48355104866/LICENSE)|MIT|DXF 读写，独立复开与图纸授权另查|
|O19 [shapely/shapely](https://github.com/shapely/shapely/blob/d2ae6305a5e88adfe0815aa4d212a488e7266dd9/LICENSE.txt)|BSD-3-Clause|几何谓词，GEOS 和打包条件另查|
|O30 [mrdoob/three.js](https://github.com/mrdoob/three.js/blob/8a3a51a5cd36721a46be488f0df8030a920fa71f/LICENSE)|MIT|浏览器场景显示，贴图、字体与资产另查|
|O36 [coze-dev/coze-py](https://github.com/coze-dev/coze-py/blob/6b0f4cdfbd5bc6620edde62bb18cf617653d8ef8/LICENSE)|MIT|调用接口，服务条款、地域与数据外发另查|
|O37 [coze-dev/coze-studio](https://github.com/coze-dev/coze-studio/blob/fefb05ff27be1da939612fbf9faf5db62583b8ae/LICENSE-APACHE)|Apache-2.0|自托管备选，模型和部署依赖另查，不能替代指定平台实测|

Rhino、Grasshopper 组件、SketchUp、Illustrator、Blender、Unreal Engine 和托管模型分别核对版本、席位或运行环境、扩展、资产和输出权限。技术资料不能证明账号可调用。采用前按 [Q02–Q06、Q10](../management/Phase-02-Gates.md)复验。Vue、FastAPI 等仍是候选，未固定发布版本。学校任务书、核定方案和完整进度表的真实性与条款差异仍须在仓库外核对。
