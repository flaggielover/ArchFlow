"""本机工作台。只执行无外发、无收费的几何图模拟。"""
from contextlib import contextmanager
from typing import Annotated
import errno
import re
from secrets import token_hex
from threading import Lock

from fastapi import FastAPI, APIRouter, Request, Path
from fastapi.responses import JSONResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, ConfigDict, Field

from packages.A.R02b.compiler import InvalidBrief
from packages.A.R16b import routes
from packages.A.R16b.projects import ProjectError, Projects
from packages.A.R16c import archive
from packages.A.R16d import preview
from packages.A.R16e import jobs
from packages.A.R16f import adapters
from packages.A.R16g import templates
from packages.A.R17a.configuration import Configurations


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Save(Strict):
    fields: dict
    brief_id: str | None = None
    expected: int = Field(ge=0, le=2**53 - 1, default=0)


class Preset(Strict):
    brief_id: str
    version: int = Field(gt=0, le=2**53 - 1)
    capability_id: str
    options: dict


class Launch(Preset):
    key: str = Field(min_length=1, max_length=200)
    demonstrate_timeout: bool = False


class Retry(Strict):
    expected: int = Field(gt=0, le=2**53 - 1)


def create(root):
    store = Projects(root)
    store.migrate(extensions=[archive.MIGRATIONS, jobs.MIGRATIONS, templates.MIGRATIONS])
    ws = store.for_owner("local")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def local_only(request, call_next):
        origin = request.headers.get("origin")
        if (origin and origin != str(request.base_url).rstrip("/")) or (
                request.headers.get("sec-fetch-site") == "cross-site"):
            return JSONResponse({"detail": "EGRESS_DENIED"}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.exception_handler(InvalidBrief)
    async def invalid(request: Request, exc: InvalidBrief):
        return JSONResponse({"detail": exc.problems}, status_code=422)

    files = archive.Archive(ws)
    archive.install(app, files)
    preview.install(app, files)
    ledger = jobs.Jobs(ws)
    caps = [adapters.profile(c) for c in (adapters.LINE, adapters.BLOCK)]
    book = templates.Templates(ws, caps)
    presets = Configurations(files, book)
    serial = Lock()
    @contextmanager
    def archive_guard(pid):
        # 单进程中与认领、执行、回执共用同一把锁。中断先处理，归档后不写任务。
        with serial:
            if any(item["run"]["status"] == "running" for item in ledger.list(pid)):
                raise ProjectError("PROJECT_HAS_RUNNING_JOB")
            yield

    routes.install(app, store, "local", archive_guard=archive_guard)
    api = APIRouter(prefix="/api/projects/{pid}")

    @api.get("/work")
    def state(pid: str):
        return dict(capabilities=caps, templates=book.list(pid), jobs=ledger.list(pid),
                    assets=files.list(pid))

    @api.post("/templates", status_code=201)
    def save(pid: str, body: Save):
        return book.save(pid, body.fields, body.brief_id, body.expected)

    @api.get("/templates/{bid}/{version}/{cid}")
    def replay(pid: str, bid: str, version: Annotated[int, Path(gt=0, le=2**53 - 1)], cid: str):
        return book.load(pid, bid, version, cid)

    @api.post("/presets")
    def save_preset(pid: str, body: Preset):
        with serial:
            try:
                key = presets.save(pid, body.brief_id, body.version, body.capability_id, body.options)
            except OSError as exc:
                if exc.errno == errno.ENOSPC or getattr(exc, "winerror", None) in (39, 112):
                    return JSONResponse({"detail": "PRESET_NO_SPACE"}, status_code=507)
                return JSONResponse({"detail": "PRESET_IO_FAILED"}, status_code=500)
            return {"key": key}

    @api.get("/presets")
    def keys(pid: str):
        with serial:
            subjects = {(b["design_brief_id"], b["version"]): b["subject"]
                        for s in book.list(pid) for b in [s["brief"]]}
            names = {"width": "宽", "seed": "种子", "quality": "质量"}
            result = []
            for p in sorted(ws.scope(pid, "tasks").iterdir()):
                if not re.fullmatch(r"[0-9a-f]{64}\.json", p.name):
                    continue
                try:
                    old = presets.history(pid, p.stem)
                    ref = old["brief"]
                    subject = subjects[ref["design_brief_id"], ref["version"]]
                    short = subject if len(subject) <= 12 else subject[:12] + "…"
                    parts = [short, f'v{ref["version"]}', old["adapter"]["name"]]
                    for field in old["settings"]:
                        default = "默认" if field["source"] == "default" else ""
                        parts.append(f'{names[field["name"]]} {field["value"]}{default}')
                    label = " · ".join(parts)
                except (OSError, ProjectError, KeyError, TypeError, ValueError):
                    label = "不可用"
                result.append({"key": p.stem, "label": label})
            return result

    @api.get("/presets/{key}")
    def restore(pid: str, key: str):
        with serial:
            # 还原只读出当前仍有效的模拟配置，不创建任务。
            item = presets.load(pid, key)
            return item["request"]

    def execute(pid, item, timeout=False):
        run = item["run"]
        args = (pid, run["run_id"], len(run["attempts"]), token_hex(12))
        if timeout:
            return ledger.receive(*args, error=jobs.failure())
        try:
            response = adapters.simulate(run["request"])
            width = next(s["value"] for s in run["request"]["settings"] if s["name"] == "width")
            _, dimensions, _ = archive.inspect_image(response["png"], files.pixels)
            # 仅限当前两个几何模拟器。真实适配器必须按各自声明校验。
            if (dimensions["width"], dimensions["height"]) != (width, width * 5 // 8):
                raise ValueError("模拟输出尺寸与已保存请求不一致")
        except Exception:
            # 将模拟器边界的异常记入本次尝试。不中断进程退出，也不捕获台账写入错误。
            return ledger.receive(*args, error=jobs.failure("PROVIDER_REJECTED", "模拟器执行失败"))
        try:
            return ledger.receive(*args, **response)
        except (ProjectError, InvalidBrief, TypeError) as exc:
            if isinstance(exc, ProjectError) and str(exc) not in {
                "IMAGE_CORRUPT", "IMAGE_TOO_LARGE", "FORMAT_UNSUPPORTED", "STATE_INCONSISTENT"
            }:
                raise
            return ledger.receive(*args, error=jobs.failure("PROVIDER_REJECTED", "模拟输出无效"))
        except OSError:
            return ledger.receive(*args, error=jobs.failure("STORAGE_FAILED", "本机结果写入失败"))

    @api.post("/jobs")
    def launch(pid: str, body: Launch):
        with serial:
            snap = book.load(pid, body.brief_id, body.version, body.capability_id)
            request = adapters.prepare(body.capability_id, snap, body.options)
            item, new = ledger.submit(pid, body.key, request)
            return execute(pid, item, body.demonstrate_timeout) if new else item

    @api.post("/jobs/{rid}/retry")
    def retry(pid: str, rid: str, body: Retry):
        with serial:
            run = ledger.read(pid, rid)["run"]
            q = run["request"]
            ref = q["brief"]
            snap = book.load(pid, ref["design_brief_id"], ref["version"], q["capability_id"])
            opts = {s["name"]: s["value"] for s in q["settings"] if s["source"] == "explicit"}
            if adapters.prepare(q["capability_id"], snap, opts) != q:
                raise ProjectError("VERSION_STALE")
            return execute(pid, ledger.retry(pid, rid, body.expected))

    @api.post("/jobs/{rid}/recover")
    def recover(pid: str, rid: str, body: Retry):
        with serial:
            run = ledger.read(pid, rid)["run"]
            if run["status"] != "running" or len(run["attempts"]) != body.expected:
                raise ProjectError("STATE_INCONSISTENT")
            return ledger.receive(pid, rid, body.expected, token_hex(12),
                                  error=jobs.failure("TIMEOUT", "已确认本机模拟中断"))

    app.include_router(api)
    return app
