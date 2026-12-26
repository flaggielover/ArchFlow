from hashlib import sha256
from io import BytesIO
import json
import zlib

from PIL import Image, ImageDraw, ImageOps
import pytest

from packages.A.R03a import recognize as r


def encode(im):
    stream = BytesIO()
    im.save(stream, format="PNG")
    return stream.getvalue()


def sample(view):
    im = Image.new("RGB", (480, 360), "white")
    d = ImageDraw.Draw(im)
    if view == "平面":
        for y in (25, 110, 240, 330):
            d.line((30,y,450,y), fill="black", width=4)
        for x in range(30,451,105):
            d.line((x,25,x,330), fill="black", width=4)
    if view in ("立面", "剖面", "空架"):
        for y in (75,175,275):
            d.line((25,y,455,y), fill="black", width=4)
        for x in (25,455):
            d.line((x,75,x,275), fill="black", width=4)
        if view == "立面":
            for y in (95,195):
                for x in range(45,395,85):
                    d.rectangle((x,y,x+54,y+58), outline="black", width=3)
        if view == "剖面":
            for x in range(100,450,80):
                d.line((x,75,x,275), fill="black", width=4)
    if view == "轴测":
        for n in range(2):
            for x in (45,405):
                d.line((x,48+n*105,240,133+n*105), fill="black", width=4)
        for x,y in ((45,48),(405,48),(240,133)):
            d.line((x,y,x,y+105), fill="black", width=4)
    return encode(im)


@pytest.mark.parametrize("kind", ["平面","立面","剖面","轴测"])
def test_drawings(kind):
    raw = sample(kind)
    result = r.recognize(raw, single_view=True)
    assert result["category"] == kind, result
    assert result["id"] == sha256(raw).hexdigest()
    assert result["reason"] and result["reviewed"] is False
    assert json.loads(json.dumps(result, allow_nan=False)) == r.recognize(raw, single_view=True)


@pytest.mark.parametrize("kind", ["空白","空架"])
def test_unclear(kind):
    assert r.recognize(sample(kind), single_view=True)["category"] == "弃判"


@pytest.mark.parametrize("raw", [
    b"", "not bytes", b"not PNG", sample("平面")[:-50], encode(Image.new("RGB",(90,100))),
    encode(Image.new("RGBA",(500,500))), encode(Image.new("L",(8193,96)))])
def test_invalid(raw):
    with pytest.raises(ValueError):
        r.recognize(raw)


def test_layout():
    parts = [sample(v) for v in r.KINDS[:4]]
    doc = r.recognize_grid(parts)
    assert doc["category"] == "弃判" and len(doc["panels"]) == 4
    assert doc["id"] != r.recognize_grid(parts[::-1])["id"]
    assert [p["category"] for p in doc["panels"]] == list(r.KINDS[:4])
    with pytest.raises(ValueError):
        r.recognize_grid(parts[:3])


def test_compare_preserves_each_original_answer():
    pred = [dict(id=str(i)*64, category=kind, method="v", reason="说明") for i,kind in enumerate(["平面","剖面","弃判","立面"])]
    human = [dict(id=str(i)*64, category=kind) for i,kind in enumerate(["平面","立面","轴测","弃判"])]
    frozen = json.dumps([pred,human])
    out = r.compare(pred, human[::-1])
    assert [x["result"] for x in out] == ["一致","分歧","软件弃判","人工弃判"]
    assert json.dumps([pred,human]) == frozen
    for broken in ([], human[:-1], human+[human[0]], [dict(human[0],category="真值")]+human[1:]):
        with pytest.raises(ValueError):
            r.compare(pred, broken)


def test_cli_uses_pixels_not_path(tmp_path, capsys):
    from packages.A.R03a.__main__ import main
    raw = sample("平面")
    p = tmp_path/"private-elevation.png"
    p.write_bytes(raw)
    assert main([str(p)]) == 0
    result = capsys.readouterr()
    assert p.name not in result.out and not result.err
    assert json.loads(result.out) == r.recognize(raw)
    assert main(["--single-view", str(p)]) == 0
    assert json.loads(capsys.readouterr().out)["category"] == "平面"
    assert p.read_bytes() == raw
    p.write_bytes(b"not png")
    assert main([str(p)]) == 2
    result = capsys.readouterr()
    assert p.name not in result.err and result.out == ""


