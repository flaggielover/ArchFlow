# ArchFlow 前期调研与需求分析报告

2026-12-23 · Phase 1 第一轮补证 · 基准 06c23fa · 仅第 1–2 周研究交付

## 一、背景与研究目标

一张建筑效果图可能满足风格提示，却移动了窗洞或改变了开间。把它送到制图、建模和评图环节时，设计者需要说明哪些关系来自源模型，哪些只是推测。本课题聚焦住宅平面设计和空间形态表达，拟在统一 Web 平台让设计者从简报、模型视图和图纸开始探索方案，同时保留可检查的几何与版本证据。

本轮得到三个可检验的问题。空间控制是否能在保持外观变化的同时减少结构偏移？对已有平面的局部几何修正能否避免破坏合法门洞和其他房间关系？保留过程证据的教学工具能否帮助学生解释设计取舍？这些问题尚无项目实验结果。

## 二、需求基线与证据等级

[来源清单](Source-Register.md)中的 S1 与 S6 是执行依据。已读 S4-T 的五行转录，任务书建议稿和可行性讨论稿只见核对稿转述，未取得完整学校原件，无法复核导师原文与三项拓展的正式归属。因此 P1-01 为 PARTIAL。执行说明的 12 个方向全部纳入[矩阵](../requirements/Requirements-Traceability-Matrix.csv)，共 72 条，含 59 条必覆盖、9 条讨论衍生待核和 4 条自主候选。优先级表达范围，验收方法是工程建议。

|工作链|必须保留的交付对象|核查焦点|
|---|---|---|
|UC01–UC03|工具横评、建筑提示模板、图像解释及人工复核|能否从模型断言回到图像证据|
|UC04–UC05|Rhino 和 SketchUp 视图适配、图生图、ControlNet 配对对照|投影、比例与结构变化能否分别解释|
|UC06–UC08|Rhino/GH 变体，材质、风格、光影及视图转换，AI 迭代和 Illustrator 版面|能否重建参数和修改理由|
|UC09–UC11|CAD 图元与拓扑、DXF、Blender 和 UE 场景、Coze 学习助手|暂按三个拓展分组，分别在目标软件和服务中验收|
|UC12|系统实验、教学方案与真实教学实证|批准、对照、匿名评分及局限是否齐全|

### 逐周追踪与验收状态

[逐周对照表](../requirements/Weekly-Coverage.csv)的 33 个条款直接关联 40 条需求，其余 32 条保留在主表，未从前十周转录推断额外周次。工程定义覆盖通过；核签材料仍缺。2027-01-04 是内部冲刺目标。

|周次|条款数|证据范围|
|---|---|---|
|1–2|3|UC29 查调研、边界与资料，本轮只交这些文档及后续规格|
|3–4|7|UC01、UC02、UC15 定义三类工具横评、提示和设计交付，实际横评及选型待开展|
|5–6|7|UC16–UC22 单独验环境、项目、上传、预览、任务、适配和模板，不依赖 UC14|
|7–8|9|UC03、UC04、UC08、UC23 要求两来源分别验证，可恢复版本并跨模型比较|
|9–10|7|UC05–UC07、UC24 区分同底模消融、GH 变体配对和三种表达调整|

UC25–UC28 另行保留自动识别、文字制景、学习反馈及三类评价，不能以手工流程或单次问答充抵。两种制景宿主强制串联待核。

## 三、建筑设计业务与用户

[业务分析](../requirements/Domain-Analysis.md)把概念推演、空间建模、表现、制图和评图分开。学生需要快速试错，制图者需要测量与回退，教师需要可解释的过程。以上是画像假设，尚待访谈。平面图可讨论邻接，立面图可核对窗列，剖面图补充竖向关系，轴测图用于空间沟通。任何单张视图都不能保证恢复完整模型。

例如，使用同一套住宅的轴测图改变立面材质时，应先保存相机和原图，再对照窗列与门洞。回到平面时，用独立的标定图检查房间边界和通行关系。若生成结果把窗改成门，应形成待确认差异，不能直接修改制图对象。该例是设计分析，未作为真实案例计入统计。

## 四、国内外研究与可迁移证据

