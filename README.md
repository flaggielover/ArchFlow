# ArchFlow

ArchFlow 面向住宅平面设计与空间形态表达，计划在同一 Web 平台连接多模态理解、可控图像生成、CAD、参数化建模、三维展示与设计教学。

A multimodal AI-powered platform for architectural design, parametric modeling, CAD processing, and spatial visualization.

项目周期按 2026-11-02 至 2027-05-09 跟踪。PR #1 的工程文档已合并。学校原件尚未逐页核对，Phase 1 总体仍为 PARTIAL。当前仅进行 Phase 2 前置规划，正式开发、模型下载、付费调用及教学采集均未授权。

## 当前决策与里程碑

- **原始目标** 保留 2027-01-04 前完成第 1–10 周的内部目标，学校正式校历待核。按现有依赖和容量无法兑现全部条款。
- **待批准方案** [并行计划和甘特图](docs/management/Phase-02-Plan.md)按三种情景分别估算。基准下节点前预计完成五项设计与资料，节点当天才可能冻结接口。第 3–10 周基准试排至 02-25，必做及答辩准备至 04-22。全量压力情景至 05-14，已越过原终点。这些日期均未获批。
- **开工边界** 先核[冲刺和启动契约](docs/management/Phase-02-Start.md)、[工作包及所有权](docs/management/Phase-02-Packages.csv)、[架构](docs/architecture/Phase-02-Architecture.md)、[资源门禁](docs/management/Phase-02-Gates.md)与[早期试验](docs/management/Phase-02-PoC.md)。负责人须另行决定是否开工。
- **定向复审** 从[整改矩阵](docs/management/Phase-02-Review.md)进入[30 条排期](docs/management/Phase-02-Schedule.csv)、[任务图](docs/management/Phase-02-DAG.md)、[情景日期与最迟启动](docs/management/Phase-02-Forecast.csv)及[工时复算](docs/management/Phase-02-Replay.md)。

## 第一轮复核入口

[逐周对照表](docs/requirements/Weekly-Coverage.csv)直接映射 40 条需求，另有 32 条的校方周次待核。全部 72 条需求关联 29 个用例。第 5–6 周 Web 基础层独立验收，第 7–8 周分别验证 SketchUp 与 Rhino 导图，第 9–10 周追踪 GH 变体至输出。文件中第 3–10 周均是将来验收条件。

查阅[五份研究处置记录](docs/research/Evidence-Review.md)和[几何实验设计](docs/research/Geometry-Study.md)。已收录 36 篇文献、62 个公开实现候选、28 项技术路线，另列 7 个商业产品。资料覆盖与实测资格分开。

## 审阅入口

1. 阅读[前期调研与需求分析报告](docs/management/Phase-01-Report.md)、[验收记录](docs/management/Phase-01-Acceptance.md)与[执行日志](docs/management/Phase-01-Execution-Log.md)。
2. 从[来源](docs/management/Source-Register.md)核对[基线](docs/requirements/Requirements-Baseline.md)和[追踪矩阵](docs/requirements/Requirements-Traceability-Matrix.csv)，再查[业务分析](docs/requirements/Domain-Analysis.md)、[用例](docs/requirements/Use-Cases.md)和[功能规格](docs/requirements/Functional-Requirements.md)。
3. 对照[候选技术](docs/research/Technology-Survey.md)、[论文综述](docs/research/Literature-Review.md)、[文献库](docs/research/Literature-Library.csv)、[BibTeX](docs/research/References.bib)、[开源调查](docs/research/Open-Source-Landscape.md)和[项目矩阵](docs/research/Project-Evaluation-Matrix.csv)。
4. 结合[范围](docs/requirements/Project-Scope.md)、[信息流](docs/architecture/Information-Flow.md)和[风险](docs/management/Risk-Register.md)审查后续验证建议。

本仓库公开可见，未授予开源许可。学校原件不得入库。请遵循[协作规则](AGENTS.md)，通过[证据复核模板](.github/ISSUE_TEMPLATE/evidence.md)登记差异。
