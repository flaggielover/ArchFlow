# EXP · 三组对照的配置、模拟演练与记录导出

工作包 WP-CLAUDE-02 · 作者 B（Claude）· 待 A（Codex）复验 · 契约 [IF 1.0.1](../../../contracts/v1/README.md)，未改动

**真实推理不在这里。** 首轮的唯一执行入口是 Codex 的 `packages/A/GPU/run.py`（[PR #54](https://github.com/flaggielover/ArchFlow/pull/54)，核对过的提交为 `4f34abd82b3c2970e59f7e9e3a786fd55d0245d3`），只由 Codex 在服务器执行。本包补它没有的四样：可公开的自制输入、严格校验的配置、CPU 模拟演练，以及把输出转成 IF 记录。目前没有任何 GPU 结果。

## 用法

都在 CPU 上运行，在仓库根目录执行。

```bash
# 生成 run.py 的输入包，并打印 --digest
python -B -m packages.B.EXP.handoff package --to <新目录>
# 把 run.py 的输出目录转成 IF 记录、汇总和几何边指标，原目录只读
python -B -m packages.B.EXP.handoff import --run <输出目录> --to <新目录> --operator OP-001 \
  --budget CNY <单次上限> <总上限> <批准编号>
# 模拟演练：先看实验编号，再带编号运行
python -B -m packages.B.EXP.runner plan --config packages/B/EXP/configs/abc-512-smoke.json
python -B -m packages.B.EXP.runner run --config packages/B/EXP/configs/abc-512-smoke.json \
  --out <仓库外的已有目录> --operator OP-001 --confirm <实验编号>
python -B -m packages.B.EXP.report --experiment <实验目录> --to <新目录>
```

模拟中断后原样加 `--resume`。退出码：0 成功，1 有失败或未完成，2 拒绝。

## 组成

|文件|作用|
|---|---|
|`handoff.py`|与 `packages/A/GPU` 的对接：输入包、结果导入|
|`sample.py`、`inputs/`|自制住宅。同一相机算出图、真实深度和几何参照边|
|`config.py`、`configs/`|严格校验配置并展开任务。512 冒烟与 #54 的 `technical.json` 逐项相同；1024 探测现无执行入口，只供模拟|
|`report.py`、`records.py`|能否比较的判断、汇总、失败类别、IF 记录与证据包|
|`runner.py`、`worker.py`、`backends.py`|模拟演练的调度、子进程与模拟后端|
|`weights.json`|IF 记录要引用的 6 个权重文件。完整的 26 个文件以 #54 的 `models.json` 为准|

## 与 PR #54 的分工

|内容|以谁为准|说明|
|---|---|---|
|安装、预检、下载、推理、恢复核对|#54|本包原有的权重核对命令、环境核对和后端接入说明已删除|
|Linux 锁文件|#54 的 `linux.lock`|本包的 `lock-linux.txt` 已删除，差异见下|
|组名|IF|#54 用 N、C、D，导入时换成 `none`、`canny`、`depth`|
|结构指标的参照|几何边|#54 的 `metrics.json` 以输入 Canny 为参照，会偏向 canny 组。导入时另以几何边计算，两套都保留|

**锁文件差异**（删除前逐行比对，`3ffb042` 的 `lock-linux.txt` 对 `4f34abd` 的 `linux.lock`）：

- 共同的 45 个包版本和摘要全部相同。
- #54 多 5 个测试用的包：pytest 8.4.2、pluggy 1.6.0、iniconfig 2.1.0、pygments 2.19.2、colorama 0.4.6。
- torch 2.6.0 和 torchvision 0.21.0 两边都有，版本相同，来源不同：#54 取 PyTorch 官方的 cu124 文件，本包取 PyPI 文件，所以摘要不同。
- 因此总数是 52 对 47，没有只在本包出现的包。

## 导入规则

- 先核对 `settings.json`、输入图摘要、6 个权重摘要和逐行的运行标识，有一项不符就拒绝。输出图逐张核对摘要。
- 每次任务都留在分母里：没跑到的记为已计划，子进程意外退出的记为 `crash`。`run.py` 不写计划事件，计划时间取首次尝试的开始时刻。
- 近似纯色（三个通道标准差都小于 2）的图改记为 `blank_output`。
- 真实运行按量计费，IF 要求写预算，所以不给 `--budget` 就拒绝。实际费用不在 `run.py` 的记录里，留空。
- 冷热任一次有两组输出完全相同时拒绝比较，因为控制可能没有生效。
- 几何边指标另附 `source_score`，即原图自己的得分。原图边缘含阴影，F1 只有 0.81（一对一匹配）（容差取第一档），不能把 1.0 当满分。
- 带 `synthetic` 标记的行一律记为模拟，汇总拒绝比较。
- IF 不收空字符串。空负提示写 `null`，另由 `x_negative` 注明是编码空文本，不是全零嵌入。这是契约缺口，未改契约。
- `run.py` 会截断超长提示但不记录计数。当前提示为 40 个词元，空提示为 2，上限 77，未截断。计数所用词表的 `merges.txt` 与固定修订的 git 摘要一致。

## 模拟演练的规则

- 实验编号由配置、样本、权重清单和代码共同决定，任何改动都会换号。
- 批次、请求和计划任务先写入日志，再开始执行。日志只追加，每行带上一行的摘要。
- 总时限从首次会话算起，含中断后的停顿，续跑不会重新计时。
- 失败类别取自 [PX](../../../docs/management/Phase-02-PoC-Supplement.md)，另加 `interrupted` 和 `storage`。不自动重试，中断每组最多补跑 2 次。
- 子进程禁止联网和启动程序，名称像凭据的环境变量不会传入。这能防误用，不是沙箱。
- 模拟记录恒标为 `simulation`，不是实验证据。

## 检查

```bash
python -B -m pytest -q -p no:cacheprovider packages/B/EXP   # 平台环境，CPU
```

2026-12-26 在 Linux、Python 3.13 上 82 项通过，1 项跳过。跳过的一项直接调用 #54 的代码，在临时合并两边的目录里单独运行，通过。

|限制|说明|
|---|---|
|没有真实结果|导入只用手写的输出目录测过，数值是编的|
|Windows 未测|文件锁和子进程写了 Windows 分支，没有运行过|
|单一场景|自制场景只有一栋，结果须标为合成数据|
|平台|不是平台任务系统，不替代 R16e|

## 失败记录与离线交接

- 运行器和导入器只按固定失败类别生成对外错误说明，未知异常不转述原文。中止、数值异常、空白图与子进程超时分别映射到现有类别。原始 stderr 和逐行事件日志仅供本机排查。
- 模拟导出只附日志摘要，清单不含本地日志文件名。原日志保留在原目录，不改动摘要链。携带旧错误原文或残行时拒绝导出。完整恢复仍需另行备份原目录及源端清单。
- 有效尝试必须明确写出布尔型模拟标记，缺失、混用或以子进程退出冒充成功均拒绝。仅有退出码不能作为真实运行证据。
- 导出物仍包含实验配置、图像和 IF 记录，必须按样本许可逐项审查，不能直接外发。代码变化会生成新的模拟计划编号，旧版按原固定提交复核。
