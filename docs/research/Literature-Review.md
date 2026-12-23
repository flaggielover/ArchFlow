# 文献综述与证据分级

以下首轮统计保留 06c23fa 口径。2026-12-22 对 arXiv、期刊页面和 Crossref 定向检索。由 diffusion、facade control、floorplan reconstruction、CAD constraints、computational design、scene generation 和 architectural studio education 向相关实现回查。保留有稳定入口且能映射到需求的研究，剔除题名不符、重复版本和仅有宣传页的结果。属于目的性取样，未做系统综述或效应量合并。

[结构化文献库](Literature-Library.csv)首轮收录 26 篇，[BibTeX](References.bib)保留完整作者。23 篇采用 arXiv 首次提交年与预印本来源，另 3 篇采用期刊信息。全部已核题录并阅读摘要，其中 10 篇加读实验等章节，全文通读 0 篇。未核实条目不纳入计数。表中效果均为原作者在各自条件下的报告。未提取的数值和实现许可仍待查。

## 跨研究判断

- **图像与设计意图**　L01–L05 说明去噪、条件和编辑强度可分开控制。L06–L08 进一步把布局或立面规则放进控制图。若只对比风格，将漏掉窗列错位。建议先固定底图，再单独改变提示、控制图和强度。
- **识别、生成和改图**　L10、L11 从不同观测重建平面。L12–L14 从布局约束生成。L15、L16 分别接近图元恢复与关系推断。它们的输入、监督信号和可接受的改动不同，不能按单一得分横排。需补测既有平面局部修正对未改区域的影响。
- **造型与场景**　L24、L25 区分参数暴露与方案搜索。L17–L19 则区分规划、资产布局和外观合成。模型给出「靠窗」时应保存可验证的对象关系，不能只交付渲染图。
- **国内外证据**　浙江大学课程 L26 把技术和伦理放进真实设计课，可指导阶段性问卷。国际研究中的 CAD 约束与场景偏好实验对任务拆分有帮助，但其评价对象与课堂学习结果不同。国内课程样本有限，缺少本校和跨校重复证据，不据此宣称教学收益。视觉研究 L20–L23 也未直接验证本项目图纸。

## 首轮逐篇索引

