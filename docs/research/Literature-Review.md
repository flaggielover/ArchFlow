# 文献综述与证据分级

2026-12-22 对 arXiv、期刊页面和 Crossref 定向检索。由 diffusion、facade control、floorplan reconstruction、CAD constraints、computational design、scene generation 和 architectural studio education 向相关实现回查。保留有稳定入口且能映射到需求的研究，剔除题名不符、重复版本和仅有宣传页的结果。属于目的性取样，未做系统综述或效应量合并。

[结构化文献库](Literature-Library.csv)收录 26 篇，[BibTeX](References.bib)保留完整作者。23 篇采用 arXiv 首次提交年与预印本来源，另 3 篇采用期刊信息。全部已核题录并阅读摘要，其中 10 篇加读实验等章节，全文通读 0 篇。未核实条目不纳入计数。表中效果均为原作者在各自条件下的报告。未提取的数值和实现许可仍待查。

## 跨研究判断

- **图像与设计意图**　L01–L05 说明去噪、条件和编辑强度可分开控制。L06–L08 进一步把布局或立面规则放进控制图。若只对比风格，将漏掉窗列错位。建议先固定底图，再单独改变提示、控制图和强度。
- **识别、生成和改图**　L10、L11 从不同观测重建平面。L12–L14 从布局约束生成。L15、L16 分别接近图元恢复与关系推断。它们的输入、监督信号和可接受的改动不同，不能按单一得分横排。需补测既有平面局部修正对未改区域的影响。
- **造型与场景**　L24、L25 区分参数暴露与方案搜索。L17–L19 则区分规划、资产布局和外观合成。模型给出「靠窗」时应保存可验证的对象关系，不能只交付渲染图。
- **国内外证据**　浙江大学课程 L26 把技术和伦理放进真实设计课，可指导阶段性问卷。国际研究中的 CAD 约束与场景偏好实验对任务拆分有帮助，但其评价对象与课堂学习结果不同。国内课程样本有限，缺少本校和跨校重复证据，不据此宣称教学收益。视觉研究 L20–L23 也未直接验证本项目图纸。

## 逐篇索引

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