[文献综述](../research/Literature-Review.md)覆盖 36 篇，均已读摘要，其中 18 篇另核读重点章节，未计全文通读。L01–L05 支持将采样、编辑强度与细化分开。L06–L08 表明空间控制和程序化立面编辑已有研究。L10–L16 涵盖识别、重建、图约束生成和矢量化，比较时必须统一输入和图元表示。L17–L19 区分对象合成、空间规划和资产组装。L20–L23 可指导掩膜、估深及读图，通用模型分数不能外推到建筑图纸。

L24–L25 把设计者负责的约束定义与算法负责的方案搜索分开。国内浙江大学课程案例 L26 中，信息综合的自报评价高于创意及视觉表达，提示问卷需按任务分项。该结果来自具体课程，国际场景生成研究中的用户偏好也不能替代课堂作品质量。后续应补充本校样本与跨校教学研究。

L27 已覆盖异构 AI 平面向 CAD/BIM 的转换，165 例来自筛选后的住宅样本。L28 的扫描输入有轴网与尺寸信息，平均角偏差收窄不能推出所有距离指标都改善。L29 已处理非正交墙和开口。L30 的 HouseDiffusion 对照不能移作原论文结果。L31、L33–L36 进一步区分数据版本、拓扑约束、栅格识别、图生成和工程图层。华沙案例 L32 的 88% 是 22/25 队的反馈，未计入任何项目测量。

## 五、候选技术与开源调查

[28 项技术](../research/Technology-Survey.md)涵盖视觉、生成、几何、专业工具与 Web。图像路线可对照 ComfyUI 节点流和 Diffusers 参数化管线，先检查模型与控制权重兼容。CAD 路线优先验证标定、人工基准和 DXF 往返，再决定自动提取模型。三维路线先通过对象清单核查尺度与资源，避免由渲染外观反推工程实体。

[项目调查](../research/Open-Source-Landscape.md)核对 62 个公开实现候选，累计 22 个抽查源码，7 个商业产品另列。O06、O17、O19、O30、O36 提供可直接评估的管线、文件读写、几何判断、加载和协议接口。O14、O21、O29 需考虑数据域、宿主或资产适配。O01 演示端有使用限制，O32 提供既有的交互参照。各维度按[权重矩阵](../research/Project-Evaluation-Matrix.csv)记录，未知许可兼容性不计分。没有复现或性能排名。

[研究处置与限制](../research/Evidence-Review.md)逐项说明 R1–R5 的采纳与排除。GPT Image、Nano Banana、Stable Diffusion 都已查到官方资料，目前没有确认可实测的模型。FLUX 原生控制更换主干，不能作为独立 ControlNet 消融。Linux Compute 的测试版与授权条件、Coze 发行名、DXF 审计和独立复开也已分别列明。

## 六、系统要求和外部边界

[29 个用例](../requirements/Use-Cases.md)与[功能和质量规格](../requirements/Functional-Requirements.md)规定输入、输出、异常和验收。建议以原件摘要和版本号连接提示、条件、运行记录及编辑差异。关键检查包括中断不损坏原件、跨版本可追溯、未授权请求受阻、资源使用可计量。性能与准确率阈值待实测。详见[信息流](../architecture/Information-Flow.md)。

专业软件负责原生解算、排版、渲染和关卡编辑。平台承担输入检查、坐标变换、工具调用和损失报告。文件适配与宿主自动化分开展示，截图不能证明参数已求解。当前不承诺全量 BIM、任意 DWG 无损处理或施工合规审查。

## 七、创新候选和重叠

|候选|已有工作|拟自主验证的差异|可证伪的比较|
|---|---|---|---|
|几何一致性校验与修正|L14、L16 已涉及共点与关系，L27、L29、O38 已有宿主判断或表示|针对已有平面，区分真门洞与缺边，生成可解释、可拒绝且保护锁定区域的修补差异|原状、距离、混合证据和去弃判消融。匹配修复率和覆盖率，比较门洞误封、斜墙角差和错挂|
|Web 交互式设计|L13 有用户约束输入，O32 有房间重算，O30 可加载三维场景|把提示、底图、平面和场景映射到同一版本链，显示改动影响及冲突|比较静态交接与联动复核的定位时间、失配数和撤销完整性，分开记录加载成本|

