"""实验配置：读取、严格校验、展开成任务，并算出实验编号。

只用标准库，另用 Pillow 和 NumPy 核对图像。配置里没有路径、命令和代码入口，只能引用包内已登记的样本与权重清单。
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
INPUTS = HERE / "inputs"
WEIGHTS = HERE / "weights.json"
SCHEMA = "exp-config 0.1"
ARMS = ("none", "canny", "depth")  # 契约的组名。规范的 Group C 是 depth，PX 的 C 臂是 canny，所以不用单字母
MEMORY = ("resident", "group_block", "group_leaf")
MAX_RUNS = 60  # 单次实验的硬上限，改大须改代码并重新审查
CODE_FILES = ("backends.py", "config.py", "records.py", "runner.py", "weights.json", "worker.py")


class ConfigError(ValueError):
    """配置或输入不合格。"""


def need(ok, message):
    if not ok:
        raise ConfigError(message)


# ---- 摘要 ----

def canonical(value) -> bytes:
    """结果与 RFC 8785 相同。只收 null、布尔、字符串、ASCII 键、2^53 以内的整数和常规大小的小数，其余拒绝。"""
    def clean(node):
        if node is None or isinstance(node, (bool, str)):
            return node
        if isinstance(node, int):
            need(abs(node) < 2 ** 53, "整数过大，无法稳定计算摘要")
            return node
        if isinstance(node, float):
            need(node == 0 or 1e-4 <= abs(node) < 2 ** 53, "小数超出可稳定计算摘要的范围")
            return int(node) if node.is_integer() else node
        if isinstance(node, dict):
            need(all(isinstance(k, str) and k.isascii() for k in node), "字段名须为 ASCII 字符串")
            return {k: clean(v) for k, v in node.items()}
        if isinstance(node, (list, tuple)):
            return [clean(v) for v in node]
        raise ConfigError(f"不支持的类型 {type(node).__name__}")
    return json.dumps(clean(value), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value) -> str:
    return sha256(canonical(value)).hexdigest()


def text_sha256(path: Path) -> str:
    """按 LF 计算，避免 Windows 检出换行不同造成误报。"""
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def code_sha256() -> str:
    return digest({name: text_sha256(HERE / name) for name in CODE_FILES})


def pixels_sha256(raw: bytes) -> str:
    with Image.open(BytesIO(raw), formats=["PNG"]) as im:
        im.load()
        return sha256(f"{im.mode} {im.width}x{im.height} ".encode() + im.tobytes()).hexdigest()


def load_json(path: Path):
    def once(pairs):
        need(len({k for k, _ in pairs}) == len(pairs), f"{path.name} 有重复字段")
        return dict(pairs)

    def reject(text):
        raise ConfigError(f"{path.name} 含非法数字 {text}")
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=once, parse_constant=reject)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ConfigError(f"无法读取 {path.name}：{type(exc).__name__}") from exc


# ---- 校验 ----

def keys(value, names, where):
    need(isinstance(value, dict), f"{where} 须为对象")
    missing, extra = set(names) - value.keys(), value.keys() - set(names)
    need(not missing and not extra, f"{where} 缺少 {sorted(missing)}，多出 {sorted(extra)}")


def integer(value, low, high, where):
    need(type(value) is int and low <= value <= high, f"{where} 须为 {low} 到 {high} 的整数")


def number(value, low, high, where):
    need(type(value) in (int, float) and math.isfinite(value) and low <= value <= high, f"{where} 须在 {low} 到 {high} 之间")


def text(value, where, limit=1000):
    need(isinstance(value, str) and value.strip() and len(value) <= limit and value.isprintable(), f"{where} 须为非空单行文本")


def pair(value, where):
    need(isinstance(value, list) and len(value) == 2, f"{where} 须为两个整数")
    for v in value:
        integer(v, 0, 4096, where)


def unique(value, where):
    need(isinstance(value, list) and value and len({json.dumps(v) for v in value}) == len(value), f"{where} 须为不重复的非空数组")


def check(c: dict) -> dict:
    """逐项核对，未知字段一律拒绝。"""
    keys(c, ("schema", "name", "work_package", "purpose", "protocol_ref", "mode", "samples", "seeds", "arms", "rotate_arms", "repeats",
             "prompt", "settings", "size_conditioning", "control", "memory", "determinism", "environment", "limits", "metrics"), "配置")
    need(c["schema"] == SCHEMA, f"schema 须为 {SCHEMA}")
    need(isinstance(c["name"], str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{2,40}", c["name"]), "name 须为 3 到 41 位小写字母、数字或连字符")
    for f in ("work_package", "purpose", "protocol_ref"):
        text(c[f], f, 200)
    need(c["mode"] in ("real", "diagnostic"), "mode 须为 real 或 diagnostic。是否模拟由后端决定，不能写在配置里")
    unique(c["samples"], "samples")
    for s in c["samples"]:
        need(isinstance(s, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{2,60}", s), "样本编号只能含小写字母、数字和连字符")
    unique(c["seeds"], "seeds")
    for s in c["seeds"]:
        integer(s, 0, 2 ** 32 - 1, "seeds")
    unique(c["arms"], "arms")
    need(set(c["arms"]) == set(ARMS) or c["mode"] == "diagnostic" and set(c["arms"]) <= set(ARMS), "正式对照须含 none、canny、depth 三组")
    need(type(c["rotate_arms"]) is bool, "rotate_arms 须为布尔值")
    integer(c["repeats"], 1, 5, "repeats")
    keys(c["prompt"], ("positive", "negative", "language"), "prompt")
    text(c["prompt"]["positive"], "prompt.positive")
    # 空串和 null 在 SDXL 里含义不同，前者编码空文本，后者用全零嵌入，所以禁止空串
    if c["prompt"]["negative"] is not None:
        text(c["prompt"]["negative"], "prompt.negative")
    need(c["prompt"]["language"] == "en", "SDXL 只收英文提示")

    s = c["settings"]
    keys(s, ("width", "height", "steps", "strength", "guidance_scale", "scheduler", "dtype", "vae_encode"), "settings")
    for f in ("width", "height"):
        integer(s[f], 256, 1536, f"settings.{f}")
        need(s[f] % 64 == 0, f"settings.{f} 须为 64 的倍数")
    integer(s["steps"], 1, 100, "settings.steps")
    number(s["strength"], 0.01, 1, "settings.strength")
    need(int(s["steps"] * s["strength"]) >= 1, "步数乘以强度不足 1 步")
    number(s["guidance_scale"], 0, 20, "settings.guidance_scale")
    need(s["scheduler"] == "EulerDiscreteScheduler" and s["dtype"] == "fp16" and s["vae_encode"] == "mode",
         "首轮只支持 EulerDiscreteScheduler、fp16 和 VAE 编码取 mode")
    keys(c["size_conditioning"], ("original_size", "crops_top_left", "target_size"), "size_conditioning")
    for f, v in c["size_conditioning"].items():
        pair(v, f"size_conditioning.{f}")
    keys(c["control"], ("scale", "start", "end"), "control")  # 只有一份，两个控制组天然一致
    number(c["control"]["scale"], 0.01, 2, "control.scale")
    number(c["control"]["start"], 0, 1, "control.start")
    number(c["control"]["end"], 0, 1, "control.end")
    need(c["control"]["start"] < c["control"]["end"], "control.start 须小于 end")

    m = c["memory"]
    keys(m, ("strategy", "vae_tile_px", "reserve_mib", "min_total_mib"), "memory")
    need(m["strategy"] in MEMORY, f"memory.strategy 须为 {MEMORY}")
    need(m["vae_tile_px"] is None or m["vae_tile_px"] in (256, 512), "memory.vae_tile_px 须为 null、256 或 512")
    integer(m["reserve_mib"], 0, 8192, "memory.reserve_mib")
    integer(m["min_total_mib"], 1024, 200000, "memory.min_total_mib")
    keys(c["determinism"], ("generator_device", "attention", "deterministic_algorithms"), "determinism")
    need(c["determinism"]["generator_device"] == "cpu" and c["determinism"]["attention"] in ("sdpa_math", "sdpa_default")
         and type(c["determinism"]["deterministic_algorithms"]) is bool, "determinism 取值无效")
    keys(c["environment"], ("python", "torch", "cuda", "packages"), "environment")
    for f in ("python", "torch", "cuda"):
        text(c["environment"][f], f"environment.{f}", 40)
    need(isinstance(c["environment"]["packages"], dict) and c["environment"]["packages"], "environment.packages 须为非空对象")
    for k, v in c["environment"]["packages"].items():
        text(v, f"environment.packages.{k}", 40)

    lim = c["limits"]
    keys(lim, ("max_runs", "max_attempts", "heartbeat_s", "block_timeout_s", "total_timeout_s", "min_free_disk_mib", "idle_max_util_percent"), "limits")
    integer(lim["max_runs"], 1, MAX_RUNS, "limits.max_runs")
    integer(lim["max_attempts"], 1, 3, "limits.max_attempts")
    integer(lim["heartbeat_s"], 1, 1800, "limits.heartbeat_s")
    integer(lim["block_timeout_s"], lim["heartbeat_s"], 7200, "limits.block_timeout_s")
    integer(lim["total_timeout_s"], lim["block_timeout_s"], 6 * 3600, "limits.total_timeout_s")
    integer(lim["min_free_disk_mib"], 0, 10 ** 6, "limits.min_free_disk_mib")
    integer(lim["idle_max_util_percent"], 0, 100, "limits.idle_max_util_percent")
    m = c["metrics"]  # 交给 R12b，容差须在看结果之前写定
    keys(m, ("reference_source", "canny", "tolerances_px", "lines"), "metrics")
    need(m["reference_source"] == "model_geometry", "三组对照须以模型几何为参照。源图 Canny 就是 canny 组的输入，会偏向该组")
    unique(m["tolerances_px"], "metrics.tolerances_px")
    for v in m["tolerances_px"]:
        number(v, 0, 64, "metrics.tolerances_px")
    runs = len(c["samples"]) * len(c["seeds"]) * len(c["arms"]) * c["repeats"]
    need(runs == lim["max_runs"], f"配置展开为 {runs} 次运行，须与 limits.max_runs 相等")
    canonical(c)
    return c


# ---- 样本与权重 ----

@dataclass(frozen=True)
class Sample:
    sample_id: str
    meta: dict
    files: dict  # 文件名 -> 字节
    digest: str


def png_array(raw):
    with Image.open(BytesIO(raw), formats=["PNG"]) as im:
        im.load()
        return np.asarray(im)


def load_sample(sample_id: str, folder: Path = INPUTS) -> Sample:
    """读取样本并逐文件核对摘要、尺寸和条件图取值。"""
    base = folder / sample_id
    meta = load_json(base / "sample.json")
    need(meta.get("schema") == "exp-sample 0.1" and meta.get("sample_id") == sample_id, f"{sample_id} 的 sample.json 不符")
    files = {}
    for name in ("normalized.png", "canny.png", "depth.png", "structure.png", "mask.png"):
        entry = meta["files"].get(name)
        need(entry is not None, f"{sample_id} 没有登记 {name}")
        try:
            raw = (base / name).read_bytes()
        except OSError as exc:
            raise ConfigError(f"{sample_id} 缺少 {name}") from exc
        need(len(raw) == entry["bytes"] and sha256(raw).hexdigest() == entry["sha256"], f"{sample_id} 的 {name} 与登记摘要不符")
        image = png_array(raw)
        need([image.shape[1], image.shape[0]] == meta["size"], f"{sample_id} 的 {name} 尺寸不符")
        if name == "normalized.png":
            need(image.ndim == 3 and image.shape[2] == 3, f"{name} 须为 RGB")
        else:
            need(image.ndim == 2 and image.dtype == np.uint8 and image.max() == 255, f"{name} 须为 8 位灰度，且最亮处为 255")
        if name in ("canny.png", "structure.png", "mask.png"):
            need(set(np.unique(image).tolist()) <= {0, 255}, f"{name} 只能取 0 和 255")
        files[name] = raw
    need(files["canny.png"] != files["depth.png"], "边缘图与深度图相同")
    return Sample(sample_id, meta, files, digest(meta))


def load_weights(path: Path = WEIGHTS) -> dict:
    w = load_json(path)
    keys(w, ("schema", "queried_on", "license", "repos"), "权重清单")
    seen = set()
    for repo in w["repos"]:
        keys(repo, ("model_id", "revision", "folder", "arms", "files"), "权重仓库")
        need(re.fullmatch(r"[0-9a-f]{40}", repo["revision"]), "revision 须为完整提交号")
        need(re.fullmatch(r"[a-z0-9][a-z0-9.-]+", repo["folder"]) and set(repo["arms"]) <= set(ARMS), "权重目录名或组别无效")
        for f in repo["files"]:
            keys(f, ("path", "bytes", "sha256", "git_sha1"), "权重文件")
            parts = f["path"].split("/")
            need(all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.]*", p) for p in parts), "权重路径无效")
            need(f["path"].endswith((".safetensors", ".json", ".txt")), "只接收 safetensors、json 和 txt")
            need((f["sha256"] is None) != (f["git_sha1"] is None), "每个文件须有且只有一种摘要")
            need((repo["folder"], f["path"]) not in seen, "权重文件重复")
            seen.add((repo["folder"], f["path"]))
    return w


# ---- 展开 ----

@dataclass(frozen=True)
class Block:
    """一个子进程的工作：同一样本、种子、组别的全部重复。"""
    pair: str
    sample_id: str
    seed: int
    arm: str
    position: int  # 组内第几个执行，从 0 起

    @property
    def key(self):
        return f"{self.pair}-{self.arm}"


@dataclass(frozen=True)
class Plan:
    config: dict
    samples: dict
    weights: dict
    backend: str
    experiment_id: str
    identity: dict
    blocks: tuple

    def batch_id(self, pair):
        return f"{self.experiment_id}.{pair}"

    def run_id(self, block, repeat):
        return "run_" + digest([self.experiment_id, block.key, repeat])[:24]


def expand(c: dict) -> tuple:
    """按样本、种子成对展开。rotate_arms 时逐对轮换三组次序，免得某组总在最后而吃到升温等影响。"""
    blocks, n = [], 0
    for s in c["samples"]:
        for seed in c["seeds"]:
            k = n % len(c["arms"]) if c["rotate_arms"] else 0
            for position, arm in enumerate(c["arms"][k:] + c["arms"][:k]):
                blocks.append(Block(f"p{n:03d}", s, seed, arm, position))
            n += 1
    return tuple(blocks)


def make_plan(path: Path, backend: str, inputs: Path = INPUTS) -> Plan:
    """实验编号由配置、样本、权重清单、代码和后端共同决定，任何一项改动都会得到新编号。"""
    c = check(load_json(path))
    samples = {s: load_sample(s, inputs) for s in c["samples"]}
    for s in samples.values():
        need(s.meta["size"] == [c["settings"]["width"], c["settings"]["height"]], f"{s.sample_id} 的尺寸与 settings 不符")
    weights = load_weights()
    identity = {"config_sha256": digest(c), "samples": {k: v.digest for k, v in samples.items()},
                "weights_sha256": digest(weights), "code_sha256": code_sha256(), "backend": backend}
    return Plan(c, samples, weights, backend, f"exp-{c['name']}-{digest(identity)[:12]}", identity, expand(c))