|键|主题与首作者|已读|问题、路径与发现|需求、局限与迁移|
|---|---|---|---|---|
|[L01](https://arxiv.org/abs/2006.11239)|扩散 · Ho 等 2020|摘要|从噪声还原图像，联系去噪评分匹配与概率建模。CIFAR-10 以 FID 等评价。|R04c · 通用分布质量无法判断柱网偏移，保留独立几何量测。|
|[L02](https://arxiv.org/abs/2010.02502)|扩散 · Song 等 2020|摘要|构造共享训练目标的非马尔可夫采样过程，展示速度和质量折中。|R12a · 调度器和步数都应入账，不能搬用论文加速比。|
|[L03](https://arxiv.org/abs/2112.10752)|扩散 · Rombach 等 2021|摘要＋章节|以自编码器压缩图像，在潜空间去噪，通过交叉注意力接收条件。|R04c · 压缩可能损失细线，单独检验窗格与文字。|
|[L04](https://arxiv.org/abs/2108.01073)|扩散 · Meng 等 2021|摘要|对引导图加噪再去噪，通过人评观察真实感与保真度的平衡。|R07a · 用户满意不保证选区外稳定，记录差异掩膜。|
|[L05](https://arxiv.org/abs/2307.01952)|扩散 · Podell 等 2023|摘要|增大骨干，引入第二文本编码器、多宽高比训练和细化模型，作者报告视觉质量改善。|R01b · 细化阶段需分别计时，基础与精修输出分开归档。|
|[L06](https://arxiv.org/abs/2302.05543)|控制 · Zhang 等 2023|摘要＋章节|冻结骨干并用零初始化卷积接入条件支路，对边缘、深度等进行控制。|R05c · 控制是一种引导，另测开口与墙线偏移。|
|[L07](https://arxiv.org/abs/2504.01571)|控制 · Plocharski 等 2025|摘要＋章节|由单立面分割反推层次规则，变换控制图后编辑楼层和窗。|R07d · 单面编辑不足以推断不可见立面，标记推断区域。|
|[L08](https://arxiv.org/abs/2303.12755)|控制 · Ma 2023|摘要|在 CMP Facades 上用 LoRA 适配并加 ControlNet，比较风格文本及控制策略，报告可控性改善。|R02c · 风格训练与几何引导应独立消融，样本跨地区泛化待测。|
|[L09](https://arxiv.org/abs/2412.06859)|平面 · Ibrahim 等 2024|摘要|建筑轮廓与设计简报共同引导潜扩散，探索不同功能的布局。|R09d · 摘要未证明可建造性，按房间图核对功能需求。|
|[L10](https://arxiv.org/abs/1904.01920)|平面 · Kalervo 等 2019|摘要＋章节|以多边形密集标注及多任务网络统一预测房间与符号。|R03b · 重绘与小目标误差需要独立核验。|
|[L11](https://arxiv.org/abs/2211.15658)|平面 · Yue 等 2022|摘要＋章节|双层查询直接预测房间多边形和有序角点，减少多阶段后处理。|R09d · 输入来自三维扫描，不能等同纸图识别。|
|[L12](https://arxiv.org/abs/2003.06988)|平面 · Nauata 等 2020|摘要|关系型 GAN 根据房间邻接生成轴对齐包围框，在真实平面上比较真实感、多样性和条件兼容性。|R09d · 包围框不足以表达斜墙，邻接符合度可作独立指标。|
|[L13](https://arxiv.org/abs/2004.13204)|平面 · Hu 等 2020|摘要|Graph2Plan 先检索布局图，再融合建筑边界生成栅格和房间框，使用 RPLAN 训练。|R14a · 稀疏人机约束已有先例，需评估修改后的约束保留。|
|[L14](https://arxiv.org/abs/2211.13287)|平面 · Shabani 等 2022|摘要＋章节|对房间与门的顶点联合连续、离散去噪，兼顾坐标和共点关系。|R13a · 从图生成不直接解决已有脏图的局部修复。|
|[L15](https://arxiv.org/abs/2003.05471)|矢量 · Egiazarian 等 2020|摘要＋章节|清扫噪声、预测图元、优化组合，显式区分像素与矢量层。|R09b · 线宽会影响重叠指标，需单独比较端点误差。|
|[L16](https://arxiv.org/abs/2007.08506)|矢量 · Seff 等 2020|摘要＋章节|把 CAD 草图表示为图元节点和约束边，研究生成与条件约束推断。|R13b · 机械草图约束不含门墙语义，修正前需核验宿主关系。|
|[L17](https://arxiv.org/abs/2305.15393)|场景 · Feng 等 2023|摘要|使用样式表式示例让语言模型规划空间布局，测试数目与相对位置表达。|R10a · 格式正确仍可能碰撞，解析后检查包围盒。|
|[L18](https://arxiv.org/abs/2312.09067)|场景 · Yang 等 2023|摘要＋章节|从文字得到空间关系，再检索资产和优化摆放。|R10b · 仿真环境与可编辑场景有差别，另验尺度及资产权属。|
|[L19](https://arxiv.org/abs/2209.14988)|场景 · Poole 等 2022|摘要|用二维扩散先验优化 NeRF，在不同视角渲染文本对应物体。|R10a · 物体级外观不提供房间语义，优先比较显式场景描述。|
|[L20](https://arxiv.org/abs/2304.02643)|视觉 · Kirillov 等 2023|摘要|用提示驱动分割，SA-1B 提供大规模掩膜，报告零样本迁移能力。|R03b · 掩膜没有墙门类别保证，用于人工圈选。|
|[L21](https://arxiv.org/abs/2406.09414)|视觉 · Yang 等 2024|摘要|合成标注训练教师，再以真实图伪标签训练学生，报告深度细节改善。|R05b · 区分相对与度量模型，用已知相机深度校准方向。|
|[L22](https://arxiv.org/abs/2304.08485)|视觉 · Liu 等 2023|摘要|连接视觉编码器和语言模型，利用合成指令调优，在 ScienceQA 等任务评价。|R03a · 问答成绩无法证明读图能力，设置看不清时的弃判测试。|
|[L23](https://arxiv.org/abs/2409.12191)|视觉 · Wang 等 2024|摘要|动态分辨率和多模态旋转位置编码支持不同尺度图文输入，比较多组基准。|R03c · 细字裁块与整图结果可能相反，保存区域坐标。|
|[L24](https://doi.org/10.1016/j.foar.2019.12.008)|参数 · Caetano 等 2020|摘要|比较参数化、生成式与算法设计的用法，提出术语分类。|R06a · 术语综述无模型性能结论，用于区分参数传播与自动搜索。|
|[L25](https://doi.org/10.3390/buildings12122194)|参数 · Gradišar 等 2022|摘要|以遮阳构件为例，由设计者给出约束、算法搜索，再与传统流程比较。|R06b · 单个案例局限明显，要求输出选案理由与未满足约束。|
|[L26](https://doi.org/10.3390/buildings15173069)|教学 · Wang 等 2025|摘要＋章节|浙江大学建筑设计课结合技能模块和课堂伦理讨论，学生反馈呈阶段差异。|R12c · 自报体验不能代替学习成效，需要匿名作品与独立量规。|

## 十篇重点核读

### L03　High-Resolution Image Synthesis with Latent Diffusion Models

[PDF 第 1、5–6、9 页](https://arxiv.org/pdf/2112.10752)。ImageNet 验证集考察重建 FID 与 PSNR，另比较不同下采样率和采样预算。中等压缩保留了较好的质量与计算折中。

压缩可能损失细线，单独检验窗格与文字。相同输入分别测编码往返和完整生成，区分编码损失与生成新增误差。

实现线索为 作者摘要提供代码入口，工程对照见 diffusers。

### L06　Adding Conditional Control to Text-to-Image Diffusion Models

[PDF 第 6–7 页](https://arxiv.org/pdf/2302.05543)。在 ADE20K 分割条件重建上使用 IoU，并用人评区分图像质量和条件忠实度。多种条件可用，轻量支路在部分条件下解释不足。

控制是一种引导，另测开口与墙线偏移。锁定底图、提示与模型，比较无条件支路、边缘、深度，人工标注错窗与错层。

实现线索为 lllyasviel/ControlNet。

### L07　Pro-DG: Procedural Diffusion Guidance for Architectural Facade Generation

[PDF 第 6–7 页及结构指标段](https://arxiv.org/pdf/2504.01571)。合成基准、用户偏好及 SVD 结构度量对照修补类方法。作者报告在保持立面身份与结构编辑方面有优势。

单面编辑不足以推断不可见立面，标记推断区域。同一窗阵列测试加层和间距改变，拆开评价编辑成功与未编辑区保持。

实现线索为 未核实。

### L10　CubiCasa5K: A Dataset and an Improved Multi-Task Model for Floorplan Image Analysis

[PDF 第 11–12 页](https://arxiv.org/pdf/1904.01920)。CubiCasa5K 共 5000 张，测试集 Rooms 与 RoomP 的平均 IoU 表列为 57.5 与 49.3。表示转换后指标可能下降。

重绘与小目标误差需要独立核验。保留原分割及多边形两套产物，另计断口与孤门，避免仅报像素均值。

实现线索为 CubiCasa/CubiCasa5k。

### L11　Connecting the Dots: Floorplan Reconstruction Using Two-Level Queries

[PDF 第 6–7、11 页](https://arxiv.org/pdf/2211.15658)。Structured3D、SceneCAD 对照重建。表格分别列房间、角点与角度的精确率、召回率、F1，并比较推理时间。论文报告精度和速度优势。

输入来自三维扫描，不能等同纸图识别。按输入模态分层，只有密度图路径与原任务可比。斜墙角度另统计。

实现线索为 ywyue/RoomFormer。

### L14　HouseDiffusion: Vector Floorplan Generation via a Diffusion Model with Discrete and Continuous Denoising

[PDF 第 6–8 页](https://arxiv.org/pdf/2211.13287)。RPLAN 实验比较多样性、兼容性及注意力消融，报告相对 House-GAN++ 的改善。房门关系对兼容性敏感。

从图生成不直接解决已有脏图的局部修复。区分生成前约束和编辑后修复，用未改对象位移、邻接变化检验局部性。

实现线索为 作者给项目页，代码未核实。

### L15　Deep Vectorization of Technical Drawings

[PDF 表 1 与图 5–7](https://arxiv.org/pdf/2003.05471)。PFP、ABC 和噪声图样例，比较 IoU、距离与图元数。作者分别列平均线宽与预测线宽结果，部分数据上不同方法各有优势。

线宽会影响重叠指标，需单独比较端点误差。同图同时给出几何偏差和图元数，避免重复短线抬高覆盖率。

实现线索为 未核实。

### L16　SketchGraphs: A Large-Scale Dataset for Modeling Relational Geometry in Computer-Aided Design

[PDF 第 7 页](https://arxiv.org/pdf/2007.08506)。约 1500 万张草图组成 SketchGraphs，条件预测边的平均 F1 为 0.71，文中还报告每边负对数似然。

机械草图约束不含门墙语义，修正前需核验宿主关系。正交和重合仅是候选关系。斜墙、真门洞作为反例，不能默认强制吸附。

实现线索为 摘要明确有开源处理流程，许可未核实。

### L18　Holodeck: Language Guided Generation of 3D Embodied AI Environments

[PDF 图 9 及第 6–7 页](https://arxiv.org/pdf/2312.09067)。利用 Objaverse 资产，与 ProcTHOR 对照。总体偏好中 Holodeck 占 64.4%，评价还包括布局协调性。

仿真环境与可编辑场景有差别，另验尺度及资产权属。偏好与通行条件分开；列碰撞、悬浮、比例和缺贴图，保留中立票。

实现线索为 allenai/Holodeck。

### L26　Teaching with Artificial Intelligence in Architecture: Embedding Technical Skills and Ethical Reflection in a Core Design Studio

[期刊正文问卷方法、表 3](https://doi.org/10.3390/buildings15173069)。2024–25 学年课程，16 题、70 份有效反馈。信息综合评分为 4 或 5 的占 84.1%，创意及视觉表达各为 44.3%。

自报体验不能代替学习成效，需要匿名作品与独立量规。问卷与盲评作品配对分析，控制先前工具经验。单课程、自选参与和自报偏差限制外推。

实现线索为 未核实。

实现仓库可在[项目矩阵](Project-Evaluation-Matrix.csv)按名称查询。完整著录见[报告参考文献](../management/Phase-01-Report.md)。

## 2026-12-23 增补与纠偏

现有 36 篇。26 条旧记录重查 arXiv 或 Crossref 题名，沿用原阅读层级。本轮新增 10 篇，8 篇核读相关章节或表格。累计 18 篇摘要加章节、18 篇仅摘要，全文通读 0。预印本和出版版本仅按一个研究计数。以下数字全部来自相应原文，不是 ArchFlow 的测量。

### [L27 · Xie 2026](https://www.mdpi.com/2075-5309/16/17/3422) · 转换

摘要＋章节，§3、§4.1–4.3，表 4、7–9。将 AI 语义栅格、布局图、多边形分别转为 CAD 与初步 BIM，处理墙轴、端点和开口归属。两位研究者筛选后保留单层住宅 43、75、47 例。表 9 的 CAD 有效数依次 43、70、47，BIM 为 42、64、46。

A–C 含需纠正的输出。被预先剔除的功能缺失样本不算 F，平均纠正时间也不含 F，无法推断任意生成图成功率。对应 R13a，披露从原始输入到筛选、失败、转人工及可用的全部分母。

### [L28 · Lin 2026](https://www.mdpi.com/2075-5309/16/5/1043) · 矢量

摘要＋章节，§2–3，表 2–5。扫描图上检测轴网与尺寸，以 OCR 恢复尺度，再做骨架规整并生成 DXF。表 2 尺寸文本 150 个、轴网文本 100 个，准确率各 89.3%、91.0%。表 4 平均角偏差 3.47° 降至 1.5°。

表 5 所提方法与 WinTopo 的 Chamfer 距离为 72.51 和 60.95 px，节点 RMSE 为 13.79 和 13.75 px，图元较少不意味着这两项均优。对应 R09f，分开报告简化、偏差和复开，缺轴网的生成图不能照搬比例恢复。

### [L29 · Liu 2026](https://arxiv.org/abs/2602.06507v1) · 矢量

摘要＋章节，v1 表示定义与 PDF 第 7 页表 1。栅格到结构序列，共享墙骨架并在墙上表示开口，允许斜墙和弧段。FPBench-2K 上总有效率 96.10%，外墙 IoU 0.9252，开口 F1 在 Manhattan 与 Non-Manhattan 组分别 0.7739、0.6894。

有效率衡量语法与闭合，开口检测分数也不能直接回答是否挂对墙。Floorplan-2M 和 HQ-300K 是训练数据体系。对应 R13b，增加近邻平行墙和局部斜墙的独立宿主真值。

### [L30 · Hu 2024](https://arxiv.org/abs/2408.16258v1) · 生成

摘要＋章节，v1 实验设置与表 1。GSDiff 从结构图生成墙节点和线段，引入几何对齐，评价拓扑条件生成。RPLAN 验证与测试各 3000，表 1 五次均值，拓扑组 HouseDiffusion 行 FID 11.87、KID 7.23、GED 2.59，House-GAN++ 行 GED 3.9。

[arXiv v2](https://arxiv.org/abs/2408.16258v2) 于 2024-12-16 改题为 *GSDiff: Synthesizing Vector Floorplans via Geometry-enhanced Structural Graph Generation*，后发表于 [AAAI 2025，39(16)，17323–17332](https://doi.org/10.1609/aaai.v39i16.33904)。逐项核对 [v1](https://arxiv.org/pdf/2408.16258v1#page=7)、[v2](https://arxiv.org/pdf/2408.16258v2#page=7) 和[作者提供的会议论文](https://wutomwu.github.io/publications/2025-GSDiff/paper.pdf#page=7)表 1，上述四个数值一致。文献库保留 v1 题录，各版合计一篇。

这些数值来自 GSDiff 的对照实验，不能归为 L14 原表或外部平面的修复率。对应 R13a，固定约束来源，区分生成和后处理。

### [L31 · Fan 2021](https://arxiv.org/abs/2105.07147) · 数据

摘要，摘要及项目发布日志。矢量 CAD 中的全景符号定位，结合图与图像特征。摘要记逾万张、30 类。发布数见数据版本说明。

不是栅格修复基准。对应 R09g，按版本冻结数据清单。

### [L32 · Nazar 2025](https://kaiu.pw.edu.pl/pdf-213883-133396?filename=Generative-artificial-int.pdf) · 教学

摘要＋章节，英文版第 39–52 页中摘要与第 47 页反馈段，PDF 第 32 页。考察华沙理工建筑课程第一模块的扩散辅助概念探索。62 名学生组成 25 队，22/25 队认为支持构思，即 88%。

团队反馈不代表个人占比、因果收益或本校结果。对应 R12c，问卷按队与按人分别记录纳入、答题与缺失。

### [L33 · Horna 2009](https://hal.science/hal-00440844/document) · 约束

摘要，HAL 版本题录与摘要。以拓扑模型形式化几何、拓扑和语义一致性，支持二维修正和三维重建。摘要未给可迁移的修复率。

输入为既有建筑平面，未证明可处理生成伪影。对应 R13a，将一致性检测与更正拆开。

### [L34 · Liu 2017](https://openaccess.thecvf.com/content_ICCV_2017/papers/Liu_Raster-To-Vector_Revisiting_Floorplan_ICCV_2017_paper.pdf) · 矢量

摘要＋章节，ICCV 论文 §5.2、表 1 及图 6。栅格图先估计交点，再用整数规划组合墙、开口和符号。完整 IP 行，开口 Acc. 91.9，Recall 90.2，图标为 84.0 和 74.6。

不同对象差别明显，不能简化为统一 90%，注意正交假设的失败例。对应 R09g，分类报告，并加入斜墙测试。

### [L35 · Wang 2025](https://arxiv.org/abs/2508.13738v1) · 生成

摘要＋章节，v1 PDF 第 7–9、15 页及表 III。DiffPlanner 在矢量空间预测边界约束布局，区分气泡图和房间框生成。作者对平面生成比较有无 Proc 的 FID，房间框仍可用 Graph2Plan 类处理消缝。

气泡图无需此步骤与房间框存在缝隙可以并存，非任意图纸的门洞修复。对应 R13b，保留规整前后版本，单独查误封。

### [L36 · Zheng 2026](https://arxiv.org/abs/2611.28853) · 图纸

摘要＋章节，摘要及 PDF 第 7 页表 3、第 8 页图 4。CivilCADBench 用工程图集测试理解、单页与多页重建和设计。逾 25 万 CAD 实体。表 3 首行 L1 页分 91.2、图层感知 F1 59.9、L3 变更值召回 47.9。

同一行的不同指标，后两项不是各列最高值，基础设施图不等于住宅图。对应 R03c，文字、图层、几何、设计改动独立评价。

### 对原表、任务和数据版本的交叉核对

- [L14 正式版表 1](https://openaccess.thecvf.com/content/CVPR2023/papers/Shabani_HouseDiffusion_Vector_Floorplan_Generation_via_a_Diffusion_Model_With_Discrete_CVPR_2023_paper.pdf)分 RPLAN 与 NM-RPLAN，并按房间数组列出多样性和兼容性。RPLAN 自身方法在 8 房列的兼容性为 2.5 ± 0.0。上述 2.59 应定位到 [L30 v1 表 1](https://arxiv.org/html/2408.16258v1)，不能当成同一试验的精度提升。
- [FloorPlanCAD 发布记录](https://floorplancad.github.io/)列 2021-08-13 初版 11,602、2021-11-26 更新 15,663，另有 2023 年项目停止维护说明。R3 所引 [2408.01526v1](https://arxiv.org/abs/2408.01526v1) 是多户型栅格重建研究，不能支撑该数据量。L10 的 CubiCasa5K 为图像与多边形标签。L11 的 RoomFormer 使用扫描投影，不能直接当作住宅效果图输入基线。
- [FloorPlanNet 的固定源码](https://github.com/thatguywhodoestecheverysatnight/FloorPlanNet/blob/9987ced5ca7bb72e705937260c90c9fb9222d800/floorplannet/vectorize/vectorizer.py#L527-L568)在门窗连通域取框中心，按有限线段的截断投影距离选择最近墙，初始上限为 2t+2，严格小于才更新，允许空匹配。[447–451 行](https://github.com/thatguywhodoestecheverysatnight/FloorPlanNet/blob/9987ced5ca7bb72e705937260c90c9fb9222d800/floorplannet/vectorize/vectorizer.py#L447-L451)的合并及接缝闭合受 Manhattan 开关控制。O38 只作源码对照，未运行。
- L27 已把方向、距离、投影和开口关系用于转换，L29 已表示斜墙、弧墙和宿主，L28 已覆盖扫描识别至 DXF，L33 已形式化一致性。不能将单个操作或组合流程称为首次。可检验差异在于固定上游与干预率后的误修分布，详见[实验设计](Geometry-Study.md)。
