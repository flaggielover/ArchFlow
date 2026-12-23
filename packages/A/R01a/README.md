# R01a · 三类图像工具档案 v0.1

2026-12-23 核对公开资料，A 制作，交 B 复核。对应 [W34-01](../../../docs/requirements/Weekly-Coverage.csv) 与 [T04、T25、SDXL](../../../docs/research/Technology-Survey.md)。选择目标为同一住宅源图编辑。只作接口及预算输入，无账号可调用性、效果或速度结论。

## GPT Image

- [GPT-Image-2.6 Sunburst](https://developers.openai.com/api/docs/models/gpt-image-2.6-sunburst) 的公开 ID 为 `gpt-image-2.6-sunburst`。保存请求与实际返回版本，不能把系列名当作不可变权重。[1.5 已停用](https://developers.openai.com/api/docs/models/gpt-image-1.5)，旧实验不得换名接续。
- [Image API](https://developers.openai.com/api/docs/guides/image-generation) 使用 POST /v1/images/edits，multipart 的 model、image[]、prompt，记录 size、quality、output_format 和服务用量。单图编辑，PNG 原图，不开跨轮历史。无源生成的 /v1/images/generations 不算同题编辑。空输出、拒绝、配额不足和超时分别保留。
- 按模型页标准非缓存价格，每百万 token 文本输入 5 美元、图像输入 8 美元、图像输出 30 美元。按三类用量分别乘费率后相加。托管服务须核组织验证要求及项目访问、[服务条款](https://openai.com/policies/services-agreement/)与外发许可。未确认账户权限、用量上界、样本外发或预算，禁止实测。

## Nano Banana

- 选 [Nano Banana 2](https://aistudio.google.com/docs/models/gemini-3.1-flash-image) 的 `gemini-3.1-flash-image`，不把 preview、原版 2.5 或 Pro 合并。记录返回 modelVersion，未暴露时标明无法钉住后端。
- [官方指南](https://aistudio.google.com/docs/image-generation)已将 2 列为上一代，新项目推荐 Nano Banana 3（`gemini-nano-banana-3`）。本轮保留稳定版 2 作为既有 T25 样本，便于复查同一 ID 和 1K 费率，不能据此推断它优于 3。若 2 不可用，先重核 3 的资格、字段、价格及可比性，再另立批次。
- 本轮固定 generateContent，排除 Interactions 的会话状态。按 [对应示例](https://aistudio.google.com/docs/image-generation?generate-content=true) 和 [REST 格式](https://ai.google.dev/api/generate-content) 核验 POST /v1beta/models/gemini-3.1-flash-image:generateContent。contents.parts 放 text 和 inlineData 的 mimeType、data，generationConfig 记录 responseModalities、imageConfig.aspectRatio 与 imageSize，解析候选内图像部分。无图、内容过滤、仅文本与接口不支持分列，不静默换接口。
- [标准价](https://aistudio.google.com/docs/pricing#gemini-3.1-flash-image) 每百万 token 美元计，图文输入 0.50、文本和思考输出 3、图像输出 60。1K 图像输出约 0.067 美元，不含输入等。须核[服务条款](https://ai.google.dev/gemini-api/terms)、地区和项目资格。未确认额度、数据处理范围和外发许可，不调用。

## Stable Diffusion

- 固定 [SDXL Base 1.0](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/tree/462165984030d82259a11f4367a4eed129e94a7b)，revision `462165984030d82259a11f4367a4eed129e94a7b`。用 [Diffusers 0.35.1](https://huggingface.co/docs/diffusers/v0.35.1/en/api/pipelines/stable_diffusion/stable_diffusion_xl) 的 StableDiffusionXLImg2ImgPipeline，输入 image、prompt，记录 negative_prompt、strength、guidance_scale、num_inference_steps、generator、调度器、实际噪声与精度。输出图与环境配置绑定。基础横评不加 ControlNet 或 refiner。
- [库代码](https://github.com/huggingface/diffusers/blob/v0.35.1/LICENSE)与[权重条款](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/462165984030d82259a11f4367a4eed129e94a7b/LICENSE.md)分别核对。Open RAIL++ 使用限制及数据权利须另核。四个 FP16 主文件共 6,938,011,430 字节，另需配置、分词器和依赖。按[固定元数据](https://huggingface.co/api/models/stabilityai/stable-diffusion-xl-base-1.0/revision/462165984030d82259a11f4367a4eed129e94a7b?blobs=true)计，未下载。
- 本机离线无托管按次费，存储、流量、电力另核。尚无获准文件清单、隔离环境及同配置成功证据。OOM、权重不符、数值异常保留失败，不自动转云。

## 给 R15c 与 R16f 的约束

三类接口仅统一源图引用、提示快照、输出引用、尝试号、授权和错误。云端种子、采样步数、控制图、风格或安全策略不能默认与本地等价。每项能力区分支持、不支持、未知，未知先拒绝，返回字段路径。不得把尺寸档与精确像素等同。实际执行前复核单次上限、累计额度、未结算费用及重试次数，未知额度可支出为零。R01b 目前 0 类具备完整实测资格，缺测不决定选型。