[几何比较方案](../research/Geometry-Study.md)按母图隔离开发和留出样本，单列弃判、失败和转人工。若仅靠降低自动覆盖率减少错误，不支持整体改善。创新性仍待系统检索与实验。自主投入应由模块设计、实现差异和验证证据体现，第三方依赖与生成文件另计。

## 八、风险、评价与后续建议

[风险台账](Risk-Register.md)列 23 条风险和 11 项待核决策。首要问题是原件缺口、宿主与接口授权、数据可用性、模型资源和计费边界。按[范围和 PoC 清单](../requirements/Project-Scope.md)先验证宿主与 CAD 基准，再做控制生成和专业交换，最后才考虑扩展验证。当前未启动这些试验。

建议以全部提交次数为运行成功率分母，单列被拒绝、运行失败和输出不可用。几何评价先由人工标注参照和匹配规则，再计算冲突检测的精确率、召回率及误修比例，分母为零时标缺测。教学研究先确认批准和匿名退出规则，再按既有经验分层、使用同难度任务和独立量规，报告评分分歧。未获准或无有效样本时不能给出教学成效结论。

## 九、自验收与引用

结论为有条件交付。详见[验收记录](Phase-01-Acceptance.md)与[执行日志](Phase-01-Execution-Log.md)。技术和项目网页按 T、O 编号在上列清单中逐项定位，论文完整著录如下。机器可读版本见 [BibTeX](../research/References.bib)。

## 参考文献

