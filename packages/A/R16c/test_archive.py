from io import BytesIO
from hashlib import sha256
import pytest
from PIL import Image
from fastapi.testclient import TestClient
from fastapi import FastAPI
import sqlalchemy as sa

from packages.A.R16b.projects import Projects, ProjectError
from packages.A.R16b import routes
from packages.A.R16c.archive import Archive, MIGRATIONS, install


@pytest.fixture
def vault(tmp_path):
    store = Projects(tmp_path)
    store.migrate()
    store.migrate(extensions=[MIGRATIONS])
    store.migrate(extensions=[MIGRATIONS], rollback=True, target="0001")
    store.migrate(extensions=[MIGRATIONS])
    ws = store.for_owner("local")
    return Archive(ws), ws.create("宅")["project_id"]


def picture(fmt="PNG"):
    buf = BytesIO()
    Image.new("RGB", (19, 13), "red").save(buf, fmt)
    return buf.getvalue()


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_reopen(vault, fmt):
    a, p = vault
    raw = picture(fmt)
    one, two = [a.add(p, raw, "相同图", "自绘", "LOCAL") for _ in range(2)]
    assert one["asset_id"] != two["asset_id"]
    assert two["sha256"] == sha256(raw).hexdigest()
    store = Projects(a.ws.store.root)
    store.migrate(extensions=[MIGRATIONS])
    reopened = Archive(store.for_owner("local"))
    assert reopened.read(p, one["asset_id"]) == (one, raw)
    with pytest.raises(ProjectError, match="REF_MISSING"):
        a.read(a.ws.create("另")["project_id"], one["asset_id"])
    with pytest.raises(ProjectError, match="PROJECT_NOT_FOUND"):
        Archive(store.for_owner("other")).list(p)
    with pytest.raises(RuntimeError, match="非空"):
        store.migrate(extensions=[MIGRATIONS], rollback=True, target="0001")
    a.revoke(p, one["asset_id"])
    with pytest.raises(ProjectError, match="AUTH_DENIED"):
        a.read(p, one["asset_id"])
    (a.ws.scope(p, "files") / two["asset_id"]).write_bytes(raw[::-1])
    with pytest.raises(ProjectError, match="DIGEST"):
        a.read(p, two["asset_id"])


def test_errors(vault):
    a, p = vault
    for raw, name, auth, exp, err in [
        (b"tiff", "a", "ok", None, "FORMAT_UNSUPPORTED"),
        (picture()[:25], "a", "ok", None, "IMAGE_CORRUPT"),
        (picture(), "a", "", None, "AUTH_DENIED"),
        (picture(), "a", "ok", "2020-01-01T00:00:00Z", "AUTH_DENIED"),
        (picture(), "../x", "ok", None, "INVALID_NAME")
    ]:
        with pytest.raises(ProjectError, match=err):
            a.add(p, raw, name, "自绘", auth, exp)
    with a.ws.store.engine.begin() as db:
        db.exec_driver_sql("CREATE TRIGGER fail BEFORE INSERT ON assets BEGIN "
                           "SELECT RAISE(ABORT,'fail'); END")
    with pytest.raises(sa.exc.IntegrityError):
        a.add(p, picture(), "x", "自绘", "ok")
    assert a.list(p) == [] and not list(a.ws.scope(p, "files").iterdir())


def test_web(vault):
    a, p = vault
    app = FastAPI()
    routes.install(app, a.ws.store, "local")
    install(app, a)
    client = TestClient(app)
    url = "/api/projects/" + p + "/assets"
    assert client.post(url, content=picture()).status_code == 403
    h = {"x-local-use": "allowed", "x-filename": "self.png", "x-rights-ref": "own", "x-source": "test"}
    a.limit = 2
    assert client.post(url, content=picture(), headers=h).json()["detail"] == "IMAGE_TOO_LARGE"
    a.limit = 2000
    aid = client.post(url, content=picture(), headers=h).json()["asset_id"]
    assert client.get(url + "/" + aid).content == picture()
