"""用随机小模型在 CPU 上核对 Diffusers 0.35.1 两条 SDXL 图生图管线的行为。

只证明管线代码的行为，不代表真实权重的画质、显存或速度。不联网，不读权重，不写文件。
运行：python -B probe_pipelines.py，任一项与报告不符时退出码为 1。
"""
from types import SimpleNamespace
from unittest import mock
import sys

import diffusers
import numpy as np
import torch
from diffusers import (AutoencoderKL, ControlNetModel, EulerDiscreteScheduler, StableDiffusionXLControlNetImg2ImgPipeline,
                       StableDiffusionXLImg2ImgPipeline, UNet2DConditionModel)
from PIL import Image
from transformers import CLIPTextConfig, CLIPTextModel, CLIPTextModelWithProjection

SCALING = 0.13025
# 取自 SDXL Base 1.0 的 scheduler_config.json
SCHEDULER = {"beta_start": 0.00085, "beta_end": 0.012, "beta_schedule": "scaled_linear", "num_train_timesteps": 1000,
             "prediction_type": "epsilon", "steps_offset": 1, "timestep_spacing": "leading",
             "interpolation_type": "linear", "use_karras_sigmas": False}


def build_models():
    torch.manual_seed(0)
    unet = UNet2DConditionModel(
        block_out_channels=(32, 64), layers_per_block=2, sample_size=32, in_channels=4, out_channels=4,
        down_block_types=("DownBlock2D", "CrossAttnDownBlock2D"), up_block_types=("CrossAttnUpBlock2D", "UpBlock2D"),
        attention_head_dim=(2, 4), use_linear_projection=True, addition_embed_type="text_time",
        addition_time_embed_dim=8, transformer_layers_per_block=(1, 2), projection_class_embeddings_input_dim=80,
        cross_attention_dim=64)
    control = ControlNetModel.from_unet(unet, conditioning_embedding_out_channels=(16, 32))
    # 新建的 ControlNet 输出层全为零，不改掉就看不出条件是否起作用
    for layer in [*control.controlnet_down_blocks, control.controlnet_mid_block, control.controlnet_cond_embedding.conv_out]:
        torch.nn.init.normal_(layer.weight, std=0.05)
    vae = AutoencoderKL(
        block_out_channels=[32, 64], in_channels=3, out_channels=3, down_block_types=["DownEncoderBlock2D"] * 2,
        up_block_types=["UpDecoderBlock2D"] * 2, latent_channels=4, sample_size=128, scaling_factor=SCALING, force_upcast=True)
    return unet.eval(), control.eval(), vae.eval()


UNET, CONTROL, VAE = build_models()
RNG = np.random.default_rng(0)
IMAGE = Image.fromarray(RNG.integers(0, 255, (64, 64, 3), np.uint8))
EDGE = (RNG.random((64, 64)) > 0.8).astype(np.uint8)
SOURCE = torch.Generator().manual_seed(7)
EMBEDS = {"prompt_embeds": torch.randn(1, 77, 64, generator=SOURCE),
          "negative_prompt_embeds": torch.randn(1, 77, 64, generator=SOURCE),
          "pooled_prompt_embeds": torch.randn(1, 32, generator=SOURCE),
          "negative_pooled_prompt_embeds": torch.randn(1, 32, generator=SOURCE)}


def pipeline(arm, vae=VAE, **text):
    parts = {"vae": vae, "unet": UNET, "scheduler": EulerDiscreteScheduler(**SCHEDULER), "add_watermarker": False,
             "text_encoder": None, "text_encoder_2": None, "tokenizer": None, "tokenizer_2": None, **text}
    pipe = (StableDiffusionXLImg2ImgPipeline(**parts) if arm == "none"
            else StableDiffusionXLControlNetImg2ImgPipeline(controlnet=CONTROL, **parts))
    pipe.set_progress_bar_config(disable=True)
    return pipe


def run(arm, vae=VAE, image=IMAGE, scale=0.8, control=EDGE * 255, output="latent", **extra):
    if arm != "none":
        extra.update(control_image=Image.fromarray(control), controlnet_conditioning_scale=scale)
    return pipeline(arm, vae)(image=image, num_inference_steps=20, strength=0.6, guidance_scale=5.0,
                              generator=torch.Generator().manual_seed(42), output_type=output, **EMBEDS, **extra).images


def fails_without_vae(arm, latents):
    try:
        run(arm, vae=None, image=latents)
    except AttributeError:
        return True
    return False


def noise_seen(image):
    """两组各跑一次，返回传给调度器的（初始潜变量，噪声，时刻）。"""
    seen, original = [], EulerDiscreteScheduler.add_noise

    def spy(self, sample, noise, timestep):
        seen.append((sample.clone(), noise.clone(), timestep.clone()))
        return original(self, sample, noise, timestep)

    with mock.patch.object(EulerDiscreteScheduler, "add_noise", spy):
        run("none", image=image)
        run("canny", image=image)
    return seen


