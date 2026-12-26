"""四条自造的双来源、双投影链路，仅用于测试。"""
import importlib.util

import pytest

from packages.A.R16b.projects import Projects, ProjectError, timestamp
from packages.A.R16g.test_templates import FIELDS
from packages.B.R04a import fixtures as fx
from packages.B.R04a.test_r04a import description as rh, SIZE as RHS
from packages.B.R04b.test_r04b import description as su, SIZE as SUS
from packages.A.R04c import workflow as w


def project(root):
    store = Projects(root)
    store.migrate(extensions=w.MIGRATIONS)
    ws = store.for_owner("local")
    return w.Workflow(ws), ws.create("校样")["project_id"]


def stage(flow, pid, case):
    rhino = case.startswith("RH")
    size = RHS if rhino else SUS
    points = fx.anchors(case)
    raw = fx.png(fx.drawing(size, [a["source"] for a in points]))
    host = "rhino" if rhino else "sketchup"
    meta = rh(case) if rhino else su(case)
    if rhino:
        meta["variant_id"] = None
    meta["view_type"] = "perspective" if case.endswith("-P") else "axon"
    orig = flow.archive.add(pid, raw, "original.png", "自造图", "local-only", "2036-12-31T00:00:00Z")
    return orig, host, meta, fx.registered(raw), points


def ready(flow, pid, case):
    orig, host, meta, reg, points = stage(flow, pid, case)
    view = flow.archive.register(pid, orig["asset_id"], host, meta, reg, points)
    fields = dict(FIELDS, view=view["view_type"], projection=view["projection"])
    brief = flow.templates.save(pid, fields)["brief"]
    key = flow.configure(pid, brief["design_brief_id"], 1, view["source_view_id"], 42)
    return view, brief, key


def check_if(flow, pid, brief, view, item):
    spec = importlib.util.spec_from_file_location("check_if", fx.CONTRACTS / "check.py")
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    rows = [flow.archive.ws.open(pid), *flow.archive.list(pid), view, brief, w.capability(),
            item["run"], item["result"]]
    return check.validate(rows, timestamp())


@pytest.mark.parametrize("case", ["RH-P", "RH-O", "SU-P", "SU-O"])
def test_both_hosts(tmp_path, case):
    flow, pid = project(tmp_path)
    view, brief, key = ready(flow, pid, case)
    rec, created = flow.submit(pid, key, "one")
    assert created and rec["mode"] == "simulated"
    rid = rec["run"]["run_id"]
    result = flow.execute(pid, key, rid, 1)
    assert result["run"]["status"] == "succeeded" and result["result"]["simulated"]
    assert result["output"]["rights"]["expires_at"] == "2036-12-31T00:00:00Z"
    assert not check_if(flow, pid, brief, view, result)
    again = w.Workflow(Projects(tmp_path).for_owner("local"))
    assert again.submit(pid, key, "one") == (result, False)
    assert again.configs.load(pid, key)["request"] == result["run"]["request"]
    assert again.archive.read(pid, result["output"]["asset_id"])[1].startswith(b"\x89PNG")


@pytest.mark.parametrize("change", ["missing", "wrong", "host", "view", "variant", "timing"])
def test_registration_preconditions(tmp_path, change):
    flow, pid = project(tmp_path)
    orig, host, meta, reg, points = stage(flow, pid, "RH-P")
    if change == "missing":
        reg = None
    if change == "wrong":
        reg["sha256"] = "f"*64
    if change == "host":
        host = "unrecognized"
    if change == "view":
        meta["view_type"] = None
    if change == "variant":
        meta["variant_id"] = "var_house0v1"
    if change == "timing":
        reg["registered_at"] = "2099-01-01T00:00:00Z"
    with pytest.raises(ProjectError):
        flow.archive.register(pid, orig["asset_id"], host, meta, reg, points)
    assert flow.archive.list(pid) == [orig]


@pytest.mark.parametrize("at", ["submit", "execute", "retry", "output"])
def test_revocation(tmp_path, at, monkeypatch):
    flow, pid = project(tmp_path)
    view, brief, key = ready(flow, pid, "SU-P")
    if at != "submit":
        rec, _ = flow.submit(pid, key, "one")
        rid = rec["run"]["run_id"]
    if at == "retry":
        monkeypatch.setattr(w, "simulate", lambda *_: b"corrupt")
        assert flow.execute(pid, key, rid, 1)["run"]["status"] == "failed"
    if at == "output":
        output = flow.execute(pid, key, rid, 1)["output"]
    flow.archive.revoke(pid, view["asset_id"])
    with pytest.raises(ProjectError, match="AUTH_DENIED"):
        flow.archive.read(pid, view["normalization"]["asset_id"])
    with pytest.raises(ProjectError, match="AUTH_DENIED"):
        if at == "submit":
            flow.submit(pid, key, "one")
        elif at == "retry":
            flow.retry(pid, key, rid, 1)
        elif at == "execute":
            flow.execute(pid, key, rid, 1)
        else:
            flow.archive.read(pid, output["asset_id"])


def test_retry_and_stale_receipt(tmp_path, monkeypatch):
    flow, pid = project(tmp_path)
    view, brief, key = ready(flow, pid, "RH-O")
    rec, _ = flow.submit(pid, key, "once")
    rid = rec["run"]["run_id"]
    with monkeypatch.context() as patch:
        patch.setattr(w, "simulate", lambda *_: b"invalid")
        failed = flow.execute(pid, key, rid, 1)
    assert failed["run"]["attempts"][0]["error"]["code"] == "ASSET_CORRUPT"
    assert failed["output"] is None
    flow.retry(pid, key, rid, 1)
    with pytest.raises(ProjectError):
        flow.execute(pid, key, rid, 1)
    good = flow.execute(pid, key, rid, 2)
    assert good["run"]["effective_attempt_no"] == 2
    late = flow._bound(pid, key).receive(pid, rid, 1, "late", png=b"bad")
    assert late["result"] == good["result"] and late["output"] == good["output"]
    assert not check_if(flow, pid, brief, view, late)


