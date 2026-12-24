from fastapi.testclient import TestClient

from contracts.v1 import check
from packages.A.R16b.workbench import create
from packages.A.R16g.test_templates import FIELDS


def test_integrated(tmp_path):
    client = TestClient(create(tmp_path), base_url="http://127.0.0.1")
    assert client.post("/api/projects", json={"name": "测试"},
                       headers={"origin": "https://other.invalid"}).status_code == 403
    prj = client.post("/api/projects", json={"name": "自绘"}).json()
    root = "/api/projects/" + prj["project_id"]
    brief = client.post(root + "/templates", json={"fields": FIELDS}).json()["brief"]
    bid = brief["design_brief_id"]
    caps = client.get(root + "/work").json()["capabilities"]
    records = [prj, brief, *caps]
    for c in caps:
        cid = c["capability_id"]
        data = dict(key=cid, capability_id=cid, brief_id=bid, version=1, options={"width": 512})
        invalid = client.post(root + "/jobs", json=dict(data, options={"width": 2000}))
        assert invalid.status_code == 422
        item = client.post(root + "/jobs", json=dict(data, demonstrate_timeout=True)).json()
        assert client.post(root + "/jobs", json=data).json() == item
        rid = item["run"]["run_id"]
        assert item["run"]["status"] == "failed"
        item = client.post(root + "/jobs/" + rid + "/retry", json={"expected": 1}).json()
        assert item["run"]["effective_attempt_no"] == 2
        records.extend([item[k] for k in ("run", "result", "output")])
    assert not check.validate(records), check.validate(records)
    client.post(root + "/templates", json=dict(fields=dict(FIELDS, style="卡通"),
                                                brief_id=bid, expected=1))
    client = TestClient(create(tmp_path), base_url="http://127.0.0.1")
    state = client.get(root + "/work").json()
    assert len(state["jobs"]) == len(state["templates"]) == 2
    for job in state["jobs"]:
        q = job["run"]["request"]
        replay = client.get(root + "/templates/" + bid + "/1/" + q["capability_id"]).json()
        assert replay["prompt"] == q["prompt"]
        asset = job["result"]["asset_id"]
        assert client.get(root + "/assets/" + asset + "/preview/thumb").status_code == 200
    response = client.patch(root, json={"expected": prj["updated_at"], "archive": True})
    assert response.status_code == 200
    assert client.get(root + "/work").json() == state
    assert client.post(root + "/jobs", json=data).status_code == 409
    assert client.post(root + "/templates", json={"fields": FIELDS}).status_code == 409
    url = root + "/assets/" + asset
    assert client.get(url).status_code == 200
    assert client.post(url + "/revoke").status_code == 200
    assert client.get(url + "/preview/full").status_code == 403
