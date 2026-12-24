"""只接收用户明确声明有本地使用权的静态图。"""
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
from secrets import token_hex
from urllib.parse import unquote

from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool
from PIL import Image
import sqlalchemy as sa

from packages.A.R02b.compiler import validate
from packages.A.R16b.projects import ProjectError, directory, name_of, timestamp

MIGRATIONS = Path(__file__).resolve().parent / "migrations"
MIME = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}


def inspect_image(raw, pixel_limit):
    if not (raw.startswith((b"\x89PNG", b"\xff\xd8")) or
            (raw[:4] == b"RIFF" and raw[8:12] == b"WEBP")):
        raise ProjectError("FORMAT_UNSUPPORTED")
    try:
        with Image.open(BytesIO(raw), formats=list(MIME)) as im:
            if im.width * im.height > pixel_limit:
                raise ProjectError("IMAGE_TOO_LARGE")
            fmt = im.format
            if fmt not in MIME:
                raise ProjectError("FORMAT_UNSUPPORTED")
            im.verify()
        with Image.open(BytesIO(raw), formats=[fmt]) as im:
            if getattr(im, "is_animated", False):
                raise ProjectError("FORMAT_UNSUPPORTED")
            im.load()
            orientation = im.getexif().get(274)
            if orientation is not None and orientation not in range(1, 9):
                raise ProjectError("IMAGE_CORRUPT")
            return MIME[fmt], dict(width=im.width, height=im.height), orientation
    except Image.DecompressionBombError as exc:
        raise ProjectError("IMAGE_TOO_LARGE") from exc
    except (ValueError, TypeError, SyntaxError, OSError, OverflowError, IndexError) as exc:
        raise ProjectError("IMAGE_CORRUPT") from exc


def check_rights(rights):
    if (rights["local_use"] != "allowed" or not rights["authorization_ref"]
            or rights["revoked_at"] or (rights["expires_at"] and
            datetime.fromisoformat(rights["expires_at"]) <= datetime.now(timezone.utc))):
        raise ProjectError("AUTH_DENIED")


def read_scope(workspace, pid, kind):
    """归档项目仍可按归属核对既有记录，写入继续使用 Workspace.scope。"""
    if kind not in ("files", "tasks"):
        raise ProjectError("INVALID_DIRECTORY")
    workspace.open(pid)
    return directory(workspace.store.root / pid / kind)


class Archive:
    def __init__(self, workspace, limit=16 * 1024**2, pixels=24000000):
        self.ws, self.limit, self.pixels = workspace, limit, pixels

    def add(self, pid, raw, filename, source, authorization, expires=None):
        folder = self.ws.scope(pid, "files")
        if not authorization or not authorization.strip():
            raise ProjectError("AUTH_DENIED")
        rights = dict(local_use="allowed", external_processing="denied",
                      authorization_ref=name_of(authorization), expires_at=expires, revoked_at=None)
        if expires is not None:
            try:
                if not datetime.fromisoformat(expires).tzinfo:
                    raise ValueError
            except ValueError as exc:
                raise ProjectError("INVALID_EXPIRY") from exc
        check_rights(rights)
        if len(raw) > self.limit:
            raise ProjectError("IMAGE_TOO_LARGE")
        filename = name_of(filename)
        if any(c in filename for c in "/\\:") or filename in (".", ".."):
            raise ProjectError("INVALID_NAME")
        media, size, exif = inspect_image(raw, self.pixels)
        aid = "ast_" + token_hex(12)
        row = dict(contract="asset", contract_version="1.0", asset_id=aid, project_id=pid,
                   role="original", filename=filename, media_type=media,
                   sha256=sha256(raw).hexdigest(), byte_length=len(raw), pixel_size=size,
                   exif_orientation=exif, origin=dict(type="upload", declared_source=name_of(source)),
                   rights=rights, created_at=timestamp())
        validate(row, "asset")
        dest = folder / aid
        created = False
        try:
            with self.ws.store.engine.begin() as db:
                db.exec_driver_sql("BEGIN IMMEDIATE")
                self.ws.scope(pid, "files")
                check_rights(rights)
                with dest.open("xb") as out:
                    created = True
                    out.write(raw)
                    out.flush()
                    os.fsync(out.fileno())
                db.execute(sa.text("INSERT INTO assets(project_id,asset_id,record) VALUES(:p,:a,:r)"),
                           dict(p=pid, a=aid, r=json.dumps(row)))
        except Exception:
            if created:
                dest.unlink(missing_ok=True)
            raise
        return row

    def list(self, pid):
        read_scope(self.ws, pid, "files")
        with self.ws.store.engine.connect() as db:
            return [json.loads(row) for row in db.exec_driver_sql(
                "SELECT record FROM assets WHERE project_id=? ORDER BY rowid DESC", (pid,)).scalars()]

    def _get(self, db, pid, aid):
        if not re.fullmatch("ast_[a-f0-9]{24}", aid):
            raise ProjectError("REF_MISSING")
        record = db.exec_driver_sql("SELECT record FROM assets WHERE project_id=? AND asset_id=?",
                                    (pid, aid)).scalar()
        if not record:
            raise ProjectError("REF_MISSING")
        return json.loads(record)

    def read(self, pid, aid):
        folder = read_scope(self.ws, pid, "files")
        with self.ws.store.engine.connect() as db:
            row = self._get(db, pid, aid)
        check_rights(row["rights"])
        path = folder / aid
        if (path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1
                or path.resolve() != path or path.stat().st_size != row["byte_length"]):
            raise ProjectError("DIGEST_MISMATCH")
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != row["sha256"]:
            raise ProjectError("DIGEST_MISMATCH")
        return row, raw

    def revoke(self, pid, aid):
        read_scope(self.ws, pid, "files")
        with self.ws.store.engine.begin() as db:
            db.exec_driver_sql("BEGIN IMMEDIATE")
            row = self._get(db, pid, aid)
            row["rights"]["revoked_at"] = row["rights"]["revoked_at"] or timestamp()
            db.exec_driver_sql("UPDATE assets SET record=? WHERE project_id=? AND asset_id=?",
                               (json.dumps(row), pid, aid))
            return row


def install(app, archive):
    api = APIRouter(prefix="/api/projects/{pid}/assets")

    @api.post("", status_code=201)
    async def upload(pid: str, request: Request):
        headers = request.headers
        if headers.get("x-local-use") != "allowed":
            raise ProjectError("AUTH_DENIED")
        await run_in_threadpool(archive.ws.scope, pid, "files")
        body = bytearray()
        async for block in request.stream():
            if len(body) + len(block) > archive.limit:
                raise ProjectError("IMAGE_TOO_LARGE")
            body.extend(block)
        return await run_in_threadpool(archive.add, pid, bytes(body),
                                       *[unquote(headers.get(k, "")) for k in
                                         ("x-filename", "x-source", "x-rights-ref")],
                                       headers.get("x-expires-at"))

    @api.get("")
    def assets(pid: str):
        return archive.list(pid)

    @api.post("/{aid}/revoke")
    def revoke(pid: str, aid: str):
        return archive.revoke(pid, aid)

    @api.get("/{aid}")
    def original(pid: str, aid: str):
        row, raw = archive.read(pid, aid)
        return Response(raw, media_type=row["media_type"], headers={
            "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            "Content-Disposition": "attachment", "X-Asset-SHA256": row["sha256"]})

    app.include_router(api)
