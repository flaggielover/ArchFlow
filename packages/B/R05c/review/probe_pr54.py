"""用随机小模型在 CPU 上走完 #54 run.py 的 worker 和 analysis.export，核对首行回执、冷热记录与导出检查。

用法：python -B probe_pr54.py <联测目录> [--precision fp16|fp32-cpu-diagnostic]
只适用于 #54 200febc 等固定提交，版本不符时退出码为 2。旧提交用历史探针，见 PR54-Review.md。

- fp16（默认）与正式配置同精度。CPU 运算库在这一步原生崩溃时，父进程照实报告，退出码为 3，不会自动改用 FP32。
- fp32-cpu-diagnostic 只供 CPU 诊断。它在内存里把被查代码的 FP16 换成 FP32，不能证明正式精度可用，也不是验收证据。
两种模式都把 cuda 换成 cpu，都不使用显卡，不联网，不读真实权重。临时输出由父进程在结束或崩溃后删除，不留下可被误认为真实运行的记录。
"""
import argparse
import copy
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import types
from pathlib import Path

from common import SAMPLE, Report, target

FP32 = "fp32-cpu-diagnostic"
NOTE = "【仅 CPU 诊断，FP32】不是正式精度，不证明 FP16 可用，不得作为验收证据"


def adapt(source, precision):
    """把 run.py 的显卡调用换成 CPU。改动只在内存里。有没换掉的调用就停，不让它悄悄用上显卡。"""
    source = source.replace("torch.__version__=='2.6.0+cu124' and torch.cuda.is_available()", "True")
    source = source.replace("isinstance(exc,torch.cuda.OutOfMemoryError)", "False")
    source = source.replace("'cuda'", "'cpu'").replace(".cuda()", ".cpu()")
    source = re.sub(r"torch\.cuda\.(synchronize|empty_cache|reset_peak_memory_stats)\(\)", "None", source)
    source = re.sub(r"torch\.cuda\.set_per_process_memory_fraction\(.*?\)\n", "None\n", source)
    source = re.sub(r"torch\.cuda\.max_memory_\w+\(\)", "1", source)
    assert "torch.cuda." not in source and ".cuda(" not in source, "还有未替换的显卡调用"
    if precision == FP32:
        assert (source.count("torch.float16"), source.count(".half()")) == (2, 1), "精度相关代码已变，须重新核对"
        source = source.replace("torch.float16", "torch.float32").replace(".half()", ".float()")
    return source