def executed(steps, strength):
    pipe = pipeline("none")
    pipe.scheduler.set_timesteps(steps)
    times, count = pipe.get_timesteps(steps, strength, "cpu")
    return count, int(times[0]), float(pipe.scheduler.sigmas[steps - count])


class Tokenizer:
    model_max_length = 77
    added_tokens_encoder = {}

    def tokenize(self, text):
        return [text]

    def __call__(self, texts, **_):
        rows = [[0] + [3 + ord(c) % 900 for c in t][:75] + [2] for t in ([texts] if isinstance(texts, str) else texts)]
        return SimpleNamespace(input_ids=torch.tensor([r + [1] * (77 - len(r)) for r in rows]))

    def batch_decode(self, *_):
        return []


def negative_is_zero(negative):
    config = CLIPTextConfig(bos_token_id=0, eos_token_id=2, hidden_size=32, intermediate_size=37, num_attention_heads=4,
                            num_hidden_layers=5, vocab_size=1000, projection_dim=32, pad_token_id=1)
    pipe = pipeline("none", text_encoder=CLIPTextModel(config).eval(), tokenizer=Tokenizer(),
                    text_encoder_2=CLIPTextModelWithProjection(config).eval(), tokenizer_2=Tokenizer())
    with torch.no_grad():
        return bool((pipe.encode_prompt("house", device="cpu", negative_prompt=negative)[1] == 0).all())


def tiled_decodes(size, threshold):
    """解码器调用次数，以及分块与不分块的结果是否相同。"""
    vae = AutoencoderKL(block_out_channels=[32] * 4, in_channels=3, out_channels=3, down_block_types=["DownEncoderBlock2D"] * 4,
                        up_block_types=["UpDecoderBlock2D"] * 4, latent_channels=4, sample_size=1024).eval()
    calls = []
    vae.decoder.register_forward_hook(lambda *_: calls.append(1))
    latents = torch.randn(1, 4, size // 8, size // 8, generator=torch.Generator().manual_seed(1))
    with torch.no_grad():
        vae.enable_tiling()
        vae.tile_sample_min_size, vae.tile_latent_min_size = threshold, threshold // 8
        tiled, count = vae.decode(latents).sample, len(calls)
        vae.disable_tiling()
        return count, torch.equal(tiled, vae.decode(latents).sample)


def main():
    pixels = torch.from_numpy(np.array(IMAGE)).permute(2, 0, 1)[None].float() / 127.5 - 1
    with torch.no_grad():
        latents = VAE.encode(pixels).latent_dist.mode() * SCALING
    plain, controlled = run("none"), run("canny")
    shared, own = noise_seen(latents), noise_seen(IMAGE)
    with torch.no_grad():
        decoded = (VAE.decode(plain / SCALING).sample / 2 + 0.5).clamp(0, 1)
    results = {
        "无控制管线缺 VAE 时报错": fails_without_vae("none", latents),
        "ControlNet 管线缺 VAE 时报错": fails_without_vae("canny", latents),
        "强度 0 与无控制逐位相同": torch.equal(plain, run("canny", scale=0.0)),
        "强度 0.8 时条件起作用": not torch.equal(plain, controlled),
        "同配置重复逐位相同（CPU）": torch.equal(controlled, run("canny")),
        "两组初始潜变量、噪声、时刻相同（传潜变量）": all(map(torch.equal, *shared)),
        "两组初始潜变量、噪声、时刻相同（传图）": all(map(torch.equal, *own)),
        "传图与传潜变量的噪声不同": not torch.equal(shared[0][1], own[0][1]),
        "尺寸条件影响结果": not torch.equal(plain, run("none", original_size=(1024, 1024), target_size=(1024, 1024))),
        "负向提示 None 为全零嵌入，空串不是": negative_is_zero(None) and not negative_is_zero(""),
        "潜变量输出须除以缩放系数再解码": torch.allclose(decoded, run("none", output="pt"), atol=1e-4),
        "控制图写成 0/1 不报错但结果不同": not torch.equal(controlled, run("canny", control=EDGE)),
        "1024 默认阈值不分块": tiled_decodes(1024, 1024) == (1, True),
        "1024 阈值 512 解码 9 次且结果改变": tiled_decodes(1024, 512) == (9, False),
        "512 阈值 512 不分块": tiled_decodes(512, 512) == (1, True),
        "20 步、强度 0.6 执行 12 步": executed(20, 0.6)[0] == 12,
    }
    print("diffusers", diffusers.__version__, "torch", torch.__version__)
    for name, ok in results.items():
        print("符合" if ok else "不符", name)
    print("设定步数 强度 | 执行步数 起始时刻 起始噪声 原图系数")
    for steps, strength in [(20, 0.3), (20, 0.45), (20, 0.6), (20, 0.8), (20, 1.0), (30, 0.6), (50, 0.6)]:
        count, start, sigma = executed(steps, strength)
        print(f"{steps:4} {strength:5} | {count:3} {start:4} {sigma:6.2f} {(sigma ** 2 + 1) ** -0.5:5.2f}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
