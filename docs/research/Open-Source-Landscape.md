# 开源与公开实现调查

采集于 2026-12-22。定向检索建筑生成、矢量化、专业软件和交互工具，按仓库规范地址去重。核实 37 个公开代码候选的仓库、README、默认分支提交及文件树，其中 13 个抽查关键源码。公开可读不等于允许复制。未构建、未运行、未验证发布包，不能用星数推断质量。

## 评分规则

[矩阵](Project-Evaluation-Matrix.csv)使用 0、1、2 档。每项贡献为权重乘档位再除以 2。未知项保持空缺语义，分列已知贡献和已知权重，不补零、不归一化、不据此跨覆盖率排名。每行主语言取 GitHub 统计，并非完整依赖，例如以 Notebook 为主的仓库仍可能使用 Python。证据列固定到提交和模块，最近推送采用采集时仓库级 pushed_at，可能来自其他分支。

|维度|权重|判据和局限|
|---|---|---|
|需求匹配|25|以功能、需求及风险列为据。直接提供目标核心操作为 2，提供中间表示、周边组件或输入不同为 1。无关项淘汰|
|代码和架构质量|20|只评源码抽查所见的接入边界。接口与职责可拆分使用为 2，与宿主、特定模型或共享状态耦合为 1。未抽查未知，不能推断整体可靠性|
|复用性|20|可经现有接口、工具或文件独立调用为 2，需改造流程或数据适配为 1。仅参考或拟自研不推断可复用性|
|维护活动|10|未归档且距采集日不超过 90 天为 2，91–365 天为 1，更久或归档为 0。不能证明问题响应速度|
|文档和复现线索|10|README 加根目录示例、样例、演示、文档或示例笔记为 2，仅检出 README 为 1。规则只检查入口，未据此判定复现成功|
|许可兼容|10|记录 GitHub 识别的 SPDX 或未分类状态。分发方式、组合及模型条款未定，兼容分一律未知。使用前复核固定版本的 LICENSE、依赖及资产条款|
|资源门槛|5|按建议接入路径估计，普通桌面或浏览器为 2，需模型加速、专业宿主或外部服务为 1，多服务或另备大型资产库为 0。不表示实测成本|

集成难度低表示标准库或文件操作，中表示需适配器或环境固定，高表示涉及训练、跨宿主、旧依赖或额外资产。分类是候选处置。Direct Integration 表示保留工具边界，Secondary Development 表示需定制且先核授权，Independent Implementation 表示自行编写目标功能，Reference Only 表示只借鉴思路。技术直接接入仍受许可审查约束。

## 项目与处置

