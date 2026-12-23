# 需求与工作包完整依赖图

由[排程附录](Phase-02-Replay.md)生成。实线是原追踪矩阵的直接边，虚线为新增交付条件。带“单次任选”的双入边保留原分支语义，跨来源验收仍需两路。R19a、R19b、R19c 为 Phase 1 已交文档，未重复计时。全量情景另让所有待核和候选包进入 JOIN。每个包内的制作、交审、复验及签收顺序见工作包清单。图较大时可用原始文本按 ID 查找，关键路径与阶段甘特图见[总计划](Phase-02-Plan.md)。

~~~mermaid
flowchart LR
  R01a["R01a 建立工具档案"]
  R01b["R01b 同题横评"]
  R02a["R02a 定义建筑提示模板"]
  R02b["R02b 编译提示词"]
  R02c["R02c 对照提示改动"]
  R03a["R03a 识别图种"]
  R03b["R03b 定位图中要素"]
  R03c["R03c 校对图像解读"]
  R04a["R04a 适配 Rhino 导图"]
  R04b["R04b 适配 SketchUp 导图"]
  R04c["R04c 执行图生图"]
  R05a["R05a 提取边缘条件"]
  R05b["R05b 准备深度条件"]
  R05c["R05c 控制生成并对照"]
  R06a["R06a 定义形态参数"]
  R06b["R06b 驱动 Grasshopper 变体"]
  R06c["R06c 回传 Rhino 视图"]
  R07a["R07a 材质替换"]
  R07b["R07b 风格迁移"]
  R07c["R07c 光影调整"]
  R07d["R07d 视图转换"]
  R08a["R08a 记录设计迭代"]
  R08b["R08b 移交 Illustrator"]
  R08c["R08c 输出表达版面"]
  R09a["R09a 标定平面底图"]
  R09b["R09b 提取制图图元"]
  R09c["R09c 组织墙与门窗"]
  R09d["R09d 组织房间拓扑"]
  R09e["R09e 辅助编辑"]
  R09f["R09f 输出 DXF"]
  R10a["R10a 编制场景描述"]
  R10b["R10b 在 Blender 生成场景"]
  R10c["R10c 在 Unreal Engine 生成场景"]
  R11a["R11a 建立教学知识集"]
  R11b["R11b 提供学习问答"]
  R11c["R11c 调用设计学习工具"]
  R12a["R12a 记录实验运行"]
  R12b["R12b 评价系统输出"]
  R12c["R12c 设计教学试验"]
  R12d["R12d 开展教学实证"]
  R13a["R13a 定位结构冲突"]
  R13b["R13b 提出可撤销修正"]
  R14a["R14a 网页联动编辑"]
  R14b["R14b 网页三维复核"]
  R16a["R16a 启动前后端"]
  R16b["R16b 管理项目"]
  R16c["R16c 上传与保存"]
  R16d["R16d 预览原图"]
  R16e["R16e 跟踪任务"]
  R16f["R16f 适配多模型"]
  R16g["R16g 管理模板版本"]
  R15a["R15a 定义总体架构"]
  R15b["R15b 划分模块"]
  R15c["R15c 形成技术选型"]
  R15d["R15d 交付需求规格"]
  R17a["R17a 配置运行"]
  R17b["R17b 预览生成结果"]
  R17c["R17c 保存并恢复版本"]
  R17d["R17d 跨模型成品对照"]
  R18a["R18a 追溯 GH 至生成结果"]
  R09g["R09g 自动识别基础图元"]
  R10d["R10d 由文字提出场景对象"]
  R11d["R11d 检索授权资料"]
  R11e["R11e 辅助生成提示"]
  R11f["R11f 提供阶段反馈"]
  R11g["R11g 说明工具操作"]
  R12e["R12e 记录自评"]
  R12f["R12f 记录互评"]
  R12g["R12g 记录教师反馈"]
  R19a["R19a 梳理四类技术"]
  R19b["R19b 明确应用及边界"]
  R19c["R19c 收集研究资料"]
  XQ["XQ 询证·发出分项询证并留时间戳"]
  R19b --> R15a
  R15a --> R15b
  PX["PX 试验·三臂运行规格"]
  R01a -.-> PX
  R15b --> R15d
  R19b --> R15d
  R01a --> R15c
  R15b --> R15c
  IF["IF 契约·契约v1"]
  LOG -.-> IF
  R02a -.-> IF
  R15b -.-> IF
  R15c -.-> IF
  R15d -.-> IF
  GO["GO 启动·开工决定"]
  HW -.-> GO
  IF -.-> GO
  HW["HW 设备·设备清单"]
  XQ -.-> HW
  LIC["LIC 许可·模型授权与预算回执"]
  XQ -.-> LIC
  HOST["HOST 宿主·席位预约"]
  XQ -.-> HOST
  DATA["DATA 图纸·样例授权"]
  XQ -.-> DATA
  SCH["SCH 学校·原件差异单"]
  XQ -.-> SCH
  EDU["EDU 教学·审批要求"]
  XQ -.-> EDU
  BOT["BOT 助手·服务资格"]
  XQ -.-> BOT
  LAB["LAB 几何·数据询证"]
  XQ -.-> LAB
  LAB -.->|仅全量| JOIN
  LOG["LOG 实验·台账模板"]
  EDU -.-> R12c
  CLASS["CLASS 教学·排课回执"]
  IRB -.-> CLASS
  R11c -.-> CLASS
  R12b -.-> CLASS
  IRB["IRB 教学·送审及回执"]
  R12c -.-> IRB
  R02a --> R02b
  GO -.-> R02b
  R02b --> R02c
  GO -.-> R02c
  R01a --> R01b
  DATA -.-> R01b
  GO -.-> R01b
  LIC -.-> R01b
  LOG -.-> R01b
  PE["PE 试验·环境指纹"]
  GO -.-> PE
  HW -.-> PE
  PX -.-> PE
  PW["PW 试验·权重清单"]
  LIC -.-> PW
  PE -.-> PW
  PM["PM 试验·峰值与耗时基线"]
  PW -.-> PM
  PI["PI 试验·图生图冒烟"]
  DATA -.-> PI
  LOG -.-> PI
  PM -.-> PI
  PC["PC 试验·边缘深度冒烟"]
  PI -.-> PC
  PD["PD 试验·故障分型"]
  PC -.-> PD
  PR["PR 试验·复验结论"]
  PD -.-> PR
  CI["CI 平台·隔离测试基线"]
  GO -.-> CI
  HW -.-> CI
  R15a --> R16a
  R15b --> R16a
  R15c --> R16a
  R15d --> R16a
  CI -.-> R16a
  R16a --> R16b
  R16b --> R16c
  R16c --> R16d
  R16b --> R16e
  R01a --> R16f
  R16e --> R16f
  R02b --> R16g
  R16b --> R16g
  DATA -.-> R04a
  GO -.-> R04a
  DATA -.-> R04b
  GO -.-> R04b
  R04a -->|单次任选| R05a
  R04b -->|单次任选| R05a
  GO -.-> R05a
  R04a -->|单次任选| R05b
  R04b -->|单次任选| R05b
  GO -.-> R05b
  GO -.-> R06a
  R06a --> R06b
  HOST -.-> R06b
  R06b --> R06c
  R16d --> R17a
  R16f --> R17a
  R16g --> R17a
  R04a -->|单次任选| R04c
  R04b -->|单次任选| R04c
  R17a --> R04c
  LIC -.-> R04c
  LOG -.-> R04c
  R04c --> R17b
  R16e --> R17b
  R04c --> R08a
  R08a --> R17c
  R17b --> R17c
  R01b --> R17d
  R17c --> R17d
  R04c --> R05c
  R05a --> R05c
  R05b --> R05c
  PR -.-> R05c
  R04a --> R18a
  R05c --> R18a
  R06c --> R18a
  R17c --> R18a
  DATA -.-> R03a
  GO -.-> R03a
  LIC -.-> R03a
  R03a --> R03b
  R03b --> R03c
  R04c --> R07a
  R04c --> R07b
  DATA -.-> R07b
  R04c --> R07c
  DATA -.-> R09a
  GO -.-> R09a
  R09a --> R09b
  R09b --> R09c
  R09c --> R09d
  R09b --> R09e
  R09c --> R09f
  R09d --> R09f
  HOST -.-> R09f
  BOT -.-> R11a
  DATA -.-> R11a
  GO -.-> R11a
  R11a --> R11b
  R11b --> R11c
  DATA -.-> R10a
  GO -.-> R10a
  R10a --> R10b
  HOST -.-> R10b
  R10a --> R10c
  HOST -.-> R10c
  R04c --> R07d
  R08a --> R08b
  HOST -.-> R08b
  R08b --> R08c
  LOG -.-> R12a
  R04c -.-> R12a
  R12a --> R12b
  R03c -.-> R12b
  R05c -.-> R12b
  R17d -.-> R12b
  R18a -.-> R12b
  R12b --> R12d
  R12c --> R12d
  CLASS -.-> R12d
  IRB -.-> R12d
  R11c -.-> R12d
  LEARN["LEARN 学习·原理复述"]
  GO -.-> LEARN
  WRITE["WRITE 论文·章节初稿"]
  IF -.-> WRITE
  JOIN["JOIN 回归·联合证据包"]
  CI -.-> JOIN
  PR -.-> JOIN
  R01a -.-> JOIN
  R01b -.-> JOIN
  R02a -.-> JOIN
  R02b -.-> JOIN
  R02c -.-> JOIN
  R03a -.-> JOIN
  R03b -.-> JOIN
  R03c -.-> JOIN
  R04a -.-> JOIN
  R04b -.-> JOIN
  R04c -.-> JOIN
  R05a -.-> JOIN
  R05b -.-> JOIN
  R05c -.-> JOIN
  R06a -.-> JOIN
  R06b -.-> JOIN
  R06c -.-> JOIN
  R07a -.-> JOIN
  R07b -.-> JOIN
  R07c -.-> JOIN
  R07d -.-> JOIN
  R08a -.-> JOIN
  R08b -.-> JOIN
  R08c -.-> JOIN
  R09a -.-> JOIN
  R09b -.-> JOIN
  R09c -.-> JOIN
  R09d -.-> JOIN
  R09e -.-> JOIN
  R09f -.-> JOIN
  R10a -.-> JOIN
  R10b -.-> JOIN
  R10c -.-> JOIN
  R11a -.-> JOIN
  R11b -.-> JOIN
  R11c -.-> JOIN
  R12a -.-> JOIN
  R12b -.-> JOIN
  R12c -.-> JOIN
  R12d -.-> JOIN
  R15a -.-> JOIN
  R15b -.-> JOIN
  R15c -.-> JOIN
  R15d -.-> JOIN
  R16a -.-> JOIN
  R16b -.-> JOIN
  R16c -.-> JOIN
  R16d -.-> JOIN
  R16e -.-> JOIN
  R16f -.-> JOIN
  R16g -.-> JOIN
  R17a -.-> JOIN
  R17b -.-> JOIN
  R17c -.-> JOIN
  R17d -.-> JOIN
  R18a -.-> JOIN
  THESIS["THESIS 论文·定稿"]
  JOIN -.-> THESIS
  SCH -.-> THESIS
  WRITE -.-> THESIS
  VIVA["VIVA 答辩·答辩准备"]
  LEARN -.-> VIVA
  THESIS -.-> VIVA
  GEO["GEO 实验·冻结方案"]
  GO -.-> GEO
  LAB -.-> GEO
  R09d -.-> GEO
  GEO -.->|仅全量| JOIN
  DATA -.-> R09g
  GO -.-> R09g
  LAB -.-> R09g
  R09g -.->|仅全量| JOIN
  R09d --> R13a
  GEO -.-> R13a
  R13a -.->|仅全量| JOIN
  R13a --> R13b
  GEO -.-> R13b
  R13b -.->|仅全量| JOIN
  R09e --> R14a
  R14a -.->|仅全量| JOIN
  R10b --> R14b
  R14a --> R14b
  R14b -.->|仅全量| JOIN
  DATA -.-> R10d
  GO -.-> R10d
  R10d -.->|仅全量| JOIN
  R11a --> R11d
  R11d -.->|仅全量| JOIN
  R02a --> R11e
  R11a --> R11e
  R11e -.->|仅全量| JOIN
  R11d --> R11f
  R11f -.->|仅全量| JOIN
  R11d --> R11g
  R11g -.->|仅全量| JOIN
  R12c --> R12e
  CLASS -.-> R12e
  R12e -.->|仅全量| JOIN
  R12c --> R12f
  CLASS -.-> R12f
  R12f -.->|仅全量| JOIN
  R12c --> R12g
  CLASS -.-> R12g
  R12g -.->|仅全量| JOIN
~~~
