# PE · 环境指纹

工作包 PE · B（Claude）制作 · A（Codex）审查并在 Windows 本机代跑 · 契约 1.0.0 的 `env_ref`

本包锁定推理环境，并核对它是否与锁定一致、GPU 能否做最小计算。**它不下载、不读取任何模型权重。** 规格见 [PX](../../../docs/management/Phase-02-PoC-Supplement.md)，门禁见[冲刺门禁](../../../docs/management/Sprint-Gates.md)。

**当前状态：只在云端 CPU 上自测过。Windows 与 GPU 部分尚未运行，PE 还不能签收。**

|文件|内容|
|---|---|
|`requirements.in`|直接依赖，版本照 [PoC 规格](../../../docs/management/Phase-02-PoC.md)|
|`lock.txt`|Windows x64、Python 3.11 的 32 个包，逐个带 SHA-256|
|`torch-cu124.txt`|torch 与 torchvision 的 cu124 构建和摘要|
|`env_fingerprint.py`|采集与复算，只用标准库|
|`test_env_fingerprint.py`|21 项规则测试，不需要 GPU 和推理依赖|

## Windows 代跑步骤（A）

先审查 `env_fingerprint.py`，再执行。`$W` 是仓库外专用数据卷上的空目录。系统盘余量不足，所以临时目录也放在 `$W`。

```powershell
$W = "<专用数据卷上的空目录>"
New-Item -ItemType Directory "$W\tmp", "$W\out"
$env:TEMP = "$W\tmp"; $env:TMP = "$W\tmp"
Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
$env:PYTHONNOUSERSITE = "1"

py -3.11 -m venv "$W\env"
$P = "$W\env\Scripts\python.exe"
& $P -m pip install --no-cache-dir --no-deps --require-hashes --only-binary=:all: -r torch-cu124.txt
& $P -m pip install --no-cache-dir --no-deps --require-hashes --only-binary=:all: -r lock.txt

& $P -B -m unittest -v
& $P -B env_fingerprint.py collect --profile windows-gpu --sysmem-policy unknown --out "$W\out\pe-1.json"
& $P -B env_fingerprint.py collect --profile windows-gpu --sysmem-policy unknown --out "$W\out\pe-2.json"
& $P -B env_fingerprint.py verify "$W\out\pe-1.json" "$W\out\pe-2.json"
```

- 上面的环境变量只影响当前窗口。安装须联网，只访问 PyPI 和 PyTorch 官方索引。torch 安装包是 GB 级，先确认流量和空间。
- Python 须为 3.11.9。`py -3.11` 若指向其他小版本，改用 3.11.9 的完整路径。不改全局环境。
- `--sysmem-policy` 填人工看到的驱动设置，看不到就用 `unknown`。工具不读取也不修改它。
- 工具不关闭任何程序。`gpu_idle` 不通过时，与负责人改约时段，不强行测量。
- **交回**：两份 JSON 和 `verify` 的输出。请在交回前再人工看一遍内容。

退出码 0 为全部通过，1 为有失败，3 为有未运行的项。

## 检查什么

|编号|通过条件|
|---|---|
|`os`、`python`|Windows x64，Python 3.11.9|
|`isolated`|独立虚拟环境，不带系统包、用户包和 `PYTHONPATH`|
|`direct_pins`、`full_lock`|与锁文件逐项相同，多一个包也不通过（安装工具除外）|
|`dependencies`|依赖之间没有冲突，等同于 `pip check`|
|`imports`、`offline`|两条 SDXL 管线能导入，且期间没有联网企图|
|`gpu`、`torch_build`|RTX 4060 Laptop，8188 MiB，torch 2.6.0+cu124|
|`gpu_idle`|5 次采样的占用都不超过 10%。阈值是初始设定，待本机数据校准|
|`cuda`|16 MiB 写入后逐字节读回一致，FP16 矩阵乘结果正确|

任一项失败，结论为 `fail`。没有失败但有未运行的项，结论为 `incomplete`，不算通过。云端配置没有 GPU，最多只能得到 `incomplete`。

## 指纹怎么算

- **进入指纹**：系统版本、Python、全部包版本、GPU 型号与总显存、驱动、torch 构建、人工记录的驱动设置、锁文件摘要。
- **不进入指纹**：时间、空闲显存、占用率。它们每次都会变，只作记录。
- **算法**：把字段按 RFC 8785 规则规范化，再算 SHA-256。`env_ref` 写作 `env:<摘要>`，供实验批次和尝试引用。驱动或系统更新后指纹会变，旧结果不能与新结果同组。
- **复算**：`verify` 只凭回执重新计算指纹、每项检查和结论，改动任何一处都会报出。回执的依赖清单须恰好是本包的三个文件名，缺项或出现其他路径时直接拒绝，不读取文件。它能发现不一致，但不能证明回执确实来自那台机器。

回执不采集用户名、主机名、路径、GPU 序列号和进程名。写出前再查一遍，发现前三类内容就拒绝写入。回执也不能写进 Git 仓库或覆盖旧文件。

## 自测记录

2026-12-23，云端 Linux，4 核，无 GPU。

|检查|结果|
|---|---|
|规则测试|21 项通过，Python 3.13 和 3.11.18 各一次。Windows 的正反例是虚构数据，只测规则|
|锁文件|32 个 Windows 安装包都已从 PyPI 下载，摘要一致。重新解析得到相同内容|
|Linux 实际安装|同一锁文件加 PyPI 的 torch 2.6.0，无依赖冲突，两条管线可导入，联网企图 0 次|
|回执|两次采集指纹相同，复算一致，结论 `incomplete`。未运行：`full_lock`、`gpu`、`gpu_idle`、`torch_build`、`cuda`|

三个依赖清单首行的编码声明不要删。中文 Windows 上的旧版 pip 会按系统编码读取，没有声明可能报错。

生成锁文件的命令：

```bash
uv pip compile requirements.in --exclude-newer 2026-12-24T00:00:00Z --python-version 3.11 \
  --python-platform x86_64-pc-windows-msvc --generate-hashes --only-binary :all: \
  --no-emit-package torch --no-emit-package torchvision --no-header --no-annotate
```

## 已知风险与限制

- **旧版本有安全公告。** PyPI 元数据中，diffusers、transformers、accelerate、Pillow 和 torch 的锁定版本都有已公开的漏洞。较重的几项涉及加载不可信的模型仓库，例如 [diffusers 0.38.0 之前](https://github.com/advisories/GHSA-98h9-4798-4q5v)可绕过 `trust_remote_code`。Pillow 的多数涉及特制图片。首轮仍用规格锁定的版本，因为显存策略是按 0.35.1 源码核对的。使用条件是：只从本地加载摘要已核对的 safetensors，不开 `trust_remote_code`，运行时断网，只打开获准的 PNG 或 JPEG。这个环境不得用于平台服务或处理用户上传。升级须另开变更并重核源码。
- **torch 的两个摘要没有经安装验证。** 云端访问不了 PyTorch 的下载站，摘要读自索引页的缓存副本。若有误，pip 会拒绝安装，此时停止并回报，不要去掉校验。
- `offline` 只能发现 Python 层的联网，不能发现原生库自行联网。
- 指纹相同不保证逐像素相同，也不说明 SDXL 能在 8 GB 上运行。
