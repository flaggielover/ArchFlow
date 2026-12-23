# R15c · 技术选型决策记录

状态：B 线候选稿，待 A 线复验、负责人签收。没有安装或运行任何选定组件。

对应条款 W34-06、用例 UC15。输入为 [R15b 模块划分](https://github.com/flaggielover/ArchFlow/blob/93f931ef7e4de2b1c6e005076548f190c49f16c6/packages/B/R15b/Modules.md)、[R01a 工具档案](https://github.com/flaggielover/ArchFlow/blob/48cbc560ff3f8d8f026720b572e2a8519b088cb3/packages/A/R01a/README.md)和[技术调查](../../../docs/research/Technology-Survey.md)。版本与许可于 2026-12-23 查自 PyPI 和 npm 的包元数据，逐项来源见第六节。

## 一、逐模块决定

|模块|选择|依据|没有选的方案，何时改选|许可与成本|
|---|---|---|---|---|
|工作台|Vue 3.5、TypeScript、Vite。平面图用 SVG|表单、项目树和对照视图较多，单文件组件便于一个人维护|React 19。需要只支持 React 的画布库时改选|MIT、Apache-2.0，免费|
|应用服务|Python 3.13 候选（见第三节）、FastAPI、Pydantic 2|图像、几何和推理生态都在 Python，少一套重复类型|TypeScript 服务加 Python 执行进程。团队扩大后再评估|MIT，免费|
|项目与版本|SQLite，经 SQLAlchemy 2 和 Alembic|本机单用户，不需要安装服务。备份方法见第四节|PostgreSQL。多机访问或写入争用经实测成为瓶颈时改选|公有领域、MIT，免费|
|文件|仓库外目录，按编号存放，摘要入库。图片用 Pillow 解码|能对账，也能人工检查|对象存储，多机时再用|MIT-CMU，免费|
|简报与模板|自研编译规则，不引入模板引擎|R02a 已固定段序和译词表，规则少，需要逐字节可复现|Jinja2。模板种类明显增多时再评估|无新增|
|任务|数据库任务表加一个执行进程|本机只有一块 GPU，本来就要逐个运行|Celery 5.7 还要另装消息服务。单进程成为瓶颈时再选|无新增|
|模型适配|先做两个离线模拟适配器，见第二节。本地 SDXL 和云端工具随后接入|两种能力不同的适配器才能验出接口是否通用。真实模型逐个获准后开启|只做一家会违背导师的多工具要求|见第二节|
|视图与条件|OpenCV、NumPy。深度优先用 Rhino 导出的深度通道|Canny 可离线复算。宿主深度来自真实几何|scikit-image。估计深度用 Depth Anything V2 Small，须另批权重|Apache-2.0、BSD-3-Clause，免费|
|参数化|Windows 桌面 Rhino 与 Grasshopper，先用文件交接|调查资料显示桌面启动时核验许可，无需按核时付费|Rhino.Compute 的服务器部署按核时收费。文件流程走通且步骤过多时再评估|需要 Rhino 席位，**尚未确认**|
|识读|推迟到第 7 周决定。候选 Qwen3-VL，先支持人工标注|没有授权样图，也没有实测|SAM 只能辅助选区，不给出类别|代码 Apache-2.0，权重逐个核|
|几何与制图|Shapely 2.2、ezdxf 1.4，拓扑规则自研|CPU 可测，许可宽松。墙、门、房间规则正是本项目的核心|CGAL。出现精度失败样本时再评估|BSD-3-Clause、MIT，免费|
|表达与场景|SVG 与图片交给 Illustrator。Blender 5 系列与 UE 用文件清单|先保证能独立复开，再谈自动化|宿主插件或远程控制|Blender 为 GPL，只分进程调用。Illustrator、UE 席位与条款**尚未确认**|
|教学与评价|自研记录表。学习助手用 Coze|导师指定 Coze。评价数据留在本机|Coze Studio 自托管，不能算作 Coze 实测|地域、额度和费用**尚未确认**|
|契约与测试|JSON Schema 2020-12、pytest、Vitest、Playwright|前后端能共用一套正反例|只用 Pydantic 模型会让前端依赖后端导出|MIT、Apache-2.0，免费|

## 二、图像模型

|用途|选择|依据|限制与改选|许可与成本|
|---|---|---|---|---|
|边缘、深度受控对照|SDXL Base 1.0 加同代 ControlNet，经 Diffusers|能固定底模、种子、步数和控制权重，云端工具做不到|8 GB 显存能否运行还没有实测。跑不通时按 PX 的停止条件处理，不自动转云|Open RAIL++，下载约 11.94 GB，**未获批**。本地无按次费用|
|跨工具成品比较|GPT-Image-2.6 Sunburst|R01a 核对了固定的公开型号和图像编辑接口|不当作可固定权重|每百万 token：文本输入 5、图像输入 8、图像输出 30 美元|
|跨工具成品比较|Nano Banana 2，接口固定 generateContent|沿用已登记样本，型号和费率可复查|官方向新项目推荐 Nano Banana 3。2 不可用时须重核 3 的资格与价格，另立批次|每百万 token：输入 0.50、文本输出 3、图像输出 60 美元|

三类工具目前都没有完整的实测资格。未获授权、预算和外发许可前，云端适配器保持关闭，可支出额度为零。GPT Image 与 Nano Banana 按指令改图，SDXL 按描述重绘，能力表须分开标明，不能把提示效果直接归因于模型优劣。

### 两个离线适配器

R16f 要求两种适配器接收同一请求。平台阶段用两个模拟适配器验收，不联网、不下载权重、不计费。

|项目|模拟重绘|模拟改图|
|---|---|---|
|模仿对象|SDXL 加 ControlNet，按描述重绘|云端改图工具，按指令修改|
|支持的字段|种子、步数、强度、引导系数、负向提示、卸载方式|质量档位|
|条件图|边缘、深度|不支持，报 `FIELD_UNSUPPORTED`|
|强度|支持|不支持，报 `FIELD_UNSUPPORTED`|
|种子|支持|未公开，不能发送|
|须演示的失败|显存不足|服务方拒绝、结果不明|

共同要求：

1. 同一视图、输入图、简报和提示能提交给两者，返回同样结构的 Run 和 Result。
2. 不支持或越界的字段报出字段位置，不静默忽略。
3. 相同请求返回相同字节的占位图，图上标明“模拟”。`simulated` 恒为 true，不进入真实模型的统计。
4. 断网时全部用例仍能通过。

字段与正反例在 [IF 提案](https://github.com/flaggielover/ArchFlow/pull/14)的能力表中，编号为 `cap_simsdxl0001` 和 `cap_simedit0001`。

R01b 还没有运行，所以本记录不含质量排名。它完成后若发现某个工具缺少必需的编辑能力，只复查上表对应一行，不影响平台部分。

## 三、两个 Python 环境

|环境|版本|原因|
|---|---|---|
|平台|代码最低 3.12。Windows 本机候选 3.13.17，**待预检后锁定**|NumPy 2.5.5 要求 3.12 以上。A 线报告本机没有常规的 3.12。[python.org](https://www.python.org/downloads/windows/) 的 3.12 安装包停在 2025-04 的 3.12.10，此后的 3.12 安全修复没有 Windows 安装包。3.13.17 有安装包，发布于 2026-10。[状态页](https://devguide.python.org/versions/)列出 3.13 支持到 2029-10|
|推理|Python 3.11.9，依赖照 [PoC 规格](../../../docs/management/Phase-02-PoC.md)|试验已围绕这组旧版本设计。3.11 支持到 2027-10|

两个环境都要新建，不借用本机其他项目的解释器或虚拟环境。

**本机离线预检。** 按[启动契约](../../../docs/management/Phase-02-Start.md)，GO 后由 A 线先在 Windows 本机新建的隔离目录执行，通过后再写平台代码。预检时断网，只用事先获准取得并核对过摘要的安装包，不需要密钥和权重。下列步骤都还没有运行。

|步骤|内容|通过条件|
|---|---|---|
|1|用 3.13.17 建空环境，从本地安装包目录安装，禁用在线索引|只用预编译包装完，`pip check` 无冲突|
|2|运行 `contracts/v1/check.py`|输出“通过”|
|3|SQLite 备份与恢复演练，步骤见第四节|写入进行中备份，恢复后核对全部通过|
|4|保存锁文件、许可清单和 Python、SQLite 的实际版本|作为 R15c 的后续证据附上|

本机预检通过就锁定 3.13.17。没有通过则写明失败的包，再决定是否退回 3.12.10，并记下它缺少后续安全修复。只核对过元数据：第六节的 Python 直接依赖在 3.12 和 3.13 上都有 Windows 64 位包或纯 Python 包。间接依赖没有逐个核对，也还没有实际安装。

**托管 CI 是可选补充。** 使用 GitHub 托管机器须由负责人另行批准，GO 不包含这项许可。获准后才在 Windows 与 Linux 上各测 3.12.10 和 3.13.17，共四组，重复上述步骤。没有获准、尚未运行或排队，都不阻塞本机启动。当前仓库没有任何 CI 配置。

第五、六节所说的“CI 预检”，在托管 CI 获准前指本机离线预检，四组结果只在获准后要求。

两个环境只通过契约和文件交换数据。这样升级平台不会改变实验条件，代价是要维护两份锁文件。

## 四、备份、风险与撤销

### SQLite 备份与恢复

数据库使用 WAL 模式，新提交的内容可能还在 `-wal` 文件里。[SQLite 文档](https://www.sqlite.org/wal.html)说明，主文件与 WAL 分开后可能丢失已提交的事务，甚至损坏。所以**运行中不得只复制主文件**，也不用文件复制工具拼凑三个文件。数据库只放本机磁盘，不放网络盘或同步盘。

备份：

1. 暂停清理和删除文件的操作，读写可以继续。
2. 用 [SQLite 在线备份接口](https://www.sqlite.org/backup.html)（Python 的 `sqlite3.Connection.backup`）一次复制全部页，写入临时文件名。
3. 在副本上运行 `PRAGMA integrity_check` 和 `PRAGMA foreign_key_check`，前者须为 `ok`，后者须无结果。
4. 按副本中的文件表复制图片等文件，逐个核对 SHA-256。先备份数据库再复制文件，因为文件总是先落盘再登记，副本引用的文件此时都已存在。
5. 写清单：时间、数据库摘要、迁移版本、各表行数、文件数和 SQLite 版本。全部通过后才改成正式文件名，否则保留上一份备份。

[`VACUUM INTO`](https://www.sqlite.org/lang_vacuum.html) 也能得到一致的副本，体积更小，作为备选。中途断电时它和在线备份的产物都按失败处理。

恢复校验：

1. 恢复到新的空目录，不覆盖现有数据。
2. 核对数据库摘要、完整性、外键、迁移版本和各表行数，再核对每个文件的摘要。
3. 用恢复的目录启动应用，打开一个项目并重放一条历史记录。
4. 全部通过后才切换，旧目录保留到负责人确认。

反例是在持续写入时只复制主文件，校验必须能发现行数或摘要与清单不符。

### 风险


|风险|怎样发现|怎样撤销|
|---|---|---|
|依赖在 Windows 上装不上|GO 后由 A 从空环境安装，保存锁文件和许可清单|退回上一组能安装的版本，更新本记录|
|SQLite 写入争用|重启、重复回执、并发读写和写入中备份测试|数据访问集中在一层，经迁移脚本换 PostgreSQL|
|大图在浏览器中卡顿|用获准的大图测缩放和定位|SVG 只画构件，底图改用分块图片|
|云端型号下线或改价|每次运行前核对型号和费率|关闭该适配器，新型号另立批次|
|GPL 组件影响分发|发布前核对依赖清单|Blender 只作独立进程，不并入本仓库代码|

## 五、签收前后仍需的证据

签收只确认选择和理由。下列项目是后续各包的验收条件，缺测不能当作胜出依据：

- A 线在 Windows 本机完成空环境安装。
- CI 预检四组结果，以及备份和恢复演练记录。
- 大图定位、断电恢复、重复回执三项测试。
- Rhino、SketchUp、Illustrator、UE 席位与 Coze 资格的回执。
- 权重下载和云端费用的单独批准。

## 六、软件来源

版本链接指向固定发行页，页内有许可和运行环境要求。许可取自该版本的包元数据，仓库取自包内登记的地址。只核对了元数据，没有下载或安装。锁定时以 CI 预检生成的锁文件为准。

**Python 平台依赖**

|包与版本|用途|许可|最低 Python|仓库|
|---|---|---|---|---|
|[fastapi 0.168.4](https://pypi.org/project/fastapi/0.168.4/)|应用服务|MIT|3.11|[fastapi/fastapi](https://github.com/fastapi/fastapi)|
|[uvicorn 0.58.0](https://pypi.org/project/uvicorn/0.58.0/)|应用服务|BSD-3-Clause|3.11|[Kludex/uvicorn](https://github.com/Kludex/uvicorn)|
|[pydantic 2.14.4](https://pypi.org/project/pydantic/2.14.4/)|应用服务|MIT|3.10|[pydantic/pydantic](https://github.com/pydantic/pydantic)|
|[python-multipart 0.0.37](https://pypi.org/project/python-multipart/0.0.37/)|上传|Apache-2.0|3.11|[Kludex/python-multipart](https://github.com/Kludex/python-multipart)|
|[SQLAlchemy 2.1.10](https://pypi.org/project/SQLAlchemy/2.1.10/)|数据访问|MIT|3.11|[sqlalchemy/sqlalchemy](https://github.com/sqlalchemy/sqlalchemy)|
|[alembic 1.20.1](https://pypi.org/project/alembic/1.20.1/)|数据库迁移|MIT|3.10|[sqlalchemy/alembic](https://github.com/sqlalchemy/alembic)|
|[pillow 13.0.0](https://pypi.org/project/pillow/13.0.0/)|图片解码|MIT-CMU|3.11|[python-pillow/Pillow](https://github.com/python-pillow/Pillow)|
|[numpy 2.5.5](https://pypi.org/project/numpy/2.5.5/)|视图与条件|BSD-3-Clause，附带 0BSD、MIT、Zlib、CC0-1.0|**3.12**|[numpy/numpy](https://github.com/numpy/numpy)|
|[opencv-python-headless 5.1.0.95](https://pypi.org/project/opencv-python-headless/5.1.0.95/)|视图与条件|Apache-2.0|3.6|[opencv/opencv-python](https://github.com/opencv/opencv-python)|
|[shapely 2.2.0](https://pypi.org/project/shapely/2.2.0/)|几何|BSD-3-Clause|3.11|[shapely/shapely](https://github.com/shapely/shapely)|
|[ezdxf 1.4.5](https://pypi.org/project/ezdxf/1.4.5/)|制图|MIT|3.10|[mozman/ezdxf](https://github.com/mozman/ezdxf)|
|[jsonschema 4.26.0](https://pypi.org/project/jsonschema/4.26.0/)|契约核对|MIT|3.10|[python-jsonschema/jsonschema](https://github.com/python-jsonschema/jsonschema)|
|[rfc8785 0.1.4](https://pypi.org/project/rfc8785/0.1.4/)|契约摘要|Apache-2.0|3.8|[trailofbits/rfc8785.py](https://github.com/trailofbits/rfc8785.py)|
|[pytest 9.2.0](https://pypi.org/project/pytest/9.2.0/)|测试|MIT|3.10|[pytest-dev/pytest](https://github.com/pytest-dev/pytest)|
|[httpx 0.29.0](https://pypi.org/project/httpx/0.29.0/)|接口测试|BSD-3-Clause|3.10|[encode/httpx](https://github.com/encode/httpx)|

**前端依赖**

|包与版本|用途|许可|Node 要求|仓库|
|---|---|---|---|---|
|[vue 3.5.48](https://www.npmjs.com/package/vue/v/3.5.48)|工作台|MIT|未声明|[vuejs/core](https://github.com/vuejs/core)|
|[vite 8.4.5](https://www.npmjs.com/package/vite/v/8.4.5)|构建|MIT|^20.19.0 或 >=22.12.0|[vitejs/vite](https://github.com/vitejs/vite)|
|[typescript 7.1.2](https://www.npmjs.com/package/typescript/v/7.1.2)|类型检查|Apache-2.0|>=16.20.0|[microsoft/TypeScript](https://github.com/microsoft/TypeScript)|
|[ajv 8.20.0](https://www.npmjs.com/package/ajv/v/8.20.0)|前端契约校验|MIT|未声明|[ajv-validator/ajv](https://github.com/ajv-validator/ajv)|
|[vitest 5.1.2](https://www.npmjs.com/package/vitest/v/5.1.2)|单元测试|MIT|^22.12.0、^24.0.0 或 >=26.0.0|[vitest-dev/vitest](https://github.com/vitest-dev/vitest)|
|[@playwright/test 1.66.1](https://www.npmjs.com/package/@playwright/test/v/1.66.1)|端到端测试|Apache-2.0|>=20|[microsoft/playwright](https://github.com/microsoft/playwright)|

- **机读元数据**：把包名和版本代入 `https://pypi.org/pypi/<包>/<版本>/json` 或 `https://registry.npmjs.org/<包>/<版本>`。例如 [NumPy 2.5.5](https://pypi.org/pypi/numpy/2.5.5/json) 的 `requires_python` 为 `>=3.12`。
- **SQLite**：随 Python 提供，属[公有领域](https://www.sqlite.org/copyright.html)。实际版本由 CI 预检记录。
- **opencv-python-headless**：包本身的脚本为 MIT，OpenCV 为 Apache-2.0，预编译包还附带 LGPL-2.1 的 FFmpeg，发布前须把随包许可文件列入清单。
- **推理依赖、模型权重与桌面软件**：不在本表，分别见 [PoC 规格](../../../docs/management/Phase-02-PoC.md)、R01a 和[技术调查](../../../docs/research/Technology-Survey.md)。
- **未选方案**：只作比较，没有逐项登记版本。

复查日期：R01b 完成时，或 2027-01-31，以先到者为准。
