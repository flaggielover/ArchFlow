# 候选技术与接口调查

截至 2026-12-22。T 编号按可独立评估的接入路径统计。O 编号对应[实现快照、最近推送和许可](Project-Evaluation-Matrix.csv)，L 编号对应[文献库](Literature-Library.csv)。维护中指仓库有近期更新信号，产品文档在列只说明接口有资料支持，未核服务承诺。难度按依赖、授权、数据转换及运行环境估计。没有执行推理、安装宿主或调用付费接口。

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
|T16|Grasshopper / Compute|R06b|参数驱动数据流，定义与输入→几何及报错|[组件](https://developer.rhino3d.com/guides/grasshopper/what-is-a-grasshopper-component/)、[Compute FAQ](https://developer.rhino3d.com/en/guides/compute/compute-faq/)、O21|宿主需授权，服务部署可能按核时计费|本机或服务器，高|优先本机改参，远端先核并发、组件和计费|
|T17|SketchUp|R04b|场景视口→图像|[Ruby View.write_image](https://ruby.sketchup.com/Sketchup/View.html)|商业产品，API 有版本标注|桌面宿主，中|先导 PNG，不能假定 Web 版支持同一扩展|
|T18|Illustrator|R08b|图层与路径编排，SVG、位图→版面|[格式](https://helpx.adobe.com/illustrator/desktop/get-started/learn-the-basics/supported-file-formats-in-illustrator.html)、[开发入口](https://developer.adobe.com/illustrator/)|商业订阅，SDK 需按版复核|本地席位，中|先文件后脚本，复核链接图片、字体及蒙版|
|T19|Blender|R10b|脚本组装场景，对象表→场景和 GLB|O26，[Python 导出](https://docs.blender.org/api/main/bpy.ops.export_scene.html)、[glTF](https://docs.blender.org/manual/en/5.3/addons/scene_gltf2.html)|维护中，[GPL](https://www.blender.org/about/license/)，资产另核|本地 CPU，渲染可用 GPU，中|材质网络、程序节点可能需烘焙|
|T20|Unreal Engine|R10c|场景导入和实时展示，GLB→关卡|[glTF](https://dev.epicgames.com/documentation/en-us/unreal-engine/gltf-file-format-support-in-unreal-engine)、[Python](https://dev.epicgames.com/documentation/en-us/unreal-engine/scripting-the-unreal-editor-using-python)|版本化编辑器，[专有条款](https://www.unrealengine.com/license)|本地编辑器及 GPU，高|Python 限编辑器，不能假设运行时可用|
|T21|SVG|R14a|矢量元素与视区映射，坐标→可选图层|[viewBox](https://developer.mozilla.org/en-US/docs/Web/SVG/Reference/Attribute/viewBox)，O35 可选|浏览器标准，具体库许可另核|浏览器，低|核对缩放下拾取和大图性能，禁用不可信活动内容|
|T22|three.js|R14b|场景图与光栅渲染，GLB→交互预览|O30，GLTFLoader|维护中，MIT|浏览器图形加速，中|纹理、节点 ID 及大场景内存要测|
|T23|Coze API|R11c|发布智能体后对话与工具回传，消息→答复或待执行动作|[API](https://www.coze.com/open/docs/developer_guides/api_overview?_lang=en)、[教程](https://www.coze.com/open/docs/developer_guides/python_getting_started)、O36|服务条款另计，Python SDK 为 MIT|云端授权，中|地域、配额、工具越权与资料外发待查|
|T24|Coze Studio|R11b|自托管工作流编排，知识和问题→会话|O37，后端与前端分离|公开实现，Apache-2.0 代码|服务组及模型，高|仅作备选，不能直接认定等同指定 Coze 环境|

## 选型前应回答的问题

1. **生成**　同一张授权视图生成无控制、边缘和深度三组。保留每次提交、失败与停止原因。若托管模型不暴露种子或控制图，不纳入要求这些控制变量的因果对照，只参与成品盲评。
2. **几何**　以人工描线及可复开的 DXF 作比较基准。把自动识别错误、后处理误差和导出损失分开定位。先试平面谓词，再依据退化几何的失败样本决定是否引入更复杂的内核。
3. **软件互操作**　文件导入无需常驻服务，可优先检验；需要往返参数时再评价插件或 RPC。记录宿主版本、入口、单位、坐标轴、丢失项和人工步骤数。一条路径失败不表示相应必做项可取消。
4. **资源**　本机查询到约 8 GiB 独立显存。模型分辨率、批量、并发和宿主共用显存会改变峰值。候选方案从单样本记录峰值、耗时、错误与恢复，不能从硬件信息推出可运行模型。软件清单查询未确认专业宿主安装或席位。
