# R02a · 住宅设计简报字段字典 v0.1

2026-12-23 · A 提案，交 B 独立复验。对应 [W34-03 / UC02](../../../docs/requirements/Weekly-Coverage.csv)。仅供 IF 的 DesignBrief 采用，未冻结。模板版本、填写版本、编译器版本和模型能力版本分别固定，原值随版本保存。下文为纸面验收向量。

## 字段与缺值

字符串按 Unicode NFC、首尾去空，空串视为缺失。必填缺失返回字段路径和补全提示，选填缺失保留 null，不能自动补朝向、焦距或测量值。列表有序，空列表仅在明确选择“无”时允许。数字用十进制，单位随值保存，无单位的枚举和文本不得参与尺寸计算。

|字段|必填|类型与允许值|单位或限制|
|---|---|---|---|
|subject|是|自由文本，住宅主体与设计任务|不可空|
|site|是|自由文本，场地与周边|不可空|
|view|是|枚举 plan、elevation、section、axon、perspective|单选，缺失提示“请选择平面、立面、剖面、轴测或透视”|
|projection|是|枚举 orthographic、perspective|仅 perspective 视图配 perspective 投影，其余配 orthographic|
|camera.mode|是|枚举 source、explicit、unspecified|source 锁原相机，unspecified 不推测内参|
|camera.azimuth|条件|十进制，explicit 非垂直视线必填，其余空|度，镜头指向目标的视线水平投影，真北为零顺时针，[0,360)|
|camera.elevation|条件|十进制，explicit 必填，其他模式空|度，从水平向上为正，[-90,90]，俯视为负|
|camera.focal35|条件|十进制，explicit 且透视必填，其余空|35 mm 等效焦距，mm，正数|
|sourceViewId|条件|同项目已授权的视图引用，source 必填，图生图另由 Run 强制校验|逐项核原图摘要与已知投影，未知不承诺相机锁定|
|materials|是|有序对象列表，每项为非空自由文本 part、finish|至少一项，部位唯一|
|light|是|枚举 diffuse、morning、noon、dusk、night|光照意图|
|weather|是|枚举 clear、overcast、rain、fog、indoor|indoor 表示室内不指定天气|
|style|是|自由文本|设计表达，不隐式带入参考图|
|preserve|是|非空自由文本项的列表|逐条列出不得改变的几何或构图，可显式无|
|height|否|正十进制与单位二元组，单位 m 或 mm|规范值换算至 mm，原值可逆查|
|avoid|否|自由文本|仅在能力声明允许时独立传递，禁静默忽略|

## 外层约定和视角

IF 外层保存 templateVersion、briefVersion、compilerVersion 和 capabilityVersion 四个不可变标识。示例 JSON 仅为字段体。缺键表示未填，preserve 的 [] 明确表示无保留项，null 不能冒充空列表。Run.taskType 为图生图时必须绑定同项目 sourceViewId，编译前复核原件、视图和投影。

显式相机采用视线方向，非相机所在方位。平面仰角必须 −90°，立面和剖面必须 0°，轴测须倾斜且不垂直。垂直视线方位角必须为空，图上方默认真北，不能确定朝向时不自动旋转。source 按已知宿主数据校验，未知保留待核。反例为 plan、orthographic、explicit、方位 0°、仰角 0°、焦距空，须拒绝仰角。改为 −90° 并清空方位后才满足相机约束。

## R02b / R02c 消费验收样例

按表顺序校验，再按主体、场地、视图和投影、相机、材质、光照、天气、风格、保留项、高度、排除项组段。每段记录来源路径，分隔用中文句号。空段省略，禁止丢弃不支持的参数。源引用只做校验，不能把路径插入提示。自由文本中的矛盾意图需人工澄清，结构字段冲突直接阻止提交。

```json
{
  "subject":"两层庭院住宅","site":"南侧临街","view":"perspective","projection":"perspective",
  "camera":{"mode":"explicit","azimuth":0,"elevation":0,"focal35":35},
  "sourceViewId":null,"materials":[{"part":"外墙","finish":"浅灰砖"}],
  "light":"diffuse","weather":"overcast","style":"建筑写实",
  "preserve":["门窗位置","屋顶轮廓"],"height":{"value":6,"unit":"m"},"avoid":null
}
```

预期文本为“两层庭院住宅。南侧临街。透视，透视投影。方位 0°，仰角 0°，等效焦距 35 mm。外墙浅灰砖。漫射光。阴天。建筑写实。保留门窗位置、屋顶轮廓。高度 6000 mm。”

|单次变更|预期|
|---|---|
|删除 view|缺视图，返回上述补全提示，无可提交文本|
|仅把 view 换成 plan|定位 view、projection、camera.elevation 和不允许的 camera.focal35，不发任务|
|仅把 materials[0].finish 换成清水混凝土|差异只含该路径和第 5 段“外墙浅灰砖”变“外墙清水混凝土”，旧快照可回放|
|height 改成 6000 mm|原值及单位有改动，规范文本不变|
|删等效焦距或填 0|定位 camera.focal35，不替用户选默认镜头|
|改成 source 且没有源引用|要求绑定原视图，禁止把示例相机当作宿主实测|

同一组固定版本和输入应产生逐字节相同的 UTF-8 文本。缺任一历史版本时报告所缺版本，不能套用最新版。此处不交付编译器或运行结果。

## 编译语言与长度

中文为审阅稿。工具横评三臂共用同一经人确认的英文提示，逐段保存中英文、语言、词表版本和摘要，禁止运行时自由重译。自由文本无确认译文时退回补充。版本 en-1 的值表按上表各行枚举顺序固定如下。

|键|英文序列|
|---|---|
|view|floor plan / elevation / section / axonometric / perspective|
|projection|orthographic / perspective|
|camera.mode|source camera / explicit camera / unspecified camera|
|light|diffuse light / morning light / noon light / dusk light / night lighting|
|weather|clear / overcast / rain / fog / indoors|

示例英文快照候选为 “Two-storey courtyard house. Street to the south. Perspective view and projection. Azimuth 0 degrees, elevation 0 degrees, 35 mm equivalent lens. Light grey brick exterior walls. Diffuse light. Overcast. Architectural realism. Keep openings and roof outline. Height 6000 mm.”

按 SDXL 固定修订的[第一分词器](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/462165984030d82259a11f4367a4eed129e94a7b/tokenizer/tokenizer_config.json)与[第二分词器](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/462165984030d82259a11f4367a4eed129e94a7b/tokenizer_2/tokenizer_config.json)分别计算含特殊符号、不补齐、不截断的长度，正负提示分列。任一超过 77 token 报实际值、上限与受影响段，阻止提交并请求缩写确认。任一分词器不可用时不得声明长度通过。此处未实际分词。
