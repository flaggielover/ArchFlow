"""按需生成预览，不持久化副本或元数据。"""
from io import BytesIO

from PIL import Image, ImageOps
from fastapi import Response

from packages.A.R16b.projects import ProjectError


def render(archive, pid, aid, kind):
    if kind not in ("full", "thumb"):
        raise ProjectError("FIELD_UNSUPPORTED")
    row, raw = archive.read(pid, aid)
    try:
        with Image.open(BytesIO(raw)) as source:
            ImageOps.exif_transpose(source, in_place=True)
            if kind == "thumb":
                source.thumbnail((320, 320), Image.Resampling.LANCZOS)
            with source.convert("RGBA" if "A" in source.getbands() or
                                "transparency" in source.info else "RGB") as out:
                out.info.clear()
                data = BytesIO()
                out.save(data, "PNG")
                return row, data.getvalue()
    except (OSError, ValueError, SyntaxError) as exc:
        raise ProjectError("PREVIEW_FAILED") from exc


def install(app, archive):
    @app.get("/api/projects/{pid}/assets/{aid}/preview/{kind}")
    def preview(pid: str, aid: str, kind: str):
        row, raw = render(archive, pid, aid, kind)
        return Response(raw, media_type="image/png", headers={
            "Cache-Control": "no-store", "X-Original-Id": row["asset_id"],
            "X-Original-SHA256": row["sha256"], "X-Content-Type-Options": "nosniff"})
