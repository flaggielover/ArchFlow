# ArchFlow

ArchFlow 面向住宅平面设计与空间形态表达，计划在同一 Web 平台连接多模态理解、可控图像生成、CAD、参数化建模、三维展示与设计教学。

A multimodal AI-powered platform for architectural design, parametric modeling, CAD processing, and spatial visualization.

项目周期为 2026-11-02 至 2027-05-09。内部冲刺目标为 2027-01-04 前完成第 1–10 周任务。目前进入 Phase 2 前置规划，尚未开始正式编码。

**状态为有条件交付。** 2026-12-23 第一轮整改已将五行转录拆为 33 条，工程定义自检通过。P1-01 的学校原件复核仍为 PARTIAL。尚无业务代码、产品演示、宿主联调或教学实证。Phase 1 整改经独立复审后已合并。技术方案未冻结，本轮规划另待独立复审。

## Phase 2 前置规划

[第 3–10 周计划](docs/management/Phase-02-Plan.md)保留原周次。[30 条排期](docs/management/Phase-02-Schedule.csv)按单人每日净 4 小时试排，拟在 2027-01-04 前交付 5 项设计与资料，另 25 项顺延。日期和工时待负责人确认。未将任何计划项记为已验收。

先核对[资源与门禁](docs/management/Phase-02-Gates.md)，再看[架构与接口](docs/architecture/Phase-02-Architecture.md)和[自检及复审入口](docs/management/Phase-02-Review.md)。学校原件须在仓库外核对。

## 第一轮复核入口

[逐周对照表](docs/requirements/Weekly-Coverage.csv)直接映射 40 条需求，另有 32 条的校方周次待核。全部 72 条需求关联 29 个用例。第 5–6 周 Web 基础层独立验收，第 7–8 周分别验证 SketchUp 与 Rhino 导图，第 9–10 周追踪 GH 变体至输出。文件中第 3–10 周均是将来验收条件。

查阅[五份研究处置记录](docs/research/Evidence-Review.md)和[几何实验设计](docs/research/Geometry-Study.md)。已收录 36 篇文献、62 个公开实现候选、28 项技术路线，另列 7 个商业产品。资料覆盖与实测资格分开。

## 审阅入口

1. 阅读[前期调研与需求分析报告](docs/management/Phase-01-Report.md)、[验收记录](docs/management/Phase-01-Acceptance.md)与[执行日志](docs/management/Phase-01-Execution-Log.md)。
2. 从[来源](docs/management/Source-Register.md)核对[基线](docs/requirements/Requirements-Baseline.md)和[追踪矩阵](docs/requirements/Requirements-Traceability-Matrix.csv)，再查[业务分析](docs/requirements/Domain-Analysis.md)、[用例](docs/requirements/Use-Cases.md)和[功能规格](docs/requirements/Functional-Requirements.md)。
3. 对照[候选技术](docs/research/Technology-Survey.md)、[论文综述](docs/research/Literature-Review.md)、[文献库](docs/research/Literature-Library.csv)、[BibTeX](docs/research/References.bib)、[开源调查](docs/research/Open-Source-Landscape.md)和[项目矩阵](docs/research/Project-Evaluation-Matrix.csv)。
4. 结合[范围](docs/requirements/Project-Scope.md)、[信息流](docs/architecture/Information-Flow.md)和[风险](docs/management/Risk-Register.md)审查后续验证建议。

本仓库公开可见，未授予开源许可。学校原件不得入库。请遵循[协作规则](AGENTS.md)，通过[证据复核模板](.github/ISSUE_TEMPLATE/evidence.md)登记差异。
