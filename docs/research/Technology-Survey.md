# 候选技术与接口调查

初查 2026-12-22，增补 2026-12-23。T 编号按可独立评估的接入路径统计。O 编号对应[实现快照、最近推送和许可](Project-Evaluation-Matrix.csv)，L 编号对应[文献库](Literature-Library.csv)。维护中指仓库有近期更新信号，产品文档在列只说明接口有资料支持，未核服务承诺。难度按依赖、授权、数据转换及运行环境估计。没有执行推理、安装宿主或调用付费接口。

|编号|候选|需求|机制与输入输出|接口与教程|成熟度、维护与许可|资源与难度|适用边界|
|---|---|---|---|---|---|---|---|
|T01|Qwen3-VL|R03a|视觉编码和语言生成，图像加问题→描述或待核标签|本地推理及工具包，O10|研究发布，Apache-2.0 代码，权重逐个核|GPU，中高|裁块细字及幻觉要人工校对，L23 是早代研究|
|T02|SAM|R03b|点框提示→候选掩膜|Python 预测器，O13、L20|研究实现，Apache-2.0，旧版|本地模型，中|可辅助选区，不直接给建筑类别|
|T03|SDXL Base|R04c|潜空间条件去噪，文本与可选底图→图像|[模型卡](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0)，配套管线|公开权重，Open RAIL++-M，更新节奏待核|本地 GPU 或托管，高|宽高比和精修可控，精修会二次改动|
|T04|GPT Image|R01b|托管生成和编辑，文本与图像→图像|[图像接口](https://developers.openai.com/api/docs/guides/image-generation)|商用服务，文档可查，版本可变|云端计费，中|可作对照，先核上传权与可重放参数|
|T05|ControlNet|R05c|条件支路接入冻结骨干，边缘或深度→受控生成|O07、L06，管线可参考 O06|论文实现较旧，Apache-2.0 代码|本地或托管 GPU，高|控制图分辨率和权重须配套，不保证尺寸|
|T06|OpenCV Canny|R05a|梯度、抑制和双阈值，灰度图→边缘|[教程](https://docs.opencv.org/4.12.0/d7/de1/tutorial_js_canny.html)，O12|成熟库，Apache-2.0|本地 CPU，低|适合基线，阴影和文字造成伪线|
|T07|Depth Anything V2|R05b|单目估深，RGB→深度阵列|O11、L21，Python 脚本|研究发布，Small 为 Apache-2.0，较大权重见 O11 的 CC BY-NC 4.0|本地模型，中|相对值需约定黑白方向，优先对比真实深度通道|
|T08|ComfyUI|R05c|节点依赖编排，图与参数→图像和运行记录|O05，[变更记录](https://docs.comfy.org/changelog)|迭代中，GPL-3.0|本地或隔离服务，中|便于教学复盘，需锁定自定义节点|
|T09|Diffusers|R04c|模型、采样器、管线解耦，图像与参数→候选批次|O06，Python pipeline|活跃库，Apache-2.0|本地或托管 GPU，中|便于脚本对照，版本升级可能改变默认值|
|T10|CubiCasa5K|R09c|多任务预测及多边形后处理，平面图→墙与符号|O14、L10，训练与评估脚本|研究仓库，数据和代码许可分查|本地 GPU，高|需处理图例、字体、分辨率和后处理漂移|
|T11|RoomFormer|R09d|集合预测，扫描投影→有序角点|O16、L11，模型推理脚本|研究实现，MIT 代码，近期维护弱|本地 GPU，高|扫描模态与平面图不同，限作参考|
|T12|ezdxf|R09f|文档实体读写，坐标与图层→DXF|O17，[单位说明](https://ezdxf.readthedocs.io/en/stable/concepts/units.html)|维护中，MIT|本地 CPU，低|显式记录单位，交换后独立复读|
|T13|Shapely|R13a|平面谓词与布尔运算，坐标→关系或新几何|O19，[手册](https://shapely.readthedocs.io/en/stable/index.html)|维护中，BSD-3-Clause，底层依赖另核|本地 CPU，低|拓扑有效不代表建筑合法，另定公差和保护对象|
|T14|CGAL|R13b|计算几何内核，线段或多边形→交点及布尔结果|O20，C++ 包|维护中，逐包核许可|本地编译，高|精度策略候选，跨语言部署有成本|
|T15|Rhino|R04a|视口栅格化，3DM 视图→PNG|[视口命令](https://docs.mcneel.com/rhino/8/help/en-us/commands/screencapturetofile.htm)，O22 另作读写|商业桌面软件，版本化手册|本地席位，中|先文件交接，3DM 读写库不解算 GH|
|T16|Grasshopper / Compute|R06b|参数驱动数据流，定义与输入→几何及报错|[组件](https://developer.rhino3d.com/guides/grasshopper/what-is-a-grasshopper-component/)、[Compute FAQ](https://developer.rhino3d.com/en/guides/compute/compute-faq/)、O21|Windows 桌面核验本机许可，Windows Server 和 Linux 按核时计费，详见下文|本机或服务器，高|优先本机改参，远端先核并发、组件和计费|
|T17|SketchUp|R04b|场景视口→图像|[Ruby View.write_image](https://ruby.sketchup.com/Sketchup/View.html)|商业产品，API 有版本标注|桌面宿主，中|先导 PNG，不能假定 Web 版支持同一扩展|
|T18|Illustrator|R08b|图层与路径编排，SVG、位图→版面|[格式](https://helpx.adobe.com/illustrator/desktop/get-started/learn-the-basics/supported-file-formats-in-illustrator.html)、[开发入口](https://developer.adobe.com/illustrator/)|商业订阅，SDK 需按版复核|本地席位，中|先文件后脚本，复核链接图片、字体及蒙版|
|T19|Blender|R10b|脚本组装场景，对象表→场景和 GLB|O26，[Python 导出](https://docs.blender.org/api/main/bpy.ops.export_scene.html)、[glTF](https://docs.blender.org/manual/en/5.3/addons/scene_gltf2.html)|维护中，[GPL](https://www.blender.org/about/license/)，资产另核|本地 CPU，渲染可用 GPU，中|材质网络、程序节点可能需烘焙|
|T20|Unreal Engine|R10c|场景导入和实时展示，GLB→关卡|[glTF](https://dev.epicgames.com/documentation/en-us/unreal-engine/gltf-file-format-support-in-unreal-engine)、[Python](https://dev.epicgames.com/documentation/en-us/unreal-engine/scripting-the-unreal-editor-using-python)|版本化编辑器，[专有条款](https://www.unrealengine.com/license)|本地编辑器及 GPU，高|Python 限编辑器，不能假设运行时可用|
|T21|SVG|R14a|矢量元素与视区映射，坐标→可选图层|[viewBox](https://developer.mozilla.org/en-US/docs/Web/SVG/Reference/Attribute/viewBox)，O35 可选|浏览器标准，具体库许可另核|浏览器，低|核对缩放下拾取和大图性能，禁用不可信活动内容|
|T22|three.js|R14b|场景图与光栅渲染，GLB→交互预览|O30，GLTFLoader|维护中，MIT|浏览器图形加速，中|纹理、节点 ID 及大场景内存要测|
|T23|Coze API|R11c|发布智能体后对话与工具回传，消息→答复或待执行动作|[API](https://www.coze.com/open/docs/developer_guides/api_overview?_lang=en)、[教程](https://www.coze.com/open/docs/developer_guides/python_getting_started)、O36|服务条款另计，Python SDK 为 MIT|云端授权，中|地域、配额、工具越权与资料外发待查|
|T24|Coze Studio|R11b|自托管工作流编排，知识和问题→会话|O37，后端与前端分离|公开实现，Apache-2.0 代码|服务组及模型，高|仅作备选，不能直接认定等同指定 Coze 环境|
|T25|Nano Banana|R01a|图文参考→生成或编辑图|Gemini API，见下表|商业托管，型号迭代|云端，中|版本和字段随接口核对|
|T26|SD 3.5 Large|R05c|扩散主干及专用条件权重→图像|官方模型卡与示例|Community License|本地 GPU 或托管，高|门控权重，不能套用 SDXL 设置|
|T27|FLUX.1 原生控制|R05a|边缘或深度→图像|FluxControlPipeline|dev 非商业条款|本地 GPU，高|主干不同，非独立支路|
|T28|FLUX.1 独立控制|R05c|条件支路与底模→图像|FluxControlNetPipeline|社区权重，dev 条款|本地 GPU，高|需核对具体 Union 版本|

## 选型前应回答的问题

1. **生成**　同一张授权视图生成无控制、边缘和深度三组。保留每次提交、失败与停止原因。若托管模型不暴露种子或控制图，不纳入要求这些控制变量的因果对照，只参与成品盲评。
2. **几何**　以人工描线及可复开的 DXF 作比较基准。把自动识别错误、后处理误差和导出损失分开定位。先试平面谓词，再依据退化几何的失败样本决定是否引入更复杂的内核。
3. **软件互操作**　文件导入无需常驻服务，可优先检验；需要往返参数时再评价插件或 RPC。记录宿主版本、入口、单位、坐标轴、丢失项和人工步骤数。一条路径失败不表示相应必做项可取消。
4. **资源**　本机查询到约 8 GiB 独立显存。模型分辨率、批量、并发和宿主共用显存会改变峰值。候选方案从单样本记录峰值、耗时、错误与恢复，不能从硬件信息推出可运行模型。软件清单查询未确认专业宿主安装或席位。

## 模型证据及实测资格 · 2026-12-23

T01–T24 延续首轮，T25–T28 为新增路线。以下为当日官方页面与模型卡的文档核查，动态页面不保证将来仍可用。三类点名工具调研均有记录，已确认可实际测试的模型为 0，真实推理 0，模拟适配 0。未检查账户额度或接受模型条款。R01a 的资料覆盖不构成 R01b 的初评、R16f 的接入或 R17d 的实测通过。

|家族与状态|标识、接口及定位|可控项和不可比项|
|---|---|---|
|GPT Image · 商业受限|[图像指南](https://developers.openai.com/api/docs/guides/image-generation)的 Image API 支持生成和编辑，路径为 /v1/images/generations、/v1/images/edits。指南列 gpt-image-2.5-sunburst 与 gpt-image-2.5-flare；[生命周期表](https://developers.openai.com/api/docs/deprecations/)在部分替换建议中列 2.6 系列，页面存在版本差异|可核输出尺寸、质量、格式与压缩。按生命周期表，gpt-image-1、gpt-image-1.5 所列关闭日为 2026-10-23、2026-12-01，gpt-image-2 列为弃用且关闭日为 2027-02-10。旧型号不作默认入口，需届时核对授权与实际可调用 ID。无本地控制权重等价依据|
|Nano Banana · 商业受限|[官方模型选择](https://aistudio.google.com/docs/image-generation)将原版、2、Pro 对应 gemini-2.5-flash-image、gemini-3.1-flash-image、gemini-3-pro-image，另列 gemini-3.1-flash-lite-image、gemini-nano-banana-2.1 和 gemini-nano-banana-3。原版标为 legacy。[2 的版本页](https://aistudio.google.com/docs/models/gemini-3.1-flash-image)标为 Stable，不能将材料的 preview 后缀当作同一固定版本|生成指南用 Interactions，另有 [generateContent REST](https://ai.google.dev/api/generate-content) 的 POST /v1beta/models/{model}:generateContent。先核目标模型和接口组合。图文参考、会话历史、宽高比与尺寸档随型号记录，不把宣传分辨率套用全系列|
|Stable Diffusion · 权重及资源待核|SDXL Base 1.0 与对应 Canny、Depth 可查 [Diffusers SDXL ControlNet](https://huggingface.co/docs/diffusers/en/api/pipelines/controlnet_sdxl)。[SD 3.5 Large 控制模型](https://huggingface.co/stabilityai/stable-diffusion-3.5-controlnets)另列同代专用文件|按管线登记随机源、调度器、步数、引导、图生图强度、controlnet_conditioning_scale 和控制区间。不能跨代互挂，也不能把不同运行环境的同一数字种子视为相同噪声|
|FLUX · 补充候选|[Diffusers FLUX 指南](https://huggingface.co/docs/diffusers/en/api/pipelines/flux) Canny、Depth 节使用 FluxControlPipeline，条件进入替代主干。独立 [Union Pro 2.0](https://huggingface.co/Shakker-Labs/FLUX.1-dev-ControlNet-Union-Pro-2.0) 示例另装 FluxControlNetModel 和 FluxControlNetPipeline|原生 Canny/Depth 变更了模型，不能混入固定底模的附加 ControlNet 消融。schnell 不自动继承 dev 配套控制能力。FLUX.2 仅留线索|

### 权重版本定位

核对 Hugging Face 模型 API 的 ID、提交、目录和模型卡许可字段。点击固定版本可查对应文件。下表是权重证据清单，不另算技术项。未下载或载入权重，未确定再分发资格。代码许可不自动适用于模型、训练集或输出。

|固定模型卡及目录|代表文件|许可线索|
|---|---|---|
|[diffusers/controlnet-canny-sdxl-1.0](https://huggingface.co/diffusers/controlnet-canny-sdxl-1.0/tree/eb115a19a10d14909256db740ed109532ab1483c)|diffusion_pytorch_model.fp16.safetensors|openrail++|
|[diffusers/controlnet-depth-sdxl-1.0](https://huggingface.co/diffusers/controlnet-depth-sdxl-1.0/tree/17bb97973f29801224cd66f192c5ffacf82648b4)|diffusion_pytorch_model.fp16.safetensors|openrail++|
|[black-forest-labs/FLUX.1-Canny-dev](https://huggingface.co/black-forest-labs/FLUX.1-Canny-dev/tree/bb3be1ece3394e7e5aefb4639a1f05860b050f6c)|flux1-canny-dev.safetensors|flux-1-dev-non-commercial-license|
|[black-forest-labs/FLUX.1-Depth-dev](https://huggingface.co/black-forest-labs/FLUX.1-Depth-dev/tree/2bac885524b51f94bb794a31d9fba21d4c64e409)|flux1-depth-dev.safetensors|flux-1-dev-non-commercial-license|
|[Shakker-Labs/FLUX.1-dev-ControlNet-Union-Pro-2.0](https://huggingface.co/Shakker-Labs/FLUX.1-dev-ControlNet-Union-Pro-2.0/tree/5d700aaad96c5ddcdf8a38ef9b22a82aac2c38e5)|diffusion_pytorch_model.safetensors|flux-1-dev-non-commercial-license|
|[black-forest-labs/FLUX.1-dev](https://huggingface.co/black-forest-labs/FLUX.1-dev/tree/45d95c497444bbaebe766e1528792fc9158c0c3a)|flux1-dev.safetensors|flux-1-dev-non-commercial-license|
|[black-forest-labs/FLUX.1-schnell](https://huggingface.co/black-forest-labs/FLUX.1-schnell/tree/169573f54945f633efbe126a40a5676b4228363c)|flux1-schnell.safetensors|apache-2.0|
|[stabilityai/stable-diffusion-3.5-controlnets](https://huggingface.co/stabilityai/stable-diffusion-3.5-controlnets/tree/0ef9181e00e9577948d37b23b43f443015a8fc44)|sd3.5_large_controlnet_blur.safetensors、sd3.5_large_controlnet_canny.safetensors、sd3.5_large_controlnet_depth.safetensors|stabilityai-ai-community|
|[stabilityai/stable-diffusion-3.5-large](https://huggingface.co/stabilityai/stable-diffusion-3.5-large/tree/371acb7e6e7999a3f8b9e17e4582105f3633a0ef)|sd3.5_large.safetensors|stabilityai-ai-community|
|[stabilityai/stable-diffusion-xl-base-1.0](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/tree/462165984030d82259a11f4367a4eed129e94a7b)|sd_xl_base_1.0.safetensors|openrail++|

### 统一输入和评估规则

以住宅主体和层数、场地与邻接、不可更改区域、材质、光照天气、相机投影与视角、风格为独立字段。标明单位与缺省值，固定槽位版本、编译文本及模型特有改写。保留底图摘要、旋转、归一变换、掩膜和输入使用权。材质看选区内外，风格看参照与构图，光影看方向和遮挡，分别打分。

1. 第 3–4 周登记三家族，分开列资料、许可、可测、成功、拒绝、失败及未测原因。样本按手绘、两类白模、深度与立面分层，数量待资源和授权核定。记录排队、推理、失败分母、成本与峰值，未开放的值填未知。
2. 第 7–8 周同源同题跨模型比较成品。分别报告可共同支持的任务子集和模型专有设置。不能因不支持强度而悄悄删除字段。盲评顺序随机，结构、语义与美感分列。边缘重叠需对齐并固定提取方式，不能代替房间拓扑正确性。
3. 第 9–10 周同底模控制消融，固定相机、标准图、文本、随机源及共同采样设置。比较无控制、边缘和深度三组，记录预处理器、近远和实际控制强度。另固定控制方式比较 GH 的 A/B 变体。深度与原图视角不符应退出配对。
4. 本机 nvidia-smi 再查为 RTX 4060 Laptop GPU，报告总显存 8188 MiB。不能据此断言任何管线流畅。模型大小、精度、卸载、图像面积、批量与宿主争用均待测。R2 中价格、固定显存门槛及强制组合两种框架的建议不作为决策。

## 专业软件边界复核 · 2026-12-23

|对象|本轮官方证据和候选接入层|通过前仍需核实|
|---|---|---|
|Rhino、GH|优先在本地授权宿主改参、固定视图和文件交接。O22 的 3DM 读写不解算 GH。O50、O51 为可选插件桥接|组件、授权、警告、镜头和回滚。自动改模与远程求解均非转录硬要求|
|Rhino.Compute|[2026-03-18 公告](https://discourse.mcneel.com/t/rhino-9-feature-rhino-compute-on-linux/217111)标明 Rhino 9 Beta，不建议生产。列 Ubuntu Server 24.04、Amazon Linux 2023 的 x64 与 arm64。[Linux 指南](https://developer.rhino3d.com/guides/compute/compute-linux-getting-started/)说明虚拟机与容器路径|Linux 包括本地容器均需 Core-Hour Billing 令牌。先核授权、核心数和运行时长，另核系统版本及第三方插件兼容性|
|SketchUp|桌面 Ruby View.write_image 见 T17；[C SDK](https://developer.trimble.com/docs/sketchup/tools/sdk)可独立读写 SKP|文件解析不保证桌面视口效果或插件可用，优先场景 PNG|
|DXF 与 AutoCAD|[ezdxf 1.4.5 Drawing.audit](https://ezdxf.readthedocs.io/en/stable/drawing/drawing.html#ezdxf.document.Drawing.audit)会检查并尝试修复，不能修复的进入 Auditor.errors。[APS](https://aps.autodesk.com/automation-apis)为另行评估的云端路线|保存审计前副本与修复日志，序列化后重新读盘，再在约定目标软件独立复开并核对第二尺寸、图层和开口。APS 未启用|
|Illustrator|[官方脚本入口](https://helpx.adobe.com/au/illustrator/desktop/automate-visualize-data/automate-actions/install-and-run-scripts.html)供桌面辅助，先用 SVG、PDF 与位图交接|不能用 InDesign 资料推定 Illustrator 的服务端授权，插件和字体待核|
|Blender|[命令行文档](https://docs.blender.org/manual/en/4.2/advanced/command_line/arguments.html)列后台和 Python 选项。候选为受控文件输入及离线组装|4.2 命令与 T19 的其他版本文档不可混作同版联调。进程分离不自动解决许可|
|UE|T20 Python 限编辑器。[Remote Control](https://dev.epicgames.com/documentation/unreal-engine/remote-control-for-unreal-engine)为单独功能，打包和游戏模式默认关闭|离屏、推流、刷新、资源和安全条件另验，暂不部署|
|Coze|[官方仓库安装段](https://github.com/coze-dev/coze-py#installation)及 [PyPI](https://pypi.org/project/cozepy/) 指向发行名 cozepy，coze-py 是仓库名。国内与国际 API 基址分开|地域、发布权限、计费与请求大小逐接口确认。未核统一 50 MB 上限，不用模拟回执冒充线上成功|

### R06 组的 Rhino.Compute 预算依据

2026-12-23 查阅 McNeel 的 [Compute FAQ](https://developer.rhino3d.com/en/guides/compute/compute-faq/) 和[官方计费说明](https://developer.rhino3d.com/guides/compute/core-hour-billing/)。项目尚未确认授权或预算。

- 普通 Windows 桌面在启动时核验 Rhino 许可，Compute 不另收费。
- Windows Server 按 Rhino 运行时间计费，每核时 0.10 美元，按分钟折算。以 4 核运行 30 分钟为例，许可费为 0.20 美元，与请求次数无关。
- Windows Server 和 Linux 均采用 Core-Hour Billing。教育版与商业版许可均不能直接用于核时计费，须使用不含任何许可证的团队。价格页明确列出的是 Windows Server 费率，Linux 部署前另核适用费率。