def build(folder, torch):
    """随机小模型，目录结构与正式权重相同。返回（控制起作用的目录，控制网输出全为零的目录）。"""
    from diffusers import AutoencoderKL, ControlNetModel, EulerDiscreteScheduler, UNet2DConditionModel
    from transformers import CLIPTextConfig, CLIPTextModel, CLIPTextModelWithProjection, CLIPTokenizer
    from transformers.models.clip.tokenization_clip import bytes_to_unicode
    models = folder / "models"
    base = models / "stable-diffusion-xl-base-1.0"
    chars = list(bytes_to_unicode().values())
    vocab = {c: i for i, c in enumerate(chars + [c + "</w>" for c in chars] + ["<|startoftext|>", "<|endoftext|>"])}
    (folder / "v.json").write_text(json.dumps(vocab), "utf-8")
    (folder / "m.txt").write_text("#version: 0.2\n", "utf-8")
    for suffix, cls in (("", CLIPTextModel), ("_2", CLIPTextModelWithProjection)):
        CLIPTokenizer(str(folder / "v.json"), str(folder / "m.txt"), model_max_length=77).save_pretrained(base / ("tokenizer" + suffix))
        config = CLIPTextConfig(vocab_size=len(vocab), hidden_size=16, intermediate_size=16, num_hidden_layers=2, num_attention_heads=2,
                                projection_dim=8, eos_token_id=vocab["<|endoftext|>"], bos_token_id=vocab["<|startoftext|>"])
        cls(config).half().save_pretrained(base / ("text_encoder" + suffix), variant="fp16")
    unet = UNet2DConditionModel(
        sample_size=8, layers_per_block=1, block_out_channels=(16, 32), norm_num_groups=4, cross_attention_dim=32, attention_head_dim=(2, 4),
        down_block_types=("DownBlock2D", "CrossAttnDownBlock2D"), up_block_types=("CrossAttnUpBlock2D", "UpBlock2D"),
        addition_embed_type="text_time", addition_time_embed_dim=4, projection_class_embeddings_input_dim=32)
    unet.half().save_pretrained(base / "unet", variant="fp16")
    AutoencoderKL(block_out_channels=(8,) * 4, norm_num_groups=4, down_block_types=("DownEncoderBlock2D",) * 4,
                  up_block_types=("UpDecoderBlock2D",) * 4, sample_size=1024, scaling_factor=.13025).half().save_pretrained(base / "vae", variant="fp16")
    EulerDiscreteScheduler(beta_start=.00085, beta_end=.012, beta_schedule="scaled_linear", steps_offset=1,
                           timestep_spacing="leading").save_pretrained(base / "scheduler")
    zero = folder / "zero"
    shutil.copytree(models, zero)
    for name in ("canny", "depth"):
        control = ControlNetModel.from_unet(unet.float(), conditioning_embedding_out_channels=(4, 8, 8, 8))
        path = f"controlnet-{name}-sdxl-1.0"
        copy.deepcopy(control).half().save_pretrained(zero / path, variant="fp16")
        for part in (control.controlnet_down_blocks, control.controlnet_mid_block, control.controlnet_cond_embedding):
            for p in part.parameters():
                torch.nn.init.normal_(p, std=.1)
        control.half().save_pretrained(models / path, variant="fp16")
    return models, zero


