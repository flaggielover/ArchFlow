"""推理后端接口与模拟后端。

真实 SDXL 后端尚未提供：Codex 可能已有未推送的首轮脚本，待其确认后接入同一接口。
"""
from __future__ import annotations

import platform
import time
from hashlib import sha256
from io import BytesIO

import numpy as np
import PIL
from PIL import Image

from packages.B.EXP.config import ConfigError, digest, png_array
from packages.B.EXP.records import Failure, expected_effective


class Backend:
    """一个后端实例只在一个子进程内使用。beat(stage, step) 须在每个阶段和每步去噪后调用，否则会被判为挂起。"""
    name = ""
    synthetic = True      # 只有真实推理可以为 False
    needs_weights = False

    def environment(self) -> dict:
        """返回 {"stable": 决定环境编号的事实, "observed": 每次会变的观测}。不得含主机名、用户名、路径、设备序列号。"""
        raise NotImplementedError

    def prepare(self, plan, pair, folder, beat) -> dict:
        """为一对样本和种子生成三组共用的提示嵌入和初始潜变量，写入 folder，返回摘要与分词计数。"""
        raise NotImplementedError

    def run(self, plan, block, shared, folder, beat):
        """在同一进程内依次完成全部重复，逐个产出 (repeat, RGB 图, 测量)。"""
        raise NotImplementedError


class MockBackend(Backend):
    """不加载模型，用来检验调度、记录和恢复。输出恒标为模拟，不能进入对照结论。"""
    name = "mock"

    def __init__(self, fault=None):
        self.fault = fault or {}

    def environment(self):
        return {"stable": {"backend": self.name, "python": platform.python_version(), "numpy": np.__version__, "pillow": PIL.__version__},
                "observed": {}}

    def prepare(self, plan, pair, folder, beat):
        beat("preprocess", 0)
        latents = np.random.default_rng(pair["seed"]).standard_normal((1, 4, 8, 8)).astype(np.float32)
        (folder / "latents.bin").write_bytes(latents.tobytes())
        return {"files": {"latents.bin": sha256(latents.tobytes()).hexdigest()}, "token_checks": [],
                "prompt_embeds_sha256": digest(plan.config["prompt"]), "initial_latents_sha256": sha256(latents.tobytes()).hexdigest()}

    def run(self, plan, block, shared, folder, beat):
        latents = np.frombuffer((folder / "latents.bin").read_bytes(), np.float32)
        sample = plan.samples[block.sample_id]
        base = png_array(sample.files["normalized.png"]).astype(np.int16)
        beat("load", 0)
        effective = expected_effective(plan, block)
        for repeat in range(plan.config["repeats"]):
            self._trip(block, repeat, "inference")
            steps = []
            for step in range(effective["x_steps_run"]):
                started = time.perf_counter()
                beat("inference", step + 1)
                steps.append(round((time.perf_counter() - started) * 1000))
            image = base + (latents[:3] * 12).astype(np.int16)
            if block.arm != "none":
                image = image + (png_array(sample.files[f"{block.arm}.png"]) // 8)[..., None]
            if self._is(block, repeat, "blank"):
                image = np.full_like(image, 127)
            if self._is(block, repeat, "effective"):
                effective = {**effective, "strength": 0.5}
            beat("decode", 0)
            yield repeat, np.clip(image, 0, 255).astype(np.uint8), {
                "effective": effective, "noise_sha256": sha256(latents.tobytes()).hexdigest(), "scheduler_sha256": digest("mock"),
                "initial_latents_sha256": shared["initial_latents_sha256"], "prompt_embeds_sha256": shared["prompt_embeds_sha256"],
                "vram_cap_fraction": None, "timing_ms": {"load": None, "inference": sum(steps), "decode": 0}, "step_ms": steps,
                "memory_mib": {"free": None, "allocated": None, "reserved": None, "device": None, "device_total": None}}

    def _is(self, block, repeat, kind):
        return self.fault.get("kind") == kind and self.fault.get("block") == block.key and self.fault.get("repeat", 0) == repeat

    def _trip(self, block, repeat, stage):
        """按测试要求制造故障。"""
        if self.fault.get("block") != block.key or self.fault.get("repeat", 0) != repeat:
            return
        kind = self.fault["kind"]
        if kind == "exit":
            import os
            os._exit(9)
        if kind == "hang":
            time.sleep(3600)
        if kind == "bug":
            raise RuntimeError("内部错误 /home/someone/private/weights.bin token=abc")
        if kind not in ("blank", "effective"):
            raise Failure(kind, stage, "测试注入的失败", repeat)


def make(name, fault=None) -> Backend:
    if name == "mock":
        return MockBackend(fault)
    raise ConfigError(f"没有后端 {name}。真实推理入口等 Codex 确认后再接入")


def encode_png(array) -> bytes:
    data = BytesIO()
    Image.fromarray(array).save(data, "PNG")
    return data.getvalue()