def test_cross_project_stale_key_and_changed_bytes(tmp_path):
    flow, pid = project(tmp_path)
    view, brief, key = ready(flow, pid, "RH-P")
    other = flow.archive.ws.create("其他")["project_id"]
    with pytest.raises(ProjectError):
        flow.submit(other, key, "one")
    with pytest.raises(ProjectError):
        flow.archive.view(other, view["source_view_id"])
    rec, _ = flow.submit(pid, key, "one")
    key2 = flow.configure(pid, brief["design_brief_id"], 1, view["source_view_id"], 0)
    with pytest.raises(ProjectError, match="IDEMPOTENCY_CONFLICT"):
        flow.submit(pid, key2, "one")
    with pytest.raises(ProjectError, match="SOURCE_MISMATCH"):
        flow.execute(pid, key2, rec["run"]["run_id"], 1)
    target = flow.archive.ws.scope(pid, "files") / view["normalization"]["asset_id"]
    target.write_bytes(b"broken")
    with pytest.raises(ProjectError, match="DIGEST_MISMATCH"):
        flow.submit(pid, key, "two")


def test_transaction_rolls_back(tmp_path):
    from sqlalchemy.exc import IntegrityError
    flow, pid = project(tmp_path)
    orig, host, meta, reg, anchors = stage(flow, pid, "SU-O")
    with flow.archive.ws.store.engine.begin() as db:
        db.exec_driver_sql("CREATE TRIGGER fail BEFORE INSERT ON source_views "
                           "BEGIN SELECT RAISE(ABORT, 'test'); END")
    with pytest.raises(IntegrityError):
        flow.archive.register(pid, orig["asset_id"], host, meta, reg, anchors)
    assert flow.archive.list(pid) == [orig]
    folder = flow.archive.ws.scope(pid, "files")
    assert [p.name for p in folder.iterdir()] == [orig["asset_id"]]


@pytest.mark.parametrize("case,stage,code", [
    ("oom", "inference", "OUT_OF_MEMORY"),
    ("oversize", "inference", "TRANSFORM_INVALID"),
    ("input", "load", "DIGEST_MISMATCH"),
    ("write", "store", "STORAGE_FAILED"),
    ("revoke", "store", "AUTH_DENIED"),
    ("interrupt", "inference", "INTERRUPTED"),
])
def test_failure_settles_bound_attempt(tmp_path, monkeypatch, case, stage, code):
    flow, pid = project(tmp_path)
    view, brief, key = ready(flow, pid, "RH-O")
    rec, _ = flow.submit(pid, key, "j")
    rid = rec["run"]["run_id"]
    directory = flow.archive.ws.scope(pid, "files")
    before = set(directory.iterdir())
    original = w.simulate

    def compute(data, request):
        if case == "revoke":
            flow.archive.revoke(pid, view["asset_id"])
        elif case == "oom":
            raise MemoryError()
        elif case == "oversize":
            raise w.Image.DecompressionBombError()
        elif case == "interrupt":
            raise RuntimeError("private error")
        return original(data, request)

    def disk_error(*args):
        raise OSError("private path")

    with monkeypatch.context() as patch:
        patch.setattr(w, "simulate", compute)
        if case == "write":
            patch.setattr("packages.A.R16e.jobs.os.fsync", disk_error)
        if case == "input":
            (directory / view["normalization"]["asset_id"]).write_bytes(b"damaged")
        if case in ("input", "revoke"):
            with pytest.raises(ProjectError, match=code):
                flow.execute(pid, key, rid, 1)
        else:
            flow.execute(pid, key, rid, 1)
    record = w.Jobs(flow.archive.ws).read(pid, rid)
    assert record["run"]["status"] == "failed"
    assert record["output"] is record["result"] is None
    assert before == set(directory.iterdir())
    att = record["run"]["attempts"][0]
    assert att["status"] == "failed" and att["ended_at"]
    assert (att["error"]["stage"], att["error"]["code"]) == (stage, code)
    assert "private" not in att["error"]["message"]
    if case in ("input", "revoke"):
        with pytest.raises(ProjectError):
            flow.retry(pid, key, rid, 1)
    else:
        flow.retry(pid, key, rid, 1)
        assert not check_if(flow, pid, brief, view, flow.execute(pid, key, rid, 2))


def test_empty_key_and_stale_view(tmp_path):
    flow, pid = project(tmp_path)
    view, _, key = ready(flow, pid, "SU-O")
    for blank in (" ", None, "\t", "　"):
        with pytest.raises(ProjectError, match="PARAMETER_INVALID"):
            flow.submit(pid, key, blank)
    assert not w.Jobs(flow.archive.ws).list(pid)
    rec, _ = flow.submit(pid, key, "one")
    output = flow.execute(pid, key, rec["run"]["run_id"], 1)["output"]
    with flow.archive.ws.store.engine.begin() as db:
        db.exec_driver_sql("UPDATE source_views SET record='{}' WHERE view_id=?",
                           (view["source_view_id"],))
    with pytest.raises(ProjectError, match="DIGEST_MISMATCH"):
        flow.archive.read(pid, output["asset_id"])
