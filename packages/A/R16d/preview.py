"""按需生成预览，不持久化副本或元数据。"""
from io import BytesIO

import numpy as np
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
            if source.mode.startswith("I;16"):
                # 按完整 16 位范围舍入，不对不同图片分别拉伸。
                values = np.asarray(source)
                gray = ((values.astype(np.uint32) + 128) // 257).astype(np.uint8)
                transparent = source.info.get("transparency")
                source = Image.fromarray(gray)
                if transparent is not None:
                    alpha = np.where(values == transparent, 0, 255).astype(np.uint8)
                    source.putalpha(Image.fromarray(alpha))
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
