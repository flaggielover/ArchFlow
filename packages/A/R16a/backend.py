"""单进程本机接口，无外部服务。"""
import secrets
import sqlite3
import sys
from datetime import datetime, timezone

import fastapi
from fastapi import FastAPI, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
STARTED = datetime.now(timezone.utc).isoformat()
INSTANCE = secrets.token_hex(6)


@app.get("/api/health")
def health(response: Response):
    response.headers["Cache-Control"] = "no-store"
    request = secrets.token_hex(8)
    print(f"ArchFlow instance={INSTANCE} request={request}", flush=True)
    return {"service": "ArchFlow", "instance": INSTANCE, "request": request, "started": STARTED,
            "python": ".".join(map(str, sys.version_info[:3])), "fastapi": fastapi.__version__,
            "sqlite": sqlite3.sqlite_version, "time": datetime.now(timezone.utc).isoformat()}
