# R16b · 住宅项目管理

W56-02 / UC17，A 独占 packages/A/R16b，迁移号 0001。上游 [CI 21a2225](https://github.com/flaggielover/ArchFlow/pull/16)、[R16a 7acc680](https://github.com/flaggielover/ArchFlow/pull/21)，[Project 1.0](../../../contracts/v1/schemas/project.schema.json)。独立候选使用自己的测试入口，未改动工作台，合入顺序为 CI、R16a、R16b。

## 启动候选

使用 CI 预检环境。PowerShell 从检出根目录运行，$Target 为 CI 输出绝对路径，$Data 为本机仓库外专用 NTFS 空目录，后续重启沿用同一位置。禁止使用网络盘、同步盘或用户文件目录。只在本机单用户环境使用。

```powershell
$P = Join-Path $Target 'python/Scripts/python.exe'
& $P -B -m pytest -p no:cacheprovider -q packages/A/R16b
& $P -B -m packages.A.R16b.demo $Data
```

打开 [本机项目库](http://127.0.0.1:8788/)，创建两个同名项目，按编号选其中一个改名。Ctrl+C 停止，用同一命令重开，核对两条记录。归档不可通过页面撤回，需确认后执行。当前没有删除操作。服务只监听回环地址。

## 自动验证

使用另一个空的测试库，另备仓库外空目录 $Out 保存测试编号和截图。浏览器测试会创建和归档测试项目，勿对日常库执行。已有 Edge 直接使用，Linux 可设 ARCHFLOW_BROWSER_PATH 指向已有 Chromium。服务启动后在另一终端根目录运行第一条命令。用同一个测试库重启服务后执行第二条。

```powershell
node packages/A/R16b/browser.mjs create $Target $Out
node packages/A/R16b/browser.mjs restart $Target $Out
```

## 接口和边界

- 服务通过 routes.install 注入可信的本机工作区主体。GET、POST /api/projects 列举和新建，GET、PATCH /api/projects/{project_id} 切换、改名、归档。客户端不能指定所有者。名称可重复，使用服务器生成的编号定位，每次更新要求原 updated_at 作为 expected，旧版本拒绝覆盖。单机演示为固定本地身份，无远程账户体系，不防同一系统用户直接访问本地库。
- 本地 SQLite 开启 WAL 和外键，SQLAlchemy 管连接，Alembic 管升级。文件和任务目录只按已核归属的项目编号定位，归档后不发放可写目录。当前通过同名标记文件验证隔离，真正的原件、任务和回执在后续包分别验收。
- 从无项目表的上一版可以重复升级。在隔离空库中用 Projects(root).migrate(rollback=True) 验证回退。非空库拒绝破坏性降级，保留原库，在独立目录按 R15c 备份恢复流程验证后再切换。创建失败仅回收本次产生的空目录。重启不清理孤立目录。未自动恢复或替换现有文件。
- Windows 自测使用 CI 环境，pytest 覆盖两项目、另一身份、目录归属、并发更新、强制写入失败、合约和回退。固定版本的 Starlette TestClient 对 httpx 发出弃用提示，未修改 CI 锁。无模型调用或额外费用。

## 文件接入前的恢复保护

每次建连前复核库和日志文件。存在 prj_ 目录而主库缺失或为零字节时停止服务，保留现场。请在新目录用已校验的整套备份恢复，核对外键、版本、行数及原件摘要后切换。不会凭目录自动重建索引。

仅由启动代码按登记顺序传入 migrate(extensions=...)，每个目录必须是受信代码的绝对路径，禁止从请求读取。缺省只加载 0001。降级到指定父版本用 rollback=True 和 target，非空表禁止删除。
