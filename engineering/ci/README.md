# CI · Windows 本机离线预检

对应 [R15c](../../packages/B/R15c/Decisions.md)。开工基准 b3605be，现用 IF 1.0.1（7c9ba49），A 独占本目录。仅本地进程，未配置托管任务。所有命令从干净检出根目录运行，保留 LF。

## 固定输入

- Windows x64。项目专用 [CPython 3.13.17](https://www.nuget.org/packages/python/3.13.17) 解压后使用 tools/python.exe，PSF 许可见包内 LICENSE.txt。归档 14826465 字节，SHA-256 为 dce409744b088f94c6e37ba41f8100c384c27e029e843237364c602d30d475e5。实际 pip 26.2.2。Node 24.18.0，npm 12.0.0，PowerShell 7。
- [41 个 wheel](licenses.csv)，84622073 字节，PyPI 发行元数据许可和文件地址逐项列出。[锁文件](requirements.lock)只锁 Windows x64 普通 CPython 3.13 这一组制品。已核发行摘要。npm 锁含各平台可选项、许可及完整性，本机装入 65 包，压缩 36796714 字节。分发前另核二进制附带许可。
- 准备好只含这些制品的本地目录和 npm 缓存。已有缓存直接跳过联网。首次在获准环境用专用 Python 执行 `python -m pip download --only-binary=:all: --require-hashes -r engineering/ci/requirements.lock -d <轮包目录>`。将两个 package 文件复制到仓库外空目录，在其中运行 `npm ci --cache <缓存目录> --ignore-scripts --no-audit --no-fund`。不下载浏览器、权重或样本。

## 复跑

在独立 pwsh 进程传入绝对路径，Target 必须是仓库外不存在的本机目录。

```powershell
pwsh -NoProfile -File engineering/ci/run.ps1 -Python $Python -Wheels $Wheels -Cache $Cache -Target $Target
```

空环境安装与校验使用 Python 审计钩子拒绝套接字连接、禁索引、禁缓存并核对所有散列，npm 限离线、禁安装脚本。没有断开整机网络。失败返回非零，保留目标目录供排查。回退时停用该目标，原工作区和数据库不切换。不要在源码目录安装 npm 依赖。

以下为 IF 1.0.0 历史结果。本地 2026-12-23 实测 pip check 无冲突，IF 清单与 Python 57/10/118 通过。Node Ajv 复核 57 正例和 57 版本错误，只检查结构。SQLite 3.50.4 在写事务未提交时在线备份，另目录核库、外键、迁移号、行数、摘要、文件和历史，检出只复制主文件及损坏附件。使用最小住宅项目读回程序与合成文本，完整 Web 应用接入后还须复验业务恢复。ezdxf 首次扫描跳过一个无法解析的系统字体，不作为制图验收。脚本只在测试目录写入，未切换任何生产库。

## Windows 复验摘录 · 2026-12-23

启用 core.autocrlf 的隔离 checkout-index 中，IF 清单和检查器仍与固定摘要一致。修改副本中检查器一行注释后，测试以 1 退出并报告“IF 检查器摘要不一致”。实际未改契约。运行器校验 Node、npm 版本。审计钩子额外拒绝 DNS 查询、发送和派生进程等审计事件，无法隔离原生代码。只运行已审查的本地依赖。

```text
No broken requirements found.
正例：57 条记录，0 个错误
应放行的变化：10 个
反例：118 个
通过
Python 3.13.17 SQLite 3.50.4 WAL 写中备份、隔离恢复、历史读回、丢 WAL 与附件损坏检查通过
added 65 packages in 2s
IF 结构检查通过，57 条正例、57 条版本错误。跨记录检查见 Python 回放。
```
