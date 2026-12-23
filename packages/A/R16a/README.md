# R16a · 启动本地工作台

W56-01 / UC16。A 线独立候选，读 [IF 1.0.0](../../../contracts/v1/README.md)，上游 [CI 21a2225](https://github.com/flaggielover/ArchFlow/pull/16)，只写本目录。FastAPI 单进程提供本机接口，Vue 3 + TypeScript + Vite 构建浏览器工作台。线稿是手工构造的界面示意图。没有模型服务或用户数据。

## 启动

1. 在独立目录按 CI 文档用 Windows x64、Python 3.13.17、Node 24.18.0、npm 12.0.0 完成空目录预检。保留输出，下面的 $Target 指该输出目录。CI 尚未合入时从其固定提交单独准备。
2. 在本包检出根目录打开 PowerShell，设置 $Target 后运行下列命令。保持终端运行，在浏览器打开 [本机页面](http://127.0.0.1:4173/)。仅供本机开发。需空闲 TCP 4173 与 8787，无需密钥、管理员权限或联网。

```powershell
$P = Join-Path $Target 'python/Scripts/python.exe'
& $P -B -X utf8 packages/A/R16a/start.py run
```

3. 比对终端的 instance 和 request 与页面值。重新检查时请求编号变，后端实例不变。展开详情查看版本和最近十次检查。按 Ctrl+C 停止，页面不再提供服务。临时前端构建在 CI 输出中运行，退出清理，不向仓库安装包。

## 验证与回退

- 使用同一个 $P 执行 `& $P -B -X utf8 packages/A/R16a/start.py test`。需已安装 Edge 和 CI 中的 Playwright。仅访问回环地址，独立启动与停止本次测试的后端，验证新请求、日志、HTTP、页面一致，后端拒绝连接时定位故障，重启后新实例、窄屏及异常响应。测试产生的 ECONNREFUSED 是主动断线步骤。可指定环境变量 ARCHFLOW_CAPTURE 为仓库外截图目录。不会安装浏览器。
- 分开诊断时将 run 改为 frontend，在另一个终端将 run 改为 backend。只启动前端后点重试，应显示 8787 端口诊断。启动后端并重试应恢复。端口被占用时先核对已有服务，禁止终止未知进程。
- 回退时停止本包进程，保留 CI 环境。无数据库写入、迁移或外部计费。CI 的 Windows 安装步骤与本包的真实浏览器验收分开记录。

建议只用 Ctrl+C 正常停止。运行模式下父进程关闭控制管道时 Node 会停止本次后端。直接强制杀进程仍可能遗留构建目录。测试优先使用 ARCHFLOW_BROWSER_PATH 指定的已安装 Chromium 可执行文件，未设置时以 ARCHFLOW_BROWSER 选择渠道，默认 msedge。HTTP 错误与格式异常统一显示“响应异常”，网络请求失败和超时显示“连接失败”。本机代理无法访问后端时可能返回 HTTP 500。
