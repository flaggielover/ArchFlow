from fastapi.testclient import TestClient
import pytest

from packages.A.R16b.workbench import create
from packages.A.R16b.projects import Projects
from packages.A.R16e.jobs import Jobs
from packages.A.R16f import adapters
from packages.A.R16g.test_templates import FIELDS


@pytest.fixture
def desk(tmp_path):
    client = TestClient(create(tmp_path), base_url="http://127.0.0.1")
    project = client.post("/api/projects", json={"name": "项目"}).json()
    root = "/api/projects/" + project["project_id"]
    template = client.post(root + "/templates", json={"fields": FIELDS}).json()["brief"]
    body = dict(key="work", capability_id=adapters.LINE, brief_id=template["design_brief_id"],
                version=1, options={})
    return client, root, body, project


def test_http_boundary(desk):
    client, root, body, _ = desk
    assert client.get(root, headers={"host": "other.invalid"}).status_code == 400
    assert client.post(root + "/jobs", headers={"sec-fetch-site": "cross-site"},
                       json=body).status_code == 403
    assert client.post(root + "/jobs", json=dict(body, version=2**70)).status_code == 422
    assert client.get(root + "/templates/x/" + str(2**70) + "/x").status_code == 422
    assert client.get(root + "/work").json()["jobs"] == []


def test_retry_requires_original_prompt(desk, monkeypatch):
    client, root, body, _ = desk
    failed = client.post(root + "/jobs", json=dict(body, demonstrate_timeout=True)).json()["run"]
    path = root + "/jobs/" + failed["run_id"]
    original = adapters.prepare

    def changed(*args):
        prepared = original(*args)
        prepared["prompt"]["positive"] += "已修改"
        return prepared
    monkeypatch.setattr(adapters, "prepare", changed)
    assert client.post(path + "/retry", json={"expected": 1}).json()["detail"] == "VERSION_STALE"
    assert client.post(path + "/recover", json={"expected": 1}).status_code == 409
    assert client.get(root + "/work").json()["jobs"][0]["run"] == failed


def test_recover_before_archive(desk, tmp_path):
    client, root, body, project = desk
    ledger = Jobs(Projects(tmp_path).for_owner("local"))
    prior = client.post(root + "/jobs", json=body).json()["run"]
    pending, _ = ledger.submit(project["project_id"], "lost", prior["request"])
    path = root + "/jobs/" + pending["run"]["run_id"] + "/recover"
    archive = {"archive": True, "expected": project["updated_at"]}
    assert client.patch(root, json=archive).status_code == 423
    assert client.post(path, json={"expected": 2}).status_code == 409
    assert client.post(path, json={"expected": 1}).json()["run"]["status"] == "failed"
    assert client.post(path, json={"expected": 1}).status_code == 409
    assert client.patch(root, json=archive).status_code == 200


@pytest.mark.parametrize("case", [
    "disk", "type", "invalid_image", "runtime", "attribute", "memory", "wrong_width", "wrong_height"
])
def test_failure_recorded(desk, case, monkeypatch):
    client, root, body, _ = desk

    simulate = adapters.simulate

    def fail(*args):
        if case == "disk":
            raise OSError("test")
        if case == "type":
            raise TypeError("test")
        if case == "runtime":
            raise RuntimeError("test")
        if case == "memory":
            raise MemoryError("test")
        if case == "attribute":
            raise AttributeError("test")
        if case in ("wrong_width", "wrong_height"):
            request = args[0]
            original = simulate(request)
            from io import BytesIO
            from PIL import Image
            data = BytesIO()
            Image.new("RGB", (640, 3) if case == "wrong_height" else (17, 400)).save(data, "PNG")
            return dict(original, png=data.getvalue())
        return dict(png=b"broken", settings=[])
    with monkeypatch.context() as m:
        if case == "disk":
            m.setattr(Jobs, "_store_output", fail)
        else:
            m.setattr(adapters, "simulate", fail)
        item = client.post(root + "/jobs", json=body).json()
    run = item["run"]
    assert run["status"] == "failed" and item["result"] is None
    code = "STORAGE_FAILED" if case == "disk" else "PROVIDER_REJECTED"
    assert run["attempts"][0]["error"]["code"] == code
    assert not client.get(root + "/work").json()["assets"]
    retried = client.post(root + "/jobs/" + run["run_id"] + "/retry", json={"expected": 1})
    assert retried.json()["run"]["effective_attempt_no"] == 2


def test_preset_http(desk, tmp_path):
    client, root, body, _ = desk
    body.pop("key")
    url = root + "/presets"
    response = client.post(url, json=body)
    key = response.json()["key"]
    assert client.post(url, json=body).json() == {"key": key}
    assert client.get(url).json() == [{"key": key, "label": "住宅 · v1 · line · 宽 640默认 · 种子 0默认"}]
    saved = url + "/" + key
    assert all(v["source"] == "default" for v in client.get(saved).json()["settings"])
    data = dict(body, capability_id=adapters.BLOCK, options={"quality": "high"})
    k2 = client.post(url, json=data).json()["key"]
    assert k2 != key
    labels = {p["key"]: p["label"] for p in client.get(url).json()}
    assert "质量 high" in labels[k2] and "种子" not in labels[k2]
    new = TestClient(create(tmp_path), base_url="http://127.0.0.1")
    q = new.get(url + "/" + k2).json()
    assert {"name": "quality", "value": "high", "source": "explicit"} in q["settings"]
    assert new.get(root + "/work").json()["jobs"] == []
    other = new.post("/api/projects", json={"name": "另一项目"}).json()["project_id"]
    assert new.get("/api/projects/" + other + "/presets/" + key).status_code == 409
    path = next(tmp_path.rglob(key + ".json"))
    path.write_bytes(b"{}")
    assert {"key": key, "label": "不可用"} in new.get(url).json()
    assert new.get(saved).json()["detail"] == "DIGEST_MISMATCH"
    assert new.get(url + "/" + k2).json() == q


def test_preset_limits(desk):
    client, root, body, project = desk
    body.pop("key")
    url = root + "/presets"
    for opt in [{"seed": -1}, {"width": 1025}, {"quality": "high"}, {"width": True}]:
        assert client.post(url, json=dict(body, options=opt)).status_code == 422
    assert client.post(url, json=dict(body, view_id="fake")).status_code == 422
    assert client.get(url).json() == []
    key = client.post(url, json=body).json()["key"]
    archive = {"archive": True, "expected": project["updated_at"]}
    assert client.patch(root, json=archive).status_code == 200
    assert client.post(url, json=body).status_code == 409
    assert client.get(url + "/" + key).status_code == 409
    assert client.get(url).status_code == 409


@pytest.mark.parametrize("full", [True, False])
def test_preset_io_failure(desk, monkeypatch, full):
    import errno
    from packages.A.R17a import configuration

    client, root, body, _ = desk
    body.pop("key")
    url = root + "/presets"
    key = client.post(url, json=body).json()["key"]

    def fail(*args):
        raise OSError(errno.ENOSPC if full else errno.EACCES, "private-path")

    with monkeypatch.context() as m:
        m.setattr(configuration.os, "link", fail)
        r = client.post(url, json=dict(body, options={"seed": 1}))
    assert r.status_code == (507 if full else 500)
    assert r.json() == {"detail": "PRESET_NO_SPACE" if full else "PRESET_IO_FAILED"}
    assert [p["key"] for p in client.get(url).json()] == [key]
    assert client.get(url + "/" + key).status_code == 200
    assert not client.get(root + "/work").json()["jobs"]
