"""PE 环境指纹：记录并核对推理环境，不加载模型，不联网，不改系统设置。

collect  采集事实、逐项核对、写出回执
verify   只凭回执复算指纹和结论，可与第二份回执比较

只用标准库，所以依赖装坏时仍能给出回执。需要 torch 的部分在子进程里运行，
这样即使驱动崩溃或卡死，也能记录下来。
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import importlib.metadata as metadata
import json
import os
import platform
import re
import site
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
RECEIPT_VERSION = "pe-receipt 1.0"
MIB = 1024 * 1024
PROBE_MARK = "PE_PROBE_JSON:"
PROBE_TIMEOUT_S = 300
IDLE_SAMPLES = 5
IDLE_MAX_UTILIZATION = 10  # 百分比，初始设定，待本机数据校准
PIN_FILES = ("requirements.in", "lock.txt", "torch-cu124.txt")
INSTALLER_PACKAGES = {"pip", "setuptools", "wheel"}
SYSMEM_POLICIES = ("driver-default", "prefer-no-fallback", "prefer-fallback", "unknown")

# 每个配置写明期望值。None 表示该配置下无法核对，只能记为 not_run。
PROFILES = {
    "windows-gpu": {
        "system": "Windows",
        "machine": "AMD64",
        "python": "3.11.9",
        "torch": "2.6.0+cu124",
        "torch_cuda": "12.4",
        "gpu_name": "NVIDIA GeForce RTX 4060 Laptop GPU",
        "gpu_total_mib": 8188,
    },
    "cloud-cpu": {
        "system": "Linux",
        "machine": "x86_64",
        "python": "3.11",
        "torch": None,
        "torch_cuda": None,
        "gpu_name": None,
        "gpu_total_mib": None,
    },
}


# ---------- 摘要与文件 ----------

def canonical(value) -> bytes:
    """只含字符串、整数、布尔、null 和 ASCII 键时，结果与 RFC 8785 相同。"""
    def check(node):
        if isinstance(node, float):
            raise TypeError("指纹字段不能是浮点数")
        if isinstance(node, dict):
            for key, child in node.items():
                if not (isinstance(key, str) and key.isascii()):
                    raise TypeError("指纹字段名须为 ASCII 字符串")
                check(child)
        elif isinstance(node, (list, tuple)):
            for child in node:
                check(child)
    check(value)
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def fingerprint(stable: dict) -> str:
    return hashlib.sha256(canonical(stable)).hexdigest()


def text_sha256(path: Path) -> str:
    """按 LF 计算，避免 Windows 检出时换行被改成 CRLF 而误报。"""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def read_pins(path: Path) -> dict[str, str]:
    pins = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"([A-Za-z0-9][\w.-]*)==([^\s;\\]+)", line)
        if match:
            pins[normalize(match[1])] = match[2]
    return pins


# ---------- 采集 ----------

def run(command: list[str], timeout: int, env=None):
    """返回 (退出码, 标准输出)。找不到程序为 None，超时为 'timeout'。"""
    try:
        # 超时时 subprocess.run 只终止这里启动的子进程
        done = subprocess.run(command, capture_output=True, timeout=timeout, env=env)
    except FileNotFoundError:
        return None, ""
    except subprocess.TimeoutExpired:
        return "timeout", ""
    return done.returncode, done.stdout.decode("utf-8", "replace")


def number(text: str):
    text = text.strip()
    return int(text) if re.fullmatch(r"\d+", text) else None


def collect_gpu(sleep=time.sleep) -> dict:
    # 不查询 UUID、序列号和进程名
    fields = "name,driver_version,memory.total"
    code, out = run(["nvidia-smi", f"--query-gpu={fields}", "--format=csv,noheader,nounits"], 30)
    if code != 0:
        return {"status": "absent" if code is None else "error", "devices": [], "idle": []}
    devices = []
    for line in filter(str.strip, out.splitlines()):
        name, driver, total = (part.strip() for part in line.split(","))
        devices.append({"name": name, "driver": driver, "total_mib": number(total)})
    idle = []
    for index in range(IDLE_SAMPLES):
        if index:
            sleep(1)
        code, out = run(["nvidia-smi", "--id=0", "--query-gpu=memory.used,memory.free,utilization.gpu",
                         "--format=csv,noheader,nounits"], 30)
        parts = [number(part) for part in out.strip().split(",")] if code == 0 else []
        if len(parts) != 3:
            parts = [None, None, None]
        idle.append(dict(zip(("used_mib", "free_mib", "utilization_pct"), parts)))
    return {"status": "ok", "devices": devices, "idle": idle}


def installed_packages() -> dict[str, str]:
    found = {}
    for dist in metadata.distributions():
        name = dist.metadata["Name"]
        if name:
            found.setdefault(normalize(name), dist.version)
    return dict(sorted(found.items()))


def dependency_conflicts() -> list[str] | None:
    """等同于 pip check。缺少 packaging 时无法判断，返回 None。"""
    try:
        from packaging.requirements import Requirement
    except ImportError:
        return None
    installed = installed_packages()
    problems = set()
    for dist in metadata.distributions():
        for text in dist.requires or []:
            need = Requirement(text)
            if need.marker and not need.marker.evaluate({"extra": ""}):
                continue
            version = installed.get(normalize(need.name))
            if version is None or not need.specifier.contains(version, prereleases=True):
                problems.add(f"{normalize(dist.metadata['Name'])}: {need.name}{need.specifier}, 实际 {version}")
    return sorted(problems)


def system_site_enabled() -> bool:
    config = Path(sys.prefix) / "pyvenv.cfg"
    if not config.is_file():
        return True
    text = config.read_text(encoding="utf-8", errors="replace").lower()
    return bool(re.search(r"include-system-site-packages\s*=\s*true", text))


def probe_environment() -> dict[str, str]:
    env = dict(os.environ)
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
               DO_NOT_TRACK="1", CUDA_DEVICE_ORDER="PCI_BUS_ID", PYTHONIOENCODING="utf-8")
    return env


def run_probe() -> dict:
    code, out = run([sys.executable, "-B", str(Path(__file__).resolve()), "_probe"],
                    PROBE_TIMEOUT_S, probe_environment())
    for line in reversed(out.splitlines()):
        if line.startswith(PROBE_MARK):
            return {"status": "ok", **json.loads(line[len(PROBE_MARK):])}
    return {"status": "timeout" if code == "timeout" else "crash",
            "exit_code": code if isinstance(code, int) else None}


def probe_main() -> None:
    """子进程入口。先封住网络，再导入推理库。"""
    attempts = 0

    def refuse(*_args, **_kwargs):
        nonlocal attempts
        attempts += 1
        raise OSError("PE 探测期间禁止联网")

    def loopback_only(original):
        def guarded(self, address):
            # Windows 的 socketpair 靠回环地址实现，不算联网
            if isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1"):
                return original(self, address)
            return refuse()
        return guarded

    socket.socket.connect = loopback_only(socket.socket.connect)
    socket.socket.connect_ex = loopback_only(socket.socket.connect_ex)
    socket.create_connection = refuse
    socket.getaddrinfo = refuse

    result = {"import_error": None, "torch": None, "cuda": None}
    try:
        import cv2  # noqa: F401
        import torch
        import torchvision  # noqa: F401
        from diffusers import (AutoencoderKL, ControlNetModel, StableDiffusionXLControlNetImg2ImgPipeline,
                               StableDiffusionXLImg2ImgPipeline, UNet2DConditionModel)
        from transformers import CLIPTextModel, CLIPTextModelWithProjection, CLIPTokenizer
        result["classes"] = sorted(item.__name__ for item in (
            AutoencoderKL, ControlNetModel, StableDiffusionXLControlNetImg2ImgPipeline,
            StableDiffusionXLImg2ImgPipeline, UNet2DConditionModel, CLIPTextModel,
            CLIPTextModelWithProjection, CLIPTokenizer))
        result["group_offload_api"] = all(hasattr(item, "enable_group_offload")
                                          for item in (UNet2DConditionModel, ControlNetModel))
        result["torch"] = {"version": torch.__version__, "cuda": torch.version.cuda,
                           "cudnn": torch.backends.cudnn.version(), "cuda_available": torch.cuda.is_available()}
    except Exception as error:  # 只记类型，错误文字可能带本机路径
        result["import_error"] = type(error).__name__
    if result["torch"] and result["torch"]["cuda_available"]:
        result["cuda"] = probe_cuda(torch)
    result["network_attempts"] = attempts
    print(PROBE_MARK + json.dumps(result), flush=True)


def probe_cuda(torch) -> dict:
    try:
        device = torch.device("cuda:0")
        properties = torch.cuda.get_device_properties(device)
        source = torch.arange(16 * MIB, dtype=torch.int64).to(torch.uint8)  # 16 MiB，不是全零
        same = torch.equal(source.to(device).cpu(), source)
        # 半精度矩阵乘，确认计算核可用。2 × 3 × 64 = 384，FP16 可精确表示
        product = torch.full((64, 64), 2.0, dtype=torch.float16, device=device) @ \
            torch.full((64, 64), 3.0, dtype=torch.float16, device=device)
        torch.cuda.synchronize(device)
        free, total = torch.cuda.mem_get_info(device)
        return {"error": None, "name": properties.name,
                "capability": ".".join(map(str, torch.cuda.get_device_capability(device))),
                "total_mib": total // MIB, "free_mib": free // MIB, "roundtrip": same,
                "fp16_matmul": bool((product == 384).all().item())}
    except Exception as error:
        return {"error": type(error).__name__}


def collect_facts(profile: str, sysmem_policy: str) -> dict:
    gpu = collect_gpu()
    probe = run_probe()
    torch_info = probe.get("torch") or {}
    stable = {
        "location": profile,
        "os": {"system": platform.system(), "release": platform.release(),
               "version": platform.version(), "machine": platform.machine()},
        "python": {"implementation": platform.python_implementation(), "version": platform.python_version()},
        "packages": installed_packages(),
        "gpu": [dict(device) for device in gpu["devices"]],
        "torch": {key: torch_info.get(key) for key in ("version", "cuda", "cudnn")},
        "sysmem_policy": sysmem_policy,
        "pins": {name: text_sha256(HERE / name) for name in PIN_FILES},
    }
    observed = {
        "isolation": {"venv": sys.prefix != sys.base_prefix, "system_site": system_site_enabled(),
                      "user_site": bool(site.ENABLE_USER_SITE), "pythonpath_set": bool(os.environ.get("PYTHONPATH"))},
        "dependency_conflicts": dependency_conflicts(),
        "gpu_status": gpu["status"],
        "gpu_idle": gpu["idle"],
        "probe": probe,
    }
    return {"stable": stable, "observed": observed}


# ---------- 核对（纯函数，verify 会重放） ----------

def evaluate(facts: dict, profile: str, pins: dict[str, dict[str, str]]) -> list[dict]:
    want, stable, seen = PROFILES[profile], facts["stable"], facts["observed"]
    probe, checks = seen["probe"], []

    def add(name, ok, expected, actual):
        status = "not_run" if ok is None else "pass" if ok else "fail"
        checks.append({"id": name, "status": status, "expected": expected, "actual": actual})

    add("os", (stable["os"]["system"], stable["os"]["machine"]) == (want["system"], want["machine"]),
        f"{want['system']} {want['machine']}", f"{stable['os']['system']} {stable['os']['machine']}")

    version = stable["python"]["version"]
    add("python", version == want["python"] or version.startswith(want["python"] + "."), want["python"], version)

    isolation = seen["isolation"]
    add("isolated", isolation == {"venv": True, "system_site": False, "user_site": False, "pythonpath_set": False},
        "独立虚拟环境，不带系统包、用户包和 PYTHONPATH", isolation)

    packages = stable["packages"]
    wrong = {name: packages.get(name) for name, pin in pins["direct"].items()
             if (packages.get(name) or "").split("+")[0] != pin}
    add("direct_pins", not wrong, "与 requirements.in 相同", wrong or "相同")

    if want["system"] == "Windows":
        locked = {**pins["lock"], **pins["torch"]}
        actual = {name: value for name, value in packages.items() if name not in INSTALLER_PACKAGES}
        diff = {name: [locked.get(name), actual.get(name)] for name in sorted(locked.keys() | actual.keys())
                if locked.get(name) != actual.get(name)}
        add("full_lock", not diff, "与 lock.txt、torch-cu124.txt 逐项相同", diff or "相同")
    else:
        add("full_lock", None, "锁文件只适用于 Windows", None)

    conflicts = seen["dependency_conflicts"]
    add("dependencies", None if conflicts is None else not conflicts, "没有冲突", conflicts)

    add("imports", probe["status"] == "ok" and probe["import_error"] is None and probe["group_offload_api"],
        "两条 SDXL 管线可导入，且有按块卸载接口",
        probe["import_error"] or "可导入" if probe["status"] == "ok" else probe["status"])
    attempts = probe.get("network_attempts")
    add("offline", None if attempts is None else attempts == 0, 0, attempts)

    if want["gpu_name"] is None:
        for name in ("gpu", "gpu_idle", "torch_build", "cuda"):
            add(name, None, "该执行位置没有 GPU", None)
        return checks

    devices = stable["gpu"]
    add("gpu", len(devices) >= 1 and devices[0]["name"] == want["gpu_name"]
        and devices[0]["total_mib"] == want["gpu_total_mib"],
        f"{want['gpu_name']}, {want['gpu_total_mib']} MiB", devices or seen["gpu_status"])

    load = [sample["utilization_pct"] for sample in seen["gpu_idle"]]
    add("gpu_idle", None if not load or None in load else max(load) <= IDLE_MAX_UTILIZATION,
        f"{IDLE_SAMPLES} 次采样的占用都不超过 {IDLE_MAX_UTILIZATION}%", load)

    build = stable["torch"]
    add("torch_build", (build["version"], build["cuda"]) == (want["torch"], want["torch_cuda"]),
        f"{want['torch']}, CUDA {want['torch_cuda']}", f"{build['version']}, CUDA {build['cuda']}")

    cuda = probe.get("cuda") or {}
    add("cuda", cuda.get("error", "missing") is None and cuda["roundtrip"] and cuda["fp16_matmul"]
        and cuda["name"] == want["gpu_name"],
        "16 MiB 写入读回一致，FP16 计算正确", cuda or "CUDA 不可用")
    return checks


def conclude(checks: list[dict]) -> str:
    states = {check["status"] for check in checks}
    return "fail" if "fail" in states else "incomplete" if "not_run" in states else "pass"


def load_pins() -> dict[str, dict[str, str]]:
    return {"direct": read_pins(HERE / "requirements.in"), "lock": read_pins(HERE / "lock.txt"),
            "torch": read_pins(HERE / "torch-cu124.txt")}


def build_receipt(facts: dict, profile: str) -> dict:
    checks = evaluate(facts, profile, load_pins())
    digest = fingerprint(facts["stable"])
    return {"receipt_version": RECEIPT_VERSION, "profile": profile,
            "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "tool_sha256": text_sha256(Path(__file__).resolve()),
            "env_ref": f"env:{digest}", "conclusion": conclude(checks), "checks": checks, "facts": facts}


# ---------- 脱敏与写出 ----------

def private_tokens() -> dict[str, str]:
    tokens = {"主机名": platform.node(), "用户目录": str(Path.home()), "环境目录": sys.prefix}
    try:
        tokens["用户名"] = getpass.getuser()
    except (OSError, KeyError, ImportError):
        pass
    return {label: token for label, token in tokens.items() if token and len(token) >= 3}


def leaked(receipt: dict, tokens: dict[str, str]) -> list[str]:
    """返回泄漏的类别，不返回内容。只查值，不查字段名。"""
    values: list[str] = []

    def walk(node):
        if isinstance(node, dict):
            for child in node.values():
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)
        elif isinstance(node, str):
            values.append(node.lower())
    walk(receipt)
    return [label for label, token in tokens.items()
            if any(re.search(rf"(?<!\w){re.escape(token.lower())}(?!\w)", value) for value in values)]


def write_receipt(receipt: dict, target: Path) -> None:
    target = target.resolve()
    if any((parent / ".git").exists() for parent in target.parents):
        raise SystemExit("拒绝写入：回执须放在 Git 仓库之外")
    found = leaked(receipt, private_tokens())
    if found:
        raise SystemExit("拒绝写入：回执含有" + "、".join(found))
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "x", encoding="utf-8", newline="\n") as handle:  # 已存在则报错，不覆盖
        json.dump(receipt, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


# ---------- 复算 ----------

def verify(receipt: dict) -> list[str]:
    """回执来自外部，先核对结构和文件名，再读取本地文件。"""
    if not isinstance(receipt, dict) or receipt.get("receipt_version") != RECEIPT_VERSION:
        return ["回执版本不受支持"]
    if receipt.get("profile") not in tuple(PROFILES):
        return ["执行位置未知"]
    try:
        pins = receipt["facts"]["stable"]["pins"]
        if not isinstance(pins, dict) or set(pins) != set(PIN_FILES):
            return ["依赖清单须恰好是 " + "、".join(PIN_FILES)]
        return recompute(receipt, pins)
    except (KeyError, TypeError, AttributeError, IndexError, ValueError):
        return ["回执结构不完整，无法复算"]


def recompute(receipt: dict, pins: dict) -> list[str]:
    problems, facts = [], receipt["facts"]
    if facts["stable"]["location"] != receipt["profile"]:
        problems.append("执行位置前后不一致")
    if receipt["env_ref"] != f"env:{fingerprint(facts['stable'])}":
        problems.append("指纹与事实不符")
    if receipt["tool_sha256"] != text_sha256(Path(__file__).resolve()):
        problems.append("采集所用脚本与本地脚本不同")
    for name in PIN_FILES:  # 只用固定文件名，不用回执里的名字拼路径
        if pins[name] != text_sha256(HERE / name):
            problems.append(f"{name} 与本地文件不同")
    checks = evaluate(facts, receipt["profile"], load_pins())
    if checks != receipt["checks"]:
        problems.append("核对结果无法复现")
    if conclude(checks) != receipt["conclusion"]:
        problems.append("结论无法复现")
    return problems


def differences(left, right, path="") -> list[str]:
    if isinstance(left, dict) and isinstance(right, dict):
        return [line for key in sorted(left.keys() | right.keys())
                for line in differences(left.get(key), right.get(key), f"{path}.{key}".lstrip("."))]
    return [] if left == right else [f"{path}: {left} -> {right}"]


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows 控制台默认编码可能写不出中文
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="PE 环境指纹")
    commands = parser.add_subparsers(dest="command", required=True)
    collect = commands.add_parser("collect", help="采集并写出回执")
    collect.add_argument("--profile", choices=PROFILES, required=True)
    collect.add_argument("--sysmem-policy", choices=SYSMEM_POLICIES, default="unknown",
                         help="人工查看的驱动设置，工具不读取也不修改")
    collect.add_argument("--out", type=Path, required=True, help="仓库之外的新文件")
    check = commands.add_parser("verify", help="复算回执，可比较两份")
    check.add_argument("receipts", type=Path, nargs="+")
    commands.add_parser("_probe")
    args = parser.parse_args(argv)

    if args.command == "_probe":
        probe_main()
        return 0
    if args.command == "collect":
        receipt = build_receipt(collect_facts(args.profile, args.sysmem_policy), args.profile)
        write_receipt(receipt, args.out)
        for item in receipt["checks"]:
            print(f"{item['status']:8} {item['id']}")
        print(f"结论 {receipt['conclusion']}\n{receipt['env_ref']}")
        return {"pass": 0, "fail": 1, "incomplete": 3}[receipt["conclusion"]]

    if len(args.receipts) > 2:
        parser.error("最多比较两份回执")
    receipts = [json.loads(path.read_text(encoding="utf-8")) for path in args.receipts]
    bad = False
    for index, receipt in enumerate(receipts, 1):
        problems = verify(receipt)
        bad |= bool(problems)
        print(f"回执 {index}: " + ("；".join(problems) or f"复算一致，结论 {receipt['conclusion']}"))
    if len(receipts) == 2 and bad:
        print("回执未通过复算，不比较环境")
    elif len(receipts) == 2:
        changed = differences(receipts[0]["facts"]["stable"], receipts[1]["facts"]["stable"])
        bad |= bool(changed)
        print("环境相同" if not changed else "环境不同，不得同组比较\n" + "\n".join(changed))
    return int(bad)


if __name__ == "__main__":
    sys.exit(main())
