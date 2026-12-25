"""子进程：只做一件事（查环境、准备一对、或跑一个组的全部重复），用标准输出逐行回报。

在导入后端之前就禁止联网和启动其他程序，离线时缺文件会直接报错，不会去下载。
"""
from __future__ import annotations

import json
import os
import sys
import traceback
from pathlib import Path

MARK = "@EXP "
BLOCKED = ("socket.connect", "socket.bind", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto",
           "subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.fork", "os.forkpty", "pty.spawn")


def guard(event, args):
    if event.startswith(BLOCKED):
        raise PermissionError(f"实验进程禁止联网和启动其他程序：{event}")


def say(message, /, **body):
    sys.stdout.write(MARK + json.dumps({"type": message, **body}, ensure_ascii=True, allow_nan=False) + "\n")
    sys.stdout.flush()


def main():
    job = json.loads(sys.stdin.readline())
    sys.addaudithook(guard)
    from packages.B.EXP import backends, config, records
    import numpy as np
    stage = "validate"

    def beat(name, step):
        nonlocal stage
        stage = name
        say("beat", stage=name, step=step)

    try:
        backend = backends.make(job["backend"], job.get("fault"))
        if job["task"] == "environment":
            return say("environment", value=backend.environment())
        plan = config.make_plan(Path(job["config"]), job["backend"])
        if plan.experiment_id != job["experiment_id"]:
            raise records.Failure("condition", "validate", "配置、样本或代码在运行期间被改动")
        folder = Path(job["shared"])
        if job["task"] == "prepare":
            return say("prepared", value=backend.prepare(plan, job["pair"], folder, beat))
        block = next(b for b in plan.blocks if b.key == job["block"])
        want = records.expected_effective(plan, block)
        out, size = Path(job["out"]), (want["height"], want["width"], 3)
        for repeat, image, measured in backend.run(plan, block, job["prepared"], folder, beat):
            wrong = sorted(k for k in want.keys() | measured["effective"].keys() if want.get(k) != measured["effective"].get(k))
            if wrong:
                raise records.Failure("condition", "inference", f"实际参数与配置不符：{'、'.join(wrong)}", repeat)
            if image.shape != size or image.dtype != np.uint8:
                raise records.Failure("condition", "decode", "输出尺寸或位深不符", repeat)
            memory = measured["memory_mib"]
            if records.spilled(measured["step_ms"], memory["device"], memory["device_total"]):
                raise records.Failure("suspected_spill", "inference", "疑似改用系统内存", repeat)
            stage = "store"
            raw = backends.encode_png(image)
            try:
                with open(out / f"r{repeat}.png", "xb") as f:
                    f.write(raw)
                    f.flush()
                    os.fsync(f.fileno())
            except OSError as exc:
                raise records.Failure("storage", "store", f"无法写入输出：{type(exc).__name__}", repeat) from exc
            if image.reshape(-1, 3).std(axis=0).max() < 2:
                raise records.Failure("blank_output", "decode", "输出近似纯色", repeat)
            say("output", repeat=repeat, file=f"r{repeat}.png", measured=measured)
        say("done")
    except records.Failure as exc:
        traceback.print_exc()
        say("failure", kind=exc.kind, stage=exc.stage, repeat=exc.repeat, message=records.redact(exc))
    except config.ConfigError as exc:
        say("failure", kind="condition", stage="validate", repeat=None, message=records.redact(exc))
    except MemoryError:
        say("failure", kind="host_oom", stage=stage, repeat=None, message="系统内存不足")
    except Exception as exc:  # 未预料的错误也要留下类别和阶段，完整堆栈只进本机日志
        traceback.print_exc()
        kind = "cuda_oom" if type(exc).__name__ == "OutOfMemoryError" else "crash"
        say("failure", kind=kind, stage=stage, repeat=None, message=records.redact(f"{type(exc).__name__}: {exc}"))


if __name__ == "__main__":
    main()
