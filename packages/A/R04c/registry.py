"""只接受后台独立台账和 R04a/b 的原件。浏览器不能提交核验状态。"""
import json
import os
from pathlib import Path

from packages.A.R02b.compiler import digest
from packages.A.R16b.projects import ProjectError, timestamp
from packages.A.R16c.archive import Archive, check_rights, read_scope
from packages.A.R16e.jobs import uid
from packages.B.R04a import common, rhino
from packages.B.R04b import sketchup

MIGRATIONS = Path(__file__).resolve().parent / "migrations"
ADAPTERS = {"rhino": rhino.adapt, "sketchup": sketchup.adapt}


class SourceArchive(Archive):
    def view(self, pid, vid):
        read_scope(self.ws, pid, "files")
        with self.ws.store.engine.connect() as db:
            row = db.exec_driver_sql(
                "SELECT record,sha256 FROM source_views WHERE project_id=? AND view_id=?",
                (pid, vid)).first()
        if not row:
            raise ProjectError("REF_MISSING")
        record = json.loads(row[0])
        if (digest(record) != row[1] or record["project_id"] != pid
                or record["source_view_id"] != vid):
            raise ProjectError("DIGEST_MISMATCH")
        return record

    def register(self, pid, aid, host, description, registration, anchors):
        if host not in ADAPTERS or not registration:
            raise ProjectError("APPROVAL_MISSING")
        image, raw = self.read(pid, aid)
        if image["role"] != "original":
            raise ProjectError("SOURCE_MISMATCH")
        ids = dict(source_view_id=uid("viw"), normalized_asset_id=uid("ast"), created_at=timestamp())
        try:
            adapted = ADAPTERS[host](image, raw, description, registration, anchors, ids,
                                      dict(width=1024, height=1024))
        except common.Refused as error:
            raise ProjectError(error.error["code"]) from error
        view = adapted["source_view"]
        if adapted["errors"]:
            raise ProjectError(adapted["errors"][0]["code"])
        if adapted["pending"] or view["verification"]["status"] != "verified":
            raise ProjectError("APPROVAL_MISSING")
        if view["variant_id"] is not None or view["view_type"] == "unknown":
            raise ProjectError("REF_MISSING")
        derived = adapted["normalized_asset"]
        dst = self.ws.scope(pid, "files") / derived["asset_id"]
        created = False
        try:
            with self.ws.store.engine.begin() as db:
                db.exec_driver_sql("BEGIN IMMEDIATE")
                self.ws.scope(pid, "files")
                current = self._get(db, pid, aid)
                check_rights(current["rights"])
                if digest(current) != digest(image):
                    raise ProjectError("VERSION_STALE")
                with dst.open("xb") as f:
                    created = True
                    f.write(adapted["normalized_png"])
                    f.flush()
                    os.fsync(f.fileno())
                db.exec_driver_sql("INSERT INTO assets(project_id,asset_id,record) VALUES(?,?,?)",
                                   (pid, derived["asset_id"], json.dumps(derived)))
                db.exec_driver_sql("INSERT INTO source_views VALUES(?,?,?,?)",
                                   (pid, view["source_view_id"], json.dumps(view), digest(view)))
        except Exception:
            if created:
                dst.unlink(missing_ok=True)
            raise
        return view

    def read(self, pid, aid):
        row, data = super().read(pid, aid)
        if row["role"] == "original":
            return row, data
        if row["role"] == "output":
            from packages.A.R16e.jobs import Jobs
            run = Jobs(self.ws).read(pid, row["origin"]["run_id"])
            if (run["output"]["asset_id"] != aid or run["run"]["request"]["task"] != "image_to_image"
                    or run["result"]["status"] != "valid"):
                raise ProjectError("SOURCE_MISMATCH")
            request = run["run"]["request"]
            view = self.view(pid, request["source_view_id"])
            if view["normalization"]["asset_id"] != request["input_asset_id"]:
                raise ProjectError("SOURCE_MISMATCH")
            row_norm, _ = super().read(pid, request["input_asset_id"])
            if row_norm["origin"]["parent_asset_id"] != view["asset_id"]:
                raise ProjectError("SOURCE_MISMATCH")
        else:
            row_norm = row
        if row_norm["role"] != "normalized":
            raise ProjectError("SOURCE_MISMATCH")
        original, _ = super().read(pid, row_norm["origin"]["parent_asset_id"])
        if original["role"] != "original":
            raise ProjectError("SOURCE_MISMATCH")
        return row, data