def test_cli_grid(tmp_path, capsys):
    from packages.A.R03a.__main__ import main
    paths = []
    for i, kind in enumerate(r.KINDS[:4]):
        path = tmp_path/f"{i}.png"
        path.write_bytes(sample(kind))
        paths.append(str(path))
    assert main(["--grid", *paths]) == 0
    assert json.loads(capsys.readouterr().out)["category"] == "弃判"
    with pytest.raises(SystemExit):
        main(paths)
    with pytest.raises(SystemExit):
        main(["--grid", "--single-view", *paths])


@pytest.mark.parametrize("margin", [75, 60, 40, 30, 5, 180])
@pytest.mark.parametrize("kind", ["立面", "剖面", "平面", "轴测"])
def test_white_margins(kind, margin):
    im = Image.open(BytesIO(sample(kind)))
    tight = im.crop(ImageOps.invert(im).getbbox())
    framed = ImageOps.expand(tight, (30, margin), fill="white")
    prediction = r.recognize(encode(framed), single_view=True)
    assert prediction["category"] == kind
    assert prediction["evidence"]["aspect"] == r.recognize(sample(kind))["evidence"]["aspect"]


def test_unknown_sheet_and_crop_require_confirmation():
    im = Image.new("RGB", (960, 720), "white")
    for i, kind in enumerate(r.KINDS[:4]):
        im.paste(Image.open(BytesIO(sample(kind))), (480*(i % 2), 360*(i // 2)))
    for sheet in [im, im.crop((25, 80, 300, 270))]:
        result = r.recognize(encode(sheet))
        assert result["category"] == "弃判" and not result["single_view_confirmed"]


@pytest.mark.parametrize("kind", ["高层", "走廊", "表格"])
def test_repeated_lines(kind):
    im = Image.new("L", (600, 600), 255)
    d = ImageDraw.Draw(im)
    rows = dict(高层=range(30, 571, 90), 走廊=[150, 275, 325, 450], 表格=range(30, 571, 60))[kind]
    for y in rows:
        d.line((30, y, 570, y), 0, 3)
    for x in ([30, 570] if kind == "高层" else range(30, 571, 60)):
        d.line((x, rows[0], x, rows[-1]), 0, 3)
    if kind == "高层":
        for y in rows[:-1]:
            for x in range(55, 550, 75):
                d.rectangle((x, y+20, x+40, y+65), outline=0, width=3)
    guess = r.recognize(encode(im), single_view=True)["category"]
    assert guess in dict(高层=["立面"], 走廊=["弃判", "平面"], 表格=["弃判"])[kind]


def test_valid_crc_does_not_guarantee_all_rows():
    original = encode(Image.new("L", (128, 128)))
    compressed = zlib.compress(bytes(129*64))
    block = b"IDAT" + compressed
    shortened = (original[:33] + len(compressed).to_bytes(4, "big") + block
                 + zlib.crc32(block).to_bytes(4, "big") + original[-12:])
    for raw in (shortened, original + b"suffix"):
        with pytest.raises(ValueError):
            r.recognize(raw)


def test_grid_comparison_and_missing_fields():
    page = r.recognize_grid([sample(v) for v in r.KINDS[:4]])
    page.pop("panels")
    answer = dict(id=page["id"], category="混合版面", reason="四图")
    row, = r.compare([page], [answer])
    assert row["result"] == "拼版分区" and row["method"] == r.REVISION
    assert row["reason"] == page["reason"] and row["annotation_reason"] == "四图"
    for field in ("id", "category", "method", "reason"):
        with pytest.raises(ValueError):
            r.compare([{k: v for k, v in page.items() if k != field}], [answer])
    for bad in ({}, page, dict(answer, evidence={})):
        with pytest.raises(ValueError):
            r.compare([page], [bad])
