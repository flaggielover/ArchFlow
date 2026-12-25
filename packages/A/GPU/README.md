# 单实例 SDXL 技术验证

依据 [GPU 运维边界](../../../docs/management/GPU-Security.md)、[三臂规则](../../../docs/management/Phase-02-PoC-Supplement.md)及 [R01b 提示](../R01b/README.md)。本目录是独立的运维与复核工具。代码未接入线上任务队列，未修改 IF 1.0.1，未替代 Windows PE 或第三方独立签收。以下命令从仓库根运行。普通 CI 只运行第一条。

```sh
python -B -m unittest packages.A.GPU.test_gpu
python -I -B packages/A/GPU/synthetic_cpu.py
python -I -B packages/A/GPU/weights.py metadata
```

第二条用本地已经安装的 PyTorch 和 Diffusers 在 CPU 上创建随机微型网络，检查 6 次调用的潜变量和实际噪声。没有真实模型权重，输出仅为张量摘要。第三条仅访问固定公开仓库的元数据，需联网。不得向第三方镜像或日志提供任何私有信息。

## 运维顺序

仅 Codex 在负责人批准的指定实例执行。每一步前确认账户、主机公钥、预算和下一阶段输入。普通 CI、共享环境和其他 Agent 均不持有远端能力。本文不含连接方式，不允许用仓库内容触发远程作业。

1. 控制台核实订单起点、计价和关机保护。只读核对容器内活动任务、监听、授权和挂载。先用基础环境运行 `preflight.py MOUNT PRIVATE_JSON` 记录清单。输出可能含硬件唯一标识、进程及监听信息，只在权限受限的私有目录保存。容器内存和核心以 cgroup 配额为准，系统可见总量另记。核实数据盘可用空间、挂载与关机后保留方式，不使用未确认的路径。
2. `bash packages/A/GPU/install.sh MOUNT` 使用单独前缀。仅限 Ubuntu 22.04、x86_64。检查官方仓库使用资格，遇协议或版本不符即停。锁含 52 个 Linux 目标 Python 软件包，沿用 #17 直接依赖，按官方 Linux 软件包元数据补 CUDA 依赖，Windows 包摘要不适用。安装后另存实际 Conda 显式清单和 pip freeze。此锁尚待在目标系统安装验证。
3. 使用新前缀的 Python 3.11。GPU 独占，静置后运行 `preflight.py MOUNT NEW_JSON --verify` 两次，分别在运行前静置至少 120 秒，独立保存和核验。核实 CPU、驱动、工具链、挂载、进程、网络、包版本、计算能力和实际读数。仅有 probe_ok 不能代替人工审查、原始证据或授权。
4. 在已核实持久卷中使用全新专用模型目录。仅在复核完成后执行 `weights.py fetch --folder MODEL_DIR --stop-epoch STOP --receipts R1 R2`，重定向标准输出至私有回执。STOP 取计费上限前 15 分钟与平台保护前留足安全写入余量的较早时间，以 Unix 秒表示。按清单逐文件核对字节，LFS 核 SHA-256，其他文件核 Git 对象，最终记录所有文件 SHA-256。中断的 partial 不会自动重试，已核验文件可复用。检查许可证、模型配置及专用目录无额外文件后执行 `weights.py verify --folder MODEL_DIR`。下载授权与输入授权分别核实。
5. 只在上述步骤完成后用 `run.py --phase smoke --report R2 --inputs INPUT --digest APPROVED_MANIFEST_SHA256 --models MODEL_DIR --output NEW_DIR --stop-epoch STOP`。启动前独立记录目录、脚本、锁文件哈希及固定提交，核准本批次的源图授权、输入清单、深度含义和截止时间。INPUT 限 input.json、input.png、canny.png、depth.png、mask.png。预处理复用 R04a、R05a、R05b。完整核验冷、热各一轮后另开空目录，改用 `--phase paired --smoke SMOKE_DIR`。两次都仅限技术试验。禁止据此签收宿主或正式研究质量。缺授权或条件不齐不运行。
6. 错误留在独立目录，JSONL 只追加。进程中断则保留目录、记录故障阶段和分母，禁止截取此前成功记录拼组。程序未实现自动降档或续算。人工排查后在预算内重新整组运行。不同环境、底模、输入或策略分组报告。所有阶段由平台的定时关机独立兜底，脚本本身没有开机、改配置或释放能力。
7. 归档时逐件读取备份，使用 `restore_check.py SOURCE NEW_RESTORE NEW_MANIFEST` 复制到空目录复算文件集、字节与 SHA-256 并解码 PNG / JSON。另核查批次完整性、三组输出、人工标注、费用和异地副本。仅通过文件恢复不足以释放。未获准数据不得进入仓库。

## 观测与归因

- 单一首轮配置 512 方图、种子 42、批量 1、20 步、强度 0.6、引导 5、Euler、FP16，VAE FP32。无控制用普通图生图，另外两组分别加载 Canny 或 Depth，控制强度 0.8，范围 0–1。S0 按块卸载、不预取，VAE 阈值 512 / 64。空负提示和 VAE 后验众数为工程选择。三臂共用同一份编码潜变量，实测调度器加噪输入和输出。模型能力归 SDXL、ControlNet 与 Diffusers。
- 三臂每臂新进程后复用一次模型。控制组复用首臂编码，首臂总耗时包含首次编码，因此跨臂应另报加载、预处理、去噪和解码时间。设备总占用每秒采样，可能漏峰。PyTorch allocated 和 reserved 峰值分列。账户费用应以结算为准，生成单价应另报整批费用除以成功张数，零成功时无定义。
- 双向欧氏距离在去除留边的内容区计算。以 2 像素为工程容差，Precision 以输出边缘为分母，Recall 以输入边缘为分母，F1 取调和平均。Chamfer 为双向平均距离的均值。空边缘不评分。纹理、材质、光照、高对比阴影都可能改变指标，无法单凭边缘推断几何精度。窗角、门洞及屋顶偏移与人工评分待另行复核。无生成图可靠深度，无法报告输出深度一致性。六格对照按冷热分别生成，只接受完整且同源的记录。
- 新增工具不提供模型训练、云端账户管理或远端命令代理。尚未实测的内容包括云端挂载、真实安装、完整模型、CPU/GPU 卸载交互、正式配对、故障恢复和每张成本。
