"""本机工作台。只执行无外发、无收费的几何图模拟。"""
from secrets import token_hex
from threading import Lock

from fastapi import FastAPI, APIRouter, Request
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


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Save(Strict):
    fields: dict
    brief_id: str | None = None
    expected: int = Field(ge=0, default=0)


class Launch(Strict):
    key: str = Field(min_length=1, max_length=200)
    brief_id: str
    version: int = Field(gt=0)
    capability_id: str
    options: dict
    demonstrate_timeout: bool = False


class Retry(Strict):
    expected: int = Field(gt=0)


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

    routes.install(app, store, "local")
    files = archive.Archive(ws)
    archive.install(app, files)
    preview.install(app, files)
    ledger = jobs.Jobs(ws)
    caps = [adapters.profile(c) for c in (adapters.LINE, adapters.BLOCK)]
    book = templates.Templates(ws, caps)
    serial = Lock()
    api = APIRouter(prefix="/api/projects/{pid}")

    @api.get("/work")
    def state(pid: str):
        return dict(capabilities=caps, templates=book.list(pid), jobs=ledger.list(pid),
                    assets=files.list(pid))

    @api.post("/templates", status_code=201)
    def save(pid: str, body: Save):
        return book.save(pid, body.fields, body.brief_id, body.expected)

    @api.get("/templates/{bid}/{version}/{cid}")
    def replay(pid: str, bid: str, version: int, cid: str):
        return book.load(pid, bid, version, cid)

    def execute(pid, item, timeout=False):
        run = item["run"]
        args = (pid, run["run_id"], len(run["attempts"]), token_hex(12))
        if timeout:
            return ledger.receive(*args, error=jobs.failure())
        try:
            response = adapters.simulate(run["request"])
        except (OSError, ValueError, KeyError):
            return ledger.receive(*args, error=jobs.failure("PROVIDER_REJECTED", "模拟器执行失败"))
        try:
            return ledger.receive(*args, **response)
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