|编号|仓库|用途|建议|首要限制|
|---|---|---|---|---|
|O01|[HomeDiffusion/HomeDiffusion](https://github.com/HomeDiffusion/HomeDiffusion)|住宅改造草图控制 · R05c|Reference Only|演示端限制生产负载，旧模型依赖|
|O02|[anibue/ControlNet-Stable-Diffusion-Architectural-Renderings](https://github.com/anibue/ControlNet-Stable-Diffusion-Architectural-Renderings)|草图到建筑表现 · R05c|Secondary Development|训练资料和权重可得性待查|
|O03|[xin1118/Floor-ControlNet-FCD](https://github.com/xin1118/Floor-ControlNet-FCD)|掩膜与气泡图生成平面 · R09d|Reference Only|布局图不含可靠拓扑，数据权利另核|
|O04|[benrugg/AI-Render](https://github.com/benrugg/AI-Render)|Blender 中渲染联动 · R07a|Secondary Development|插件与宿主版本耦合|
|O05|[Comfy-Org/ComfyUI](https://github.com/Comfy-Org/ComfyUI)|节点图调度 · R05c|Direct Integration|第三方节点版本漂移|
|O06|[huggingface/diffusers](https://github.com/huggingface/diffusers)|带条件的图生图管线 · R04c|Direct Integration|管线与模型家族需匹配|
|O07|[lllyasviel/ControlNet](https://github.com/lllyasviel/ControlNet)|空间条件注入 · R05c|Reference Only|旧训练环境及底模依赖|
|O08|[AUTOMATIC1111/stable-diffusion-webui](https://github.com/AUTOMATIC1111/stable-diffusion-webui)|图像横评界面 · R01b|Reference Only|扩展设置影响公平对照|
|O09|[invoke-ai/InvokeAI](https://github.com/invoke-ai/InvokeAI)|本地创意生成平台 · R08a|Reference Only|版本管理不能直接表达设计取舍|
|O10|[QwenLM/Qwen3-VL](https://github.com/QwenLM/Qwen3-VL)|多模态图文问答 · R03a|Secondary Development|仓库现为 Qwen3-VL，权重需按代际核验|
|O11|[DepthAnything/Depth-Anything-V2](https://github.com/DepthAnything/Depth-Anything-V2)|单目深度 · R05b|Direct Integration|相对尺度及不同权重条款|
|O12|[opencv/opencv](https://github.com/opencv/opencv)|图像处理与边缘 · R05a|Direct Integration|纹理和注释会产生伪边缘|
|O13|[facebookresearch/segment-anything](https://github.com/facebookresearch/segment-anything)|可提示掩膜 · R03b|Secondary Development|掩膜仍需专业标签|
|O14|[CubiCasa/CubiCasa5k](https://github.com/CubiCasa/CubiCasa5k)|平面符号与墙多边形 · R09c|Secondary Development|数据许可和图例域差异|
|O15|[art-programmer/FloorplanTransformation](https://github.com/art-programmer/FloorplanTransformation)|平面栅格转矢量 · R09b|Reference Only|跨代框架和预处理难复现|
|O16|[ywyue/RoomFormer](https://github.com/ywyue/RoomFormer)|扫描重建房间多边形 · R09d|Reference Only|三维扫描投影与设计底图分布不同|
|O17|[mozman/ezdxf](https://github.com/mozman/ezdxf)|DXF 文档读写 · R09f|Direct Integration|文件合法不保证建筑语义正确|
|O18|[LibreCAD/LibreCAD](https://github.com/LibreCAD/LibreCAD)|二维 CAD 独立复开 · R09f|Direct Integration|字体与特定 DXF 实体支持须实测|
|O19|[shapely/shapely](https://github.com/shapely/shapely)|平面关系判断 · R13a|Direct Integration|无法自动区分门洞和缺墙|
|O20|[CGAL/cgal](https://github.com/CGAL/cgal)|几何运算与精确内核 · R13b|Reference Only|模块许可与 C++ 构建成本|
|O21|[mcneel/compute.rhino3d](https://github.com/mcneel/compute.rhino3d)|远程 GH 求解 · R06b|Secondary Development|运行时计费、组件及并发隔离|
|O22|[mcneel/rhino3dm](https://github.com/mcneel/rhino3dm)|3DM 几何交换 · R06c|Direct Integration|不能代替 GH 求解器|
|O23|[ladybug-tools/ladybug-grasshopper](https://github.com/ladybug-tools/ladybug-grasshopper)|环境分析可视化组件 · R06b|Reference Only|环境分析超出本轮造型目标|
|O24|[ladybug-tools/dragonfly-core](https://github.com/ladybug-tools/dragonfly-core)|街区建筑模型抽象 · R06a|Reference Only|尺度和热工语义超出参数字典|
|O25|[IfcOpenShell/IfcOpenShell](https://github.com/IfcOpenShell/IfcOpenShell)|IFC 构件几何交换 · R09c|Reference Only|IFC 模型与二维线稿信息不对等|
|O26|[blender/blender](https://github.com/blender/blender)|三维资产与场景编排 · R10b|Direct Integration|脚本需固定宿主版本|
|O27|[nv-tlabs/ATISS](https://github.com/nv-tlabs/ATISS)|自回归室内物件布局 · R10a|Reference Only|数据集和家具类别限制|
|O28|[UCSB-AI/LayoutGPT](https://github.com/UCSB-AI/LayoutGPT)|文字到布局规划 · R10a|Reference Only|语言模型输出解析不稳定|
|O29|[allenai/Holodeck](https://github.com/allenai/Holodeck)|语言驱动场景组装 · R10b|Secondary Development|资产库、推理服务和仿真依赖|
|O30|[mrdoob/three.js](https://github.com/mrdoob/three.js)|浏览器 GLB 预览 · R14b|Direct Integration|纹理扩展与对象映射要核验|
|O31|[xeokit/xeokit-sdk](https://github.com/xeokit/xeokit-sdk)|Web BIM 查看 · R14b|Reference Only|转换流程与再分发许可|
|O32|[furnishup/blueprint3d](https://github.com/furnishup/blueprint3d)|联动平面与场景编辑 · R14a|Independent Implementation|旧构建链，不能假定满足约束回滚|
|O33|[ThatOpen/engine_components](https://github.com/ThatOpen/engine_components)|Web BIM 组件 · R14b|Secondary Development|依赖格式转换与组件版本|
|O34|[paperjs/paper.js](https://github.com/paperjs/paper.js)|二维矢量路径交互 · R14a|Direct Integration|对象 ID 需另行维护|
|O35|[svgdotjs/svg.js](https://github.com/svgdotjs/svg.js)|SVG 元素编辑 · R08b|Direct Integration|与 Illustrator 字体和样式映射待验|
|O36|[coze-dev/coze-py](https://github.com/coze-dev/coze-py)|聊天及工具回传 · R11c|Direct Integration|发布、鉴权、地域与配额|
|O37|[coze-dev/coze-studio](https://github.com/coze-dev/coze-studio)|可部署的智能体平台 · R11b|Reference Only|自托管成本且与云端功能不保证等价|

## 源码抽查与接入试验建议

### O01　[HomeDiffusion/HomeDiffusion](https://github.com/HomeDiffusion/HomeDiffusion) · R05c

[源码定位](https://github.com/HomeDiffusion/HomeDiffusion/blob/848b613bb60ee062dd3d329c13a749697edd04e9/src/home_diffusion.py)。process 将输入、场景、风格和线检测参数集中处理，MLSD 与 CUDA 模型在入口装载。

界面和推理状态耦合，难隔离多次会话。借鉴结构条件分栏，复刻同图不同阈值时需要导出线图，避免调用公共演示。

建议 Reference Only。复现与接入难度为高，主要门槛为模型及 GPU。演示端限制生产负载，旧模型依赖。

### O05　[Comfy-Org/ComfyUI](https://github.com/Comfy-Org/ComfyUI) · R05c

[源码定位](https://github.com/Comfy-Org/ComfyUI/blob/dd235f0d0f3b43079258702d99e97f6ceba9f1d9/execution.py)。PromptExecutor 与 CacheSet 分开组织执行及缓存。

按运行号保存工作流、节点包版本和模型清单。改动外部模型但复用旧节点缓存会污染对照，需用冷启动重放验证。

建议 Direct Integration。复现与接入难度为中，主要门槛为模型及 GPU。第三方节点版本漂移。

### O06　[huggingface/diffusers](https://github.com/huggingface/diffusers) · R04c

[源码定位](https://github.com/huggingface/diffusers/blob/6edb1d812d10133d8f76ffe8c7cd2a823ca63798/src/diffusers/pipelines/controlnet/pipeline_controlnet_img2img.py)。StableDiffusionControlNetImg2ImgPipeline 将输入检查、控制图准备和时间步选择拆开。

适合把参数显式映射到管线。用不等宽高的两张图检验预处理是否改变对齐，检查点不兼容应在提交前报错。

建议 Direct Integration。复现与接入难度为中，主要门槛为模型及 GPU。管线与模型家族需匹配。

### O07　[lllyasviel/ControlNet](https://github.com/lllyasviel/ControlNet) · R05c

[源码定位](https://github.com/lllyasviel/ControlNet/blob/ed85cd1e25a5ed592f7d8178495b4483de0331bf/cldm/cldm.py)。ControlNet、ControlledUnetModel 和 ControlLDM 在模型层连接，make_zero_conv 构造连接层。

可用于解释条件支路和锁定骨干。与特定模型配置耦合，先以固定底模验证，再比较管线包装的差异。

建议 Reference Only。复现与接入难度为高，主要门槛为模型及 GPU。旧训练环境及底模依赖。

### O14　[CubiCasa/CubiCasa5k](https://github.com/CubiCasa/CubiCasa5k) · R09c

[源码定位](https://github.com/CubiCasa/CubiCasa5k/blob/c34440266665a11f4484eb06cd2e4b7d72ad76c1/floortrans/post_prosessing.py)。get_wall_polygon、fix_wall_corners、remove_overlapping_openings 将预测转成墙和开口候选。

已有角点整理和开口去重，单做吸附难以证明创新。分阶段保留多边形，用窄门、相邻门和断墙查误合并。

建议 Secondary Development。复现与接入难度为高，主要门槛为模型及 GPU。数据许可和图例域差异。

### O16　[ywyue/RoomFormer](https://github.com/ywyue/RoomFormer) · R09d

[源码定位](https://github.com/ywyue/RoomFormer/blob/e88a7e3a81e384e15ea5bdc02d893267a2b6cac1/models/roomformer.py)。RoomFormer.forward 与 SetCriterion.loss_polys 区分预测与训练损失，匹配逻辑另有模块。

双层查询适合参考多边形表示。几何投影的生成成本独立计量，在无扫描数据时只迁移评价设计。

建议 Reference Only。复现与接入难度为高，主要门槛为模型及 GPU。三维扫描投影与设计底图分布不同。

### O17　[mozman/ezdxf](https://github.com/mozman/ezdxf) · R09f

[源码定位](https://github.com/mozman/ezdxf/blob/d3c5de9d1202027d7c2fdca87782a48355104866/src/ezdxf/document.py)。Drawing 管理文档、图层和模型空间，提供 audit 与 saveas。

复用读写与内部审计。另建业务图元到实体的映射，导出后用独立查看器复核，防止同一库的读写错误相互抵消。

建议 Direct Integration。复现与接入难度为低，主要门槛为桌面 CPU。文件合法不保证建筑语义正确。

### O19　[shapely/shapely](https://github.com/shapely/shapely) · R13a

[源码定位](https://github.com/shapely/shapely/blob/d2ae6305a5e88adfe0815aa4d212a488e7266dd9/src/shapely/predicates.py)。is_valid_reason、touches、covers 等谓词分别检查有效性和位置关系。

适合做规则底层。共点接触也可能满足 touches，判断共墙还要检查共享边长，门的通行关系须另建。

建议 Direct Integration。复现与接入难度为低，主要门槛为桌面 CPU。无法自动区分门洞和缺墙。

### O21　[mcneel/compute.rhino3d](https://github.com/mcneel/compute.rhino3d) · R06b

[源码定位](https://github.com/mcneel/compute.rhino3d/blob/f7c4be13857d3543b6d4130f4646fe311d7c22f2/src/compute.geometry/GrasshopperDefinition.cs)。GrasshopperDefinition 包含 SetInputs、Solve 和 GetInputsAndOutputs，且能从编码数据载入定义。

仅加载登记过的定义。先比对插槽名称和数据树，再解算并回收错误。仓库另有被注释的端点示例，不能据它认定路由可用。

建议 Secondary Development。复现与接入难度为高，主要门槛为专业宿主或插件。运行时计费、组件及并发隔离。

### O29　[allenai/Holodeck](https://github.com/allenai/Holodeck) · R10b

[源码定位](https://github.com/allenai/Holodeck/blob/362b8ed948b867b69a72f1f9491f4caa88419bfc/ai2holodeck/main.py)。generate_single_scene、generate_multi_scenes 与 generate_variants 区分单例、批次、变体。

可借鉴批次和变体划分，先提取对象表再映射 Blender。记录资源 ID 缺失和坐标越界，不能把仿真器输出直接算作 UE 关卡。

建议 Secondary Development。复现与接入难度为高，主要门槛为多服务或资产库。资产库、推理服务和仿真依赖。

### O30　[mrdoob/three.js](https://github.com/mrdoob/three.js) · R14b

[源码定位](https://github.com/mrdoob/three.js/blob/8a3a51a5cd36721a46be488f0df8030a920fa71f/examples/jsm/loaders/GLTFLoader.js)。GLTFLoader 通过扩展处理材质并按节点加载。

复用加载器与图形管线，另存构件 ID 映射表。用同名异 ID 和不支持的材质扩展检验降级及选中行为。

建议 Direct Integration。复现与接入难度为中，主要门槛为浏览器图形环境。纹理扩展与对象映射要核验。

### O32　[furnishup/blueprint3d](https://github.com/furnishup/blueprint3d) · R14a

[源码定位](https://github.com/furnishup/blueprint3d/blob/cac8b62c1a3839e929334bdc125bf8a74866be9e/src/model/floorplan.ts)。Floorplan 管理墙和角点，update 中重新查找房间，支持 saveFloorplan 与 loadFloorplan。

既有联动与房间重算已覆盖基础交互。自主维护带版本的差异、锁定与拒绝分支，用拆墙后撤销检验邻接恢复。

建议 Independent Implementation。复现与接入难度为高，主要门槛为浏览器图形环境。旧构建链，不能假定满足约束回滚。

### O36　[coze-dev/coze-py](https://github.com/coze-dev/coze-py) · R11c

[源码定位](https://github.com/coze-dev/coze-py/blob/6b0f4cdfbd5bc6620edde62bb18cf617653d8ef8/cozepy/chat/__init__.py)。聊天客户端区分 create、retrieve、cancel 与 submit_tool_outputs，并提供异步入口。

复用协议封装。业务层只执行允许的工具，按工具调用 ID 防重，验证超时取消和重复回执不产生第二次动作。

建议 Direct Integration。复现与接入难度为中，主要门槛为服务授权和网络。发布、鉴权、地域与配额。

## 研发归属

- 现成路径较完整的是边缘检测、扩散调度、几何谓词、DXF 写入、GLB 加载和会话协议。先用 O12、O06、O19、O17、O30、O36 作为可替换的比较对象。O05 是节点工作流对照，不能在同一轮里同时改变管线和底模。
- 建筑生成界面已见 O01–O04，图元修整已见 O14，交互房间更新已见 O32。仅把它们串联、换界面或移植示例不足以说明新颖性。O16 的观测来自扫描，不能用来证明普通截图的重建能力。
- 可独立实现的部分包括跨软件坐标与对象谱系、墙与开口的可解释诊断、锁定区域下的修补预览和事务回滚、图纸与场景联动、配对实验与匿名教学证据导出。将规则修正、仅提示、手工修订作为比较组，保留失败和误修。
- 后续以设计决策、接口契约、提交差异和测试案例证明工程投入。按模块单列自写源文件、有效代码行、测试和适配器，排除依赖、生成物、数据和改名示例。当前业务代码为零，不预估未来代码量，也不主张首创。
