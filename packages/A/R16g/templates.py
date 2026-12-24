"""住宅模板的追加版本。每版保存编译结果及能力快照。"""
import json
from pathlib import Path
from secrets import token_hex

from packages.A.R16c.archive import read_scope
from packages.A.R02b.compiler import compile_brief, replay
from packages.A.R16b.projects import ProjectError, timestamp

MIGRATIONS = Path(__file__).resolve().parent / "migrations"
EDITABLE = {"subject", "site", "view", "projection", "materials", "light", "weather",
            "style", "preserve", "avoid", "height", "camera"}


class Templates:
    def __init__(self, workspace, capabilities):
        self.ws = workspace
        self.capabilities = capabilities

    def save(self, pid, fields, bid=None, expected=0):
        if set(fields) - EDITABLE or not self.capabilities:
            raise ProjectError("FIELD_UNSUPPORTED")
        if isinstance(fields.get("camera"), dict) and fields["camera"].get("mode") == "source":
            raise ProjectError("REF_MISSING")
        self.ws.scope(pid, "tasks")
        with self.ws.store.engine.begin() as db:
            db.exec_driver_sql("BEGIN IMMEDIATE")
            self.ws.scope(pid, "tasks")
            if bid is None:
                bid = "brf_" + token_hex(12)
                current = 0
            else:
                current = db.exec_driver_sql(
                    "SELECT max(version) FROM templates WHERE project_id=? AND brief_id=?",
                    (pid, bid)).scalar()
                if current is None:
                    raise ProjectError("REF_MISSING")
            if expected != current:
                raise ProjectError("VERSION_STALE")
            version = current + 1
            brief = dict(fields, contract="design_brief", contract_version="1.0",
                         design_brief_id=bid, project_id=pid, version=version,
                         template=dict(template_id=bid, version=version),
                         source_view_id=None, created_at=timestamp())
            versions = {c["capability_id"]: dict(snapshot=compile_brief(brief, c), capability=c)
                        for c in self.capabilities}
            db.exec_driver_sql("INSERT INTO templates(project_id,brief_id,version,record) "
                               "VALUES(?,?,?,?)", (pid, bid, version, json.dumps(versions)))
            return next(iter(versions.values()))["snapshot"]

    def list(self, pid):
        read_scope(self.ws, pid, "tasks")
        with self.ws.store.engine.connect() as db:
            rows = db.exec_driver_sql("SELECT record FROM templates WHERE project_id=? "
                                      "ORDER BY rowid DESC", (pid,))
            return [next(iter(json.loads(r).values()))["snapshot"] for r in rows.scalars()]

    def load(self, pid, bid, version, cid):
        read_scope(self.ws, pid, "tasks")
        with self.ws.store.engine.connect() as db:
            raw = db.exec_driver_sql("SELECT record FROM templates WHERE project_id=? "
                                     "AND brief_id=? AND version=?", (pid, bid, version)).scalar()
        entry = json.loads(raw).get(cid) if raw else None
        if entry is None:
            raise ProjectError("REF_MISSING")
        snap = entry["snapshot"]
        replay(snap, entry["capability"])
        if (snap["versions"]["brief"] != [bid, version] or snap["brief"]["project_id"] != pid
                or entry["capability"]["capability_id"] != cid):
            raise ProjectError("VERSION_STALE")
        return snap