def child(root, precision, temp):
    import torch
    torch.set_num_threads(1)
    torch.manual_seed(0)
    torch.accelerator.current_accelerator = lambda *_, **__: torch.device("cuda")  # 按块卸载只查有没有加速器，之后都在 CPU 上
    from packages.A.GPU import analysis as qa, preflight
    from packages.B.EXP import config, handoff
    run = types.ModuleType("packages.A.GPU.run_on_cpu")
    run.__package__, run.__file__ = "packages.A.GPU", str(root / "packages/A/GPU/run.py")
    exec(compile(adapt((root / "packages/A/GPU/run.py").read_text("utf-8"), precision), "run_on_cpu", "exec"), run.__dict__)
    preflight.device = lambda: "FAKE GPU, x, 1, 24564, 10, 24000, 0"  # 不查询本机显卡
    r = Report()
    inputs = temp / "in"
    wanted = handoff.write_package(config.load_sample(SAMPLE), inputs)  # 自制样本用自己的名字，不冒用匿名样本
    images = qa.inputs(inputs, wanted)[1]
    models, zero = build(temp, torch)
    serial = iter(range(99))

    def attempt(arms, age, folder=models):
        """依次跑各臂。age 是首行开始时的回执年龄，单位为秒。返回（输出目录，记录，异常）。"""
        out = temp / f"out{next(serial)}"
        out.mkdir()
        base = dict(environment="e", config=qa.CONFIG_SHA, inputs=wanted, phase="smoke", script="s", fraction=.9, weights="w")
        args = argparse.Namespace(stop_epoch=time.time() + 3600, inputs=inputs, digest=wanted, models=folder, output=out,
                                  probe={"status": "probe_ok", "time": time.time() - age})
        error = None
        try:
            for arm in arms:
                run.worker(arm, args, base)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
        return out, [json.loads(x) for x in (out / "attempts.jsonl").read_text("utf-8").splitlines()], error

    def verdict(call, *args):
        try:
            call(*args)
        except ValueError as exc:
            return str(exc)
        return "接受"

    print("一、首行回执")
    for name, age in (("已满 1800 秒", 1800), ("时间在未来", -60)):
        _, rows, error = attempt("N", age)
        row = rows[0]
        r.check(f"{name}时首行停止，且没有加载模型", len(rows) == 1 and (row["status"], row["failure"], row["stage"]) == ("failed", "preflight_expired", "preflight")
                and row["load_s"] == 0 and "noise" not in row, error)
        r.check(f"{name}的记录导入后归为 interrupted / validate", handoff.failure(row) == ("interrupted", "validate"))

    print("二、三臂各冷热一次")
    out, rows, error = attempt("NCD", 1700)
    r.check("回执 1700 秒时六次全部成功", error is None and [x["status"] for x in rows] == ["ok"] * 6 and {x["steps"] for x in rows} == {12}, error or "各 12 步")
    if error is None:
        for key, name in (("noise", "噪声"), ("initial", "加噪后的初始潜变量"), ("latent", "编码潜变量"), ("scheduler", "规范调度器指纹")):
            r.check(f"六次的{name}相同", len({x[key] for x in rows}) == 1, rows[0][key][:12])
        r.check("同臂冷热的原始指纹与默认字段相同", all(a[k] == b[k] for a, b in zip(rows[::2], rows[1::2]) for k in ("scheduler_raw", "scheduler_defaults")))
        r.check("同臂冷热输出相同，三臂输出不同", all(a["output"] == b["output"] for a, b in zip(rows[::2], rows[1::2])) and len({x["output"] for x in rows}) == 3)
        r.check("导出通过", verdict(qa.export, out, images) == "接受")
        for key, value in (("scheduler_raw", "0" * 64), ("scheduler_defaults", ["x"])):
            bad = copy.deepcopy(rows)
            bad[3][key] = value
            r.check(f"只改 canny 热行的 {key} 时拒绝", (got := verdict(qa.validate, bad)) != "接受", got)

    print("三、反例")
    out, rows, error = attempt("NCD", 10, zero)
    r.check("控制网输出全为零时拒绝导出", error is None and (got := verdict(qa.export, out, images)) == "identical arms", error or got)
    keep, calls = run.reserve, []

    def reserve(deadline, seconds=60):
        calls.append(seconds)
        keep(time.time() + 1 if calls.count(25) == 3 else deadline, seconds)  # 25 秒是去噪回调的余量，第三步起视为到时
    run.reserve = reserve
    _, rows, error = attempt("N", 10)
    run.reserve = keep
    r.check("去噪中到时能停下，原因记为 budget", len(rows) == 1 and (rows[0]["failure"], rows[0]["stage"]) == ("budget", "denoise_decode"), error)
    return r.code()


def main():
    p = argparse.ArgumentParser(description="随机小模型走完 #54 的 worker 与导出，只用 CPU")
    p.add_argument("root", help="联测目录，准备方法见 PR54-Review.md")
    p.add_argument("--precision", choices=("fp16", FP32), default="fp16")
    p.add_argument("--child", type=Path, help=argparse.SUPPRESS)
    a = p.parse_args()
    root = target(a.root)
    if a.child:
        return child(root, a.precision, a.child)
    label = NOTE if a.precision == FP32 else "FP16，与正式配置同精度，但在 CPU 上用随机小模型，不是真实运行"
    print(label, flush=True)
    with tempfile.TemporaryDirectory(prefix="r05c-") as temp:
        code = subprocess.run([sys.executable, "-X", "faulthandler", "-X", "utf8", "-B", __file__, str(root),
                               "--precision", a.precision, "--child", temp]).returncode
    if code not in (0, 1, 2):
        print(f"子进程原生崩溃，退出码 {code}（0x{code & 0xFFFFFFFF:08X}）。本次没有结论，请保留以上输出，并运行 probe_cpu_precision.py。")
        if a.precision == "fp16":
            print(f"要继续核对流程，可另行运行 --precision {FP32}。那是单独的诊断，不能抵消这次失败。")
        code = 3
    print(label)
    return code


if __name__ == "__main__":
    sys.exit(main())
