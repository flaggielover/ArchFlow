from io import BytesIO

from PIL import Image
import pytest

from packages.A.R16b.projects import Projects, ProjectError
from packages.A.R16c.archive import Archive, MIGRATIONS
from packages.A.R16d.preview import render


@pytest.mark.parametrize("orientation", range(1, 9))
def test_orientation(tmp_path, orientation):
    store = Projects(tmp_path)
    store.migrate(extensions=[MIGRATIONS])
    a = Archive(store.for_owner("local"))
    pid = a.ws.create("项目")["project_id"]
    img = Image.new("RGB", (640, 320))
    for n, xy in enumerate([(0, 0), (639, 0), (639, 319), (0, 319)]):
        img.putpixel(xy, (n + 1, 0, 0))
    exif = Image.Exif()
    exif[274] = orientation
    exif[270] = "private"
    buf = BytesIO()
    img.save(buf, "PNG", exif=exif)
    raw = buf.getvalue()
    item = a.add(pid, raw, "x.png", "自制", "local")
    aid = item["asset_id"]
    reopened = Archive(Projects(tmp_path).for_owner("local"))
    for kind, scale in [("thumb", 2), ("full", 1)]:
        row, data = render(reopened, pid, aid, kind)
        view = Image.open(BytesIO(data))
        size = (640, 320) if orientation <= 4 else (320, 640)
        assert view.size == tuple(x // scale for x in size)
        assert row == item and not view.getexif()
        if scale == 1:
            assert view.getpixel((0, 0))[0] == [1, 2, 3, 4, 1, 4, 3, 2][orientation - 1]
    assert a.read(pid, aid)[1] == raw
    a.revoke(pid, aid)
    with pytest.raises(ProjectError, match="AUTH_DENIED"):
        render(reopened, pid, aid, "thumb")


def test_retry(tmp_path, monkeypatch):
    store = Projects(tmp_path)
    store.migrate(extensions=[MIGRATIONS])
    a = Archive(store.for_owner("local"))
    p = a.ws.create("项目")["project_id"]
    buf = BytesIO()
    Image.new("RGBA", (10, 12)).save(buf, "PNG")
    aid = a.add(p, buf.getvalue(), "a", "自制", "local")["asset_id"]

    def fail(*args):
        raise OSError

    with monkeypatch.context() as patch:
        patch.setattr(Image.Image, "save", fail)
        with pytest.raises(ProjectError, match="PREVIEW_FAILED"):
            render(a, p, aid, "thumb")
    assert Image.open(BytesIO(render(a, p, aid, "thumb")[1])).mode == "RGBA"
    assert a.read(p, aid)[1] == buf.getvalue()
