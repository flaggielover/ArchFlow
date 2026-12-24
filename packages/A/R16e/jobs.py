"""单机模拟执行账本。回执只允许受信执行器提交。"""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
from secrets import token_hex

from packages.A.R16c.archive import read_scope
from packages.A.R02b.compiler import digest, validate
from packages.A.R16b.projects import ProjectError, timestamp

MIGRATIONS = Path(__file__).resolve().parent / "migrations"


def uid(prefix):
    return prefix + "_" + token_hex(12)


def failure(code="TIMEOUT", message="本机演示超时"):
    return dict(code=code, message=message, field=None, stage="inference", retryable=True)


def start(run):
    attempt = dict(attempt_id=uid("att"), attempt_no=len(run["attempts"]) + 1,
                   status="running", started_at=timestamp(), ended_at=None,
                   receipt_id=None, late_receipt_ids=[], environment_ref="local-simulation-v1",
                   effective_settings=[], peak_vram_mib=None, error=None,
                   timing_ms=dict.fromkeys("queue load preprocess inference decode store".split()),
                   cost=dict(currency="USD", amount="0"))
    run["attempts"].append(attempt)
    run["status"] = "running"
    validate(run, "run")


class Jobs:
    def __init__(self, workspace):
        self.ws = workspace

    @contextmanager
    def transaction(self, pid):
        self.ws.scope(pid, "tasks")
        with self.ws.store.engine.begin() as db:
            db.exec_driver_sql("BEGIN IMMEDIATE")
            self.ws.scope(pid, "tasks")
            try:
                yield db
            except Exception:
                pending = db.info.pop("uncommitted_file", None)
                if pending:
                    pending.unlink(missing_ok=True)
                raise

    def list(self, pid):
        read_scope(self.ws, pid, "tasks")
        with self.ws.store.engine.connect() as db:
            return [json.loads(row) for row in db.exec_driver_sql(
                "SELECT record FROM runs WHERE project_id=? ORDER BY rowid DESC", (pid,)).scalars()]

    def submit(self, pid, key, request):
        fingerprint = digest(request)
        with self.transaction(pid) as db:
            raw = db.exec_driver_sql("SELECT record FROM runs WHERE project_id=? AND idem=?",
                                     (pid, key)).scalar()
            if raw:
                existing = json.loads(raw)
                if existing["run"]["request_sha256"] != fingerprint:
                    raise ProjectError("IDEMPOTENCY_CONFLICT")
                return existing, False
            run = dict(contract="run", contract_version="1.0", run_id=uid("run"),
                       project_id=pid, idempotency_key=key, request=request,
                       request_sha256=fingerprint, budget=None, attempts=[],
                       effective_attempt_no=None, created_at=timestamp())
            start(run)
            record = dict(run=run, result=None, output=None, mode="simulated")
            db.exec_driver_sql("INSERT INTO runs(project_id,run_id,idem,record) VALUES(?,?,?,?)",
                               (pid, run["run_id"], key, json.dumps(record)))
            return record, True

    def _get(self, db, pid, rid):
        raw = db.exec_driver_sql("SELECT record FROM runs WHERE project_id=? AND run_id=?",
                                 (pid, rid)).scalar()
        if not raw:
            raise ProjectError("REF_MISSING")
        item = json.loads(raw)
        if digest(item["run"]["request"]) != item["run"]["request_sha256"]:
            raise ProjectError("DIGEST_MISMATCH")
        return item

    def read(self, pid, rid):
        read_scope(self.ws, pid, "tasks")
        with self.ws.store.engine.connect() as db:
            return self._get(db, pid, rid)

    def _save(self, db, item):
        run = item["run"]
        validate(run, "run")
        db.exec_driver_sql("UPDATE runs SET record=? WHERE project_id=? AND run_id=?",
                           (json.dumps(item), run["project_id"], run["run_id"]))
        return item

    def retry(self, pid, rid, expected):
        with self.transaction(pid) as db:
            item = self._get(db, pid, rid)
            run = item["run"]
            if (run["status"] != "failed" or len(run["attempts"]) != expected
                    or not run["attempts"][-1]["error"]["retryable"]):
                raise ProjectError("STATE_INCONSISTENT")
            start(run)
            return self._save(db, item)

    def receive(self, pid, rid, number, receipt, *, error=None, png=None, settings=()):
        with self.transaction(pid) as db:
            item = self._get(db, pid, rid)
            run = item["run"]
            attempts = run["attempts"]
            if not 1 <= number <= len(attempts):
                raise ProjectError("REF_MISSING")
            att = attempts[number - 1]
            if any(a is not att and receipt in [a["receipt_id"], *a["late_receipt_ids"]]
                   for a in attempts):
                raise ProjectError("DUPLICATE_RECEIPT")
            if number != len(attempts) or att["status"] != "running":
                if receipt not in att["late_receipt_ids"]:
                    att["late_receipt_ids"].append(receipt)
                return self._save(db, item)
            if not receipt or not receipt.strip():
                raise ProjectError("PARAMETER_INVALID")
            if (error is None) == (png is None):
                raise ProjectError("STATE_INCONSISTENT")
            state = "failed" if error is not None else "succeeded"
            att.update(status=state, ended_at=timestamp(), receipt_id=receipt, error=error,
                       effective_settings=list(settings))
            run["status"] = state
            if error is not None:
                return self._save(db, item)
            run["effective_attempt_no"] = number
            item["output"], item["result"] = self._store_output(db, run, png)
            return self._save(db, item)

    def _store_output(self, db, run, png):
        from packages.A.R16c.archive import inspect_image
        pid, rid, n = run["project_id"], run["run_id"], run["effective_attempt_no"]
        media, size, orientation = inspect_image(png, 24000000)
        if media != "image/png":
            raise ProjectError("FORMAT_UNSUPPORTED")
        aid, now = uid("ast"), timestamp()
        output = dict(contract="asset", contract_version="1.0", project_id=pid, asset_id=aid,
                      role="output", media_type=media, filename="simulation.png",
                      sha256=sha256(png).hexdigest(), byte_length=len(png), pixel_size=size,
                      exif_orientation=orientation, created_at=now,
                      origin=dict(type="run_output", run_id=rid, attempt_no=n),
                      rights=dict(local_use="allowed", external_processing="denied",
                                  authorization_ref="local-synthetic", expires_at=None, revoked_at=None))
        result = dict(contract="result", contract_version="1.0", project_id=pid,
                      result_id=uid("res"), run_id=rid, attempt_no=n, asset_id=aid,
                      simulated=True, status="valid", quarantine_reason=None, created_at=now)
        validate(output, "asset")
        validate(result, "result")
        path = self.ws.scope(pid, "files") / aid
        with path.open("xb") as file:
            db.info["uncommitted_file"] = path
            file.write(png)
            file.flush()
            os.fsync(file.fileno())
        db.exec_driver_sql("INSERT INTO assets(project_id,asset_id,record) VALUES(?,?,?)",
                           (pid, aid, json.dumps(output)))
        return output, result
