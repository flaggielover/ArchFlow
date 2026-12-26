from hashlib import sha256
from io import BytesIO
import json

import numpy as np
from PIL import Image, ImageDraw, ImageOps
import pytest

from packages.A.R03a.test_recognize import sample, encode
from packages.A.R03b import markers as m
from packages.A.R03b.__main__ import main


@pytest.mark.parametrize("view,kind,count", [("平面", "空间", 12), ("平面", "墙", 9), ("立面", "开口", 10)])
def test_grounding(view, kind, count):
    raw = sample(view)
    doc = m.locate(raw, single_view=True)
    assert doc["view"] == view and doc["image"] == sha256(raw).hexdigest()
    assert doc["reviewed"] is False and doc["abstention"] is None
    assert len({k["id"] for k in doc["markers"]}) == len(doc["markers"])
    selected = [k for k in doc["markers"] if k["candidate"] == kind]
    assert len(selected) == count
    img = np.asarray(Image.open(BytesIO(raw)).convert("L"))
    out = Image.open(BytesIO(m.overlay(raw, doc, single_view=True)))
    assert out.size == (doc["width"], doc["height"]) == (480, 360)
    assert out.getpixel((0, 0))[3] == 0
    for mark in selected:
        assert mark["basis"] and mark["reviewed"] is False
        x, y, r, b = mark["box"]
        assert 0 <= x < r <= 480 and 0 <= y < b <= 360
        assert out.getpixel((r-1, b-1))[3] == 255
        patch = img[y:b, x:r]
        if kind == "墙":
            assert patch.max() == 0 and patch.size == mark["supporting_pixels"]
        else:
            assert patch[1:-1, 1:-1].min() == 255
            assert (patch[1:-1, [0, -1]] == 0).all() and (patch[[0, -1], 1:-1] == 0).all()
            assert (r-x-2)*(b-y-2) == mark["supporting_pixels"]


@pytest.mark.parametrize("view", ["空白", "空架", "轴测", "剖面"])
def test_no_hallucinated_geometry(view):
    raw = sample(view)
    doc = m.locate(raw, single_view=True)
    assert not doc["markers"] and doc["abstention"]
    assert Image.open(BytesIO(m.overlay(raw, doc, single_view=True))).getbbox() is None


@pytest.mark.parametrize("flag", [False, None, 1, "true"])
def test_confirmation_required(flag):
    layer = m.locate(sample("立面"), single_view=flag)
    assert layer["abstention"] and not layer["markers"]


def test_gap_not_bridged():
    im = Image.open(BytesIO(sample("立面")))
    ImageDraw.Draw(im).rectangle((63, 90, 74, 102), fill="white")
    doc = m.locate(encode(im), single_view=True)
    assert len(doc["markers"]) == 9
    assert not any(x < 70 < r and y < 120 < b for x, y, r, b in (m["box"] for m in doc["markers"]))


def test_large_offset_uses_original_coordinates():
    raw = sample("立面")
    im = ImageOps.expand(Image.open(BytesIO(raw)), (175, 90, 61, 152), fill="white")
    a = m.locate(raw, single_view=True)
    b = m.locate(encode(im), single_view=True)
    assert len(a["markers"]) == len(b["markers"]) == 10
    for first, second in zip(a["markers"], b["markers"]):
        assert first["id"] != second["id"]
        assert second["box"] == [v+d for v, d in zip(first["box"], [175, 90]*2)]


@pytest.mark.parametrize("field,value", [("id", ""), ("candidate", "墙"), ("box", [-1, 1, 3, 4]),
                                          ("supporting_pixels", True), ("reviewed", 0)])
def test_replay_rejects_edits(field, value):
    raw = sample("立面")
    layer = m.locate(raw, single_view=True)
    layer["markers"][0][field] = value
    with pytest.raises(ValueError):
        m.overlay(raw, layer, single_view=True)


def test_replay_rejects_wrong_source_and_missing_confirmation():
    raw = sample("立面")
    layer = m.locate(raw, single_view=True)
    with pytest.raises(ValueError):
        m.validate(raw, layer)
    with pytest.raises(ValueError):
        m.validate(sample("平面"), layer, single_view=True)
    assert m.validate(raw, json.loads(json.dumps(layer)), single_view=True) == layer
    layer["markers"].pop()
    with pytest.raises(ValueError):
        m.validate(raw, layer, single_view=True)


def test_cli_no_overwrite_or_path_disclosure(tmp_path, capsys):
    path, out = tmp_path / "private.png", tmp_path / "out"
    path.write_bytes(sample("立面"))
    args = ["--single-view", str(path), str(out)]
    assert main(args) == 0
    payload = (out / "markers.json").read_bytes()
    assert b"private.png" not in payload
    layer = json.loads(payload)
    assert (out / "overlay.png").read_bytes() == m.overlay(path.read_bytes(), layer, single_view=True)
    assert main(args) == 2
    assert (out / "markers.json").read_bytes() == payload and path.read_bytes() == sample("立面")
    assert main([str(path), str(tmp_path / "empty")]) == 0
    assert not json.loads((tmp_path / "empty/markers.json").read_bytes())["markers"]
    path.write_bytes(b"invalid")
    assert main([str(path), str(tmp_path / "bad")]) == 2
    assert not (tmp_path / "bad").exists()
    captured = capsys.readouterr()
    assert path.name not in captured.out + captured.err