- L01　Ho, Jonathan / Jain, Ajay / Abbeel, Pieter (2020). [Denoising Diffusion Probabilistic Models](https://arxiv.org/abs/2006.11239). arXiv 2006.11239。
- L02　Song, Jiaming / Meng, Chenlin / Ermon, Stefano (2020). [Denoising Diffusion Implicit Models](https://arxiv.org/abs/2010.02502). arXiv 2010.02502。
- L03　Rombach, Robin / Blattmann, Andreas / Lorenz, Dominik / Esser, Patrick / Ommer, Björn (2021). [High-Resolution Image Synthesis with Latent Diffusion Models](https://arxiv.org/abs/2112.10752). arXiv 2112.10752。
- L04　Meng, Chenlin / He, Yutong / Song, Yang / Song, Jiaming / Wu, Jiajun / Zhu, Jun-Yan / Ermon, Stefano (2021). [SDEdit: Guided Image Synthesis and Editing with Stochastic Differential Equations](https://arxiv.org/abs/2108.01073). arXiv 2108.01073。
- L05　Podell, Dustin / English, Zion / Lacey, Kyle / Blattmann, Andreas / Dockhorn, Tim / Müller, Jonas / Penna, Joe / Rombach, Robin (2023). [SDXL: Improving Latent Diffusion Models for High-Resolution Image Synthesis](https://arxiv.org/abs/2307.01952). arXiv 2307.01952。
- L06　Zhang, Lvmin / Rao, Anyi / Agrawala, Maneesh (2023). [Adding Conditional Control to Text-to-Image Diffusion Models](https://arxiv.org/abs/2302.05543). arXiv 2302.05543。
- L07　Plocharski, Aleksander / Swidzinski, Jan / Musialski, Przemyslaw (2025). [Pro-DG: Procedural Diffusion Guidance for Architectural Facade Generation](https://arxiv.org/abs/2504.01571). arXiv 2504.01571。
- L08　Ma, Haoran (2023). [Text Semantics to Image Generation: A method of building facades design base on Stable Diffusion model](https://arxiv.org/abs/2303.12755). arXiv 2303.12755。
- L09　Ibrahim, Mohamed R. / Musil, Josef / Gallou, Irene (2024). [Generating floorplans for various building functionalities via latent diffusion model](https://arxiv.org/abs/2412.06859). arXiv 2412.06859。
- L10　Kalervo, Ahti / Ylioinas, Juha / Häikiö, Markus / Karhu, Antti / Kannala, Juho (2019). [CubiCasa5K: A Dataset and an Improved Multi-Task Model for Floorplan Image Analysis](https://arxiv.org/abs/1904.01920). arXiv 1904.01920。
- L11　Yue, Yuanwen / Kontogianni, Theodora / Schindler, Konrad / Engelmann, Francis (2022). [Connecting the Dots: Floorplan Reconstruction Using Two-Level Queries](https://arxiv.org/abs/2211.15658). arXiv 2211.15658。
- L12　Nauata, Nelson / Chang, Kai-Hung / Cheng, Chin-Yi / Mori, Greg / Furukawa, Yasutaka (2020). [House-GAN: Relational Generative Adversarial Networks for Graph-constrained House Layout Generation](https://arxiv.org/abs/2003.06988). arXiv 2003.06988。
- L13　Hu, Ruizhen / Huang, Zeyu / Tang, Yuhan / van Kaick, Oliver / Zhang, Hao / Huang, Hui (2020). [Graph2Plan: Learning Floorplan Generation from Layout Graphs](https://arxiv.org/abs/2004.13204). arXiv 2004.13204。
- L14　Shabani, Mohammad Amin / Hosseini, Sepidehsadat / Furukawa, Yasutaka (2022). [HouseDiffusion: Vector Floorplan Generation via a Diffusion Model with Discrete and Continuous Denoising](https://arxiv.org/abs/2211.13287). arXiv 2211.13287。
- L15　Egiazarian, Vage / Voynov, Oleg / Artemov, Alexey / Volkhonskiy, Denis / Safin, Aleksandr / Taktasheva, Maria / Zorin, Denis / Burnaev, Evgeny (2020). [Deep Vectorization of Technical Drawings](https://arxiv.org/abs/2003.05471). arXiv 2003.05471。
- L16　Seff, Ari / Ovadia, Yaniv / Zhou, Wenda / Adams, Ryan P. (2020). [SketchGraphs: A Large-Scale Dataset for Modeling Relational Geometry in Computer-Aided Design](https://arxiv.org/abs/2007.08506). arXiv 2007.08506。
- L17　Feng, Weixi / Zhu, Wanrong / Fu, Tsu-jui / Jampani, Varun / Akula, Arjun / He, Xuehai / Basu, Sugato / Wang, Xin Eric / Wang, William Yang (2023). [LayoutGPT: Compositional Visual Planning and Generation with Large Language Models](https://arxiv.org/abs/2305.15393). arXiv 2305.15393。
- L18　Yang, Yue / Sun, Fan-Yun / Weihs, Luca / VanderBilt, Eli / Herrasti, Alvaro / Han, Winson / Wu, Jiajun / Haber, Nick / Krishna, Ranjay / Liu, Lingjie / Callison-Burch, Chris / Yatskar, Mark / Kembhavi, Aniruddha / Clark, Christopher (2023). [Holodeck: Language Guided Generation of 3D Embodied AI Environments](https://arxiv.org/abs/2312.09067). arXiv 2312.09067。
- L19　Poole, Ben / Jain, Ajay / Barron, Jonathan T. / Mildenhall, Ben (2022). [DreamFusion: Text-to-3D using 2D Diffusion](https://arxiv.org/abs/2209.14988). arXiv 2209.14988。
- L20　Kirillov, Alexander / Mintun, Eric / Ravi, Nikhila / Mao, Hanzi / Rolland, Chloe / Gustafson, Laura / Xiao, Tete / Whitehead, Spencer / Berg, Alexander C. / Lo, Wan-Yen / Dollár, Piotr / Girshick, Ross (2023). [Segment Anything](https://arxiv.org/abs/2304.02643). arXiv 2304.02643。
- L21　Yang, Lihe / Kang, Bingyi / Huang, Zilong / Zhao, Zhen / Xu, Xiaogang / Feng, Jiashi / Zhao, Hengshuang (2024). [Depth Anything V2](https://arxiv.org/abs/2406.09414). arXiv 2406.09414。
- L22　Liu, Haotian / Li, Chunyuan / Wu, Qingyang / Lee, Yong Jae (2023). [Visual Instruction Tuning](https://arxiv.org/abs/2304.08485). arXiv 2304.08485。
- L23　Wang, Peng / Bai, Shuai / Tan, Sinan / Wang, Shijie / Fan, Zhihao / Bai, Jinze / Chen, Keqin / Liu, Xuejing / Wang, Jialin / Ge, Wenbin / Fan, Yang / Dang, Kai / Du, Mengfei / Ren, Xuancheng / Men, Rui / Liu, Dayiheng / Zhou, Chang / Zhou, Jingren / Lin, Junyang (2024). [Qwen2-VL: Enhancing Vision-Language Model's Perception of the World at Any Resolution](https://arxiv.org/abs/2409.12191). arXiv 2409.12191。
- L24　Caetano, Inês / Santos, Luís / Leitão, António (2020). [Computational design in architecture: Defining parametric, generative, and algorithmic design](https://doi.org/10.1016/j.foar.2019.12.008). Frontiers of Architectural Research 9(2), 287-300 · 10.1016/j.foar.2019.12.008。
- L25　Gradišar, Luka / Klinc, Robert / Turk, Žiga / Dolenc, Matevž (2022). [Generative Design Methodology and Framework Exploiting Designer-Algorithm Synergies](https://doi.org/10.3390/buildings12122194). Buildings 12(12), 2194 · 10.3390/buildings12122194。
- L26　Wang, Jiaqi / Shi, Yu / Chen, Xiang / Lan, Yi / Liu, Shuying (2025). [Teaching with Artificial Intelligence in Architecture: Embedding Technical Skills and Ethical Reflection in a Core Design Studio](https://doi.org/10.3390/buildings15173069). Buildings 15(17), 3069 · 10.3390/buildings15173069。

- L27　Xie, Yujia / Zhou, Ting (2026). [A Unified Engineering–Semantic Framework for Transforming AI-Generated Residential Floor Plans into CAD Drawings and BIM Models](https://www.mdpi.com/2075-5309/16/17/3422). Buildings 10.3390/buildings16173422。
- L28　Lin, Minqi / Wang, Dejiang (2026). [A Hybrid Deep Learning and Rule-Based Method for Architectural Drawing Vectorization and CAD Reconstruction](https://www.mdpi.com/2075-5309/16/5/1043). Buildings 10.3390/buildings16051043。
- L29　Liu, Yuanqing / Yang, Ziming / Li, Yulong / Yang, Yue (2026). [FloorplanVLM: A Vision-Language Model for Floorplan Vectorization](https://arxiv.org/abs/2602.06507v1). arXiv 2602.06507v1。
- L30　Hu, Sizhe / Wu, Wenming / Wang, Yuntao / Xu, Benzhu / Zheng, Liping (2024). [Advancing Architectural Floorplan Design with Geometry-enhanced Graph Diffusion](https://arxiv.org/abs/2408.16258v1). arXiv 2408.16258v1。
- L31　Fan, Zhiwen / Zhu, Lingjie / Li, Honghua / Chen, Xiaohao / Zhu, Siyu / Tan, Ping (2021). [FloorPlanCAD: A Large-Scale CAD Drawing Dataset for Panoptic Symbol Spotting](https://arxiv.org/abs/2105.07147). arXiv 2105.07147。
- L32　Nazar, Krzysztof (2025). [Generative artificial intelligence in architectural education: a study of the use of diffusion models in conceptual design](https://kaiu.pw.edu.pl/pdf-213883-133396?filename=Generative-artificial-int.pdf). Architecture and Town Planning Quarterly 10.17388/WUT.2025.0062.ARCH。
- L33　Horna, Sébastien / Meneveaux, Daniel / Damiand, Guillaume / Bertrand, Yves (2009). [Consistency constraints and 3D building reconstruction](https://hal.science/hal-00440844/document). Computer-Aided Design 10.1016/j.cad.2008.11.006。
- L34　Liu, Chen / Wu, Jiajun / Kohli, Pushmeet / Furukawa, Yasutaka (2017). [Raster-to-Vector: Revisiting Floorplan Transformation](https://openaccess.thecvf.com/content_ICCV_2017/papers/Liu_Raster-To-Vector_Revisiting_Floorplan_ICCV_2017_paper.pdf). ICCV 。
- L35　Wang, Shidong / Pajarola, Renato (2025). [Eliminating Rasterization: Direct Vector Floor Plan Generation with DiffPlanner](https://arxiv.org/abs/2508.13738v1). arXiv 2508.13738v1。
- L36　Zheng, Zelin / Wu, Difei / Liu, Xinyan / Chen, Minghong / Chan, Antoni B. / Zou, Difan (2026). [CivilCADBench: Benchmarking Multimodal LLMs for Understanding, Reconstructing, and Designing Civil Engineering Drawing Sets](https://arxiv.org/abs/2611.28853). arXiv 2611.28853。