def test_dense_candidates_reject_whole_layer():
    im = Image.new("L", (600, 600), 255)
    pen = ImageDraw.Draw(im)
    for x in range(10, 560, 40):
        for y in range(10, 560, 40):
            pen.rectangle((x, y, x+25, y+25), outline=0, width=2)
    items, reason = m._geometry(np.asarray(im), "立面")
    assert items == [] and "过多" in reason


def test_scattered_noise_is_not_a_building():
    gray = np.full((900, 900), 255, dtype=np.uint8)
    gray[::2, ::2] = 0
    items, reason = m._geometry(gray, "平面")
    assert items == [] and "碎线" in reason


def test_section_with_visible_inset_instead_of_open_bays():
    im = Image.open(BytesIO(sample("剖面")))
    ImageDraw.Draw(im).rectangle((120, 105, 155, 143), outline="black", width=3)
    items, reason = m._geometry(np.asarray(im.convert("L")), "剖面")
    assert reason is None and len(items) == 1
    assert items[0][:2] == ("开口", (122, 107, 154, 142))


@pytest.mark.parametrize("kind", ["平面", "立面", "剖面"])
@pytest.mark.parametrize("pad", [(560, 7, 530, 9), (1200, 610, 100, 900), (6, 400, 7, 90)])
def test_asymmetric_margins_preserve_all_evidence(kind, pad):
    raw = sample(kind)
    first = m.locate(raw, single_view=True)
    other = ImageOps.expand(Image.open(BytesIO(raw)), pad, fill="white")
    second = m.locate(encode(other), single_view=True)
    assert first["view"] == second["view"] == kind
    assert first["abstention"] == second["abstention"]
    assert len(first["markers"]) == len(second["markers"])
    for before, after in zip(first["markers"], second["markers"]):
        assert before["candidate"] == after["candidate"]
        assert before["supporting_pixels"] == after["supporting_pixels"]
        assert [v+d for v, d in zip(before["box"], list(pad[:2])*2)] == after["box"]


def test_wall_corners_and_door_gap():
    im = Image.open(BytesIO(sample("平面")))
    ImageDraw.Draw(im).rectangle((81, 20, 105, 30), fill="white")
    items, _ = m._geometry(np.asarray(im.convert("L")), "平面")
    walls = [box for kind, box, _, _ in items if kind == "墙"]
    assert not any(x <= 90 < r and y <= 25 < b for x, y, r, b in walls)
    assert any(x == 106 and y <= 25 < b for x, y, r, b in walls)


def test_interrupted_write_does_not_publish_a_partial_directory(tmp_path, monkeypatch):
    path = tmp_path / "original.png"
    path.write_bytes(sample("平面"))
    out = tmp_path / "publish"

    def fail(*args, **kwargs):
        raise OSError("interrupted")

    monkeypatch.setattr(json, "dump", fail)
    assert main(["--single-view", str(path), str(out)]) == 2
    assert list(tmp_path.iterdir()) == [path]
    assert path.read_bytes() == sample("平面")


@pytest.mark.parametrize("floors", [3, 4])
@pytest.mark.parametrize("gap", range(1, 17))
@pytest.mark.parametrize("internal_only", [False, True])
def test_broken_floor_lines_cannot_create_openings(floors, gap, internal_only):
    im = Image.new("L", (800, floors*80+60), 255)
    pen = ImageDraw.Draw(im)
    for x in range(40, 761, 90):
        pen.line((x, 30, x, 30+floors*80), fill=0, width=3)
    for k in range(floors+1):
        y = 30 + k*80
        pen.line((40, y, 760, y), fill=0, width=3)
        if not internal_only or 0 < k < floors:
            start = 400-gap//2
            pen.rectangle((start, y-1, start+gap-1, y+1), fill=255)
    items, reason = m._geometry(np.asarray(im), "剖面", (38, 28, 725, 80*floors+5))
    assert not items and reason


@pytest.mark.parametrize("floors", [3, 4])
@pytest.mark.parametrize("cuts", [4, 5, 6, 7, 8])
@pytest.mark.parametrize("width", [1, 3, 6, 12])
def test_fragmented_slab_without_drawing_new_pixels(floors, cuts, width):
    im = Image.new("L", (840, 80*floors + 40), 255)
    pen = ImageDraw.Draw(im)
    for x in range(20, 821, 50):
        pen.line((x, 20, x, 20+80*floors), fill=0, width=3)
    for y in range(20, 80*floors+21, 80):
        pen.line((20, y, 820, y), fill=0, width=3)
        for j in range(1, cuts+1):
            x = 20 + round(j*800/(cuts+1)) - width//2
            pen.rectangle((x, y-1, x+width-1, y+1), fill=255)
    gray = np.array(im)
    before = gray.copy()
    items, reason = m._geometry(gray, "剖面", (18, 18, 805, 80*floors+5))
    assert not items and reason
    assert np.array_equal(before, gray)


def test_middle_row_of_small_windows_does_not_span_both_edges():
    im = Image.new("L", (840, 340), 255)
    pen = ImageDraw.Draw(im)
    for y in (20, 170, 320):
        pen.line((20, y, 820, y), fill=0, width=3)
    for x in range(64, 764, 100):
        pen.rectangle((x, 55, x+99-1, 120), outline=0, width=3)
    items, _ = m._geometry(np.asarray(im), "立面", (18, 18, 805, 305))
    assert len(items) == 7 and all(item[0] == "开口" for item in items)
