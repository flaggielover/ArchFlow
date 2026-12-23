from copy import deepcopy
import json
import pytest

from packages.A.R02b.compiler import SCHEMA_DIR, InvalidBrief, compile_brief, replay, digest, check_lengths


RECORDS = json.loads((SCHEMA_DIR.parent / "examples/valid.json").read_text("utf8"))["records"]
CAP, LIVE = [r for r in RECORDS if r["contract"] == "capability"][:2]
SOURCE = next(r for r in RECORDS if r["contract"] == "source_view")
EXPECTED = ("两层庭院住宅。南侧临街。透视，透视投影。方位 0°，仰角 0°，等效焦距 35 mm。"
            "外墙浅灰砖。漫射光。阴天。建筑写实。保留门窗位置、屋顶轮廓。高度 6000 mm。")


@pytest.fixture()
def b():
    row = deepcopy(RECORDS[18])
    row.update(source_view_id=None, camera=dict(mode="explicit", azimuth=0, elevation=0, focal35=35))
    return row


def test_vector(b):
    s = compile_brief(b, CAP)
    assert s["prompt"]["positive"].encode() == EXPECTED.encode()
    assert replay(s, CAP) == s["prompt"]
    assert compile_brief(dict(reversed(b.items())), CAP) == s
    b["materials"][0]["finish"] = "清水混凝土"
    assert s["brief"]["materials"][0]["finish"] == "浅灰砖"
    assert compile_brief(b, CAP)["segments"][4]["zh"] == "外墙清水混凝土"


@pytest.mark.parametrize("key,value", [("subject", " "), ("view", None), ("projection", "unknown"),
                                        ("preserve", None), ("height", {"value": 0, "unit": "m"}),
                                        ("height", {"unit": "cm", "value": 2}), ("site", "  "),
                                        ("created_at", "2026-02-30T08:00:00Z")])
def test_bad(b, key, value):
    with pytest.raises(InvalidBrief, match=key):
        compile_brief({**b, key: value}, CAP)


def test_missing(b):
    del b["view"]
    with pytest.raises(InvalidBrief, match="请选择平面、立面、剖面、轴测或透视"):
        compile_brief(b, CAP)


def test_conflict(b):
    with pytest.raises(InvalidBrief) as err:
        compile_brief(dict(b, view="plan"), CAP)
    assert set(err.value.problems) == {"/view", "/projection", "/camera/elevation", "/camera/focal35"}


@pytest.mark.parametrize("view,el,az", [("plan", -90, None), ("axon", -30, 15),
                                        ("section", 0, 90), ("elevation", 0, 0)])
def test_ortho(b, view, el, az):
    b.update(view=view, projection="orthographic")
    b["camera"].update(azimuth=az, elevation=el, focal35=None)
    assert "焦距" not in compile_brief(b, CAP)["prompt"]["positive"]


@pytest.mark.parametrize("focal", [0, None, -1, False, float("nan"), float("inf")])
def test_lens(b, focal):
    b["camera"]["focal35"] = focal
    with pytest.raises(InvalidBrief, match="focal35"):
        compile_brief(b, CAP)


def test_source():
    b = RECORDS[18]
    sha = SOURCE["verification"]["registered_sha256"]
    s = compile_brief(b, CAP, source=SOURCE, asset_sha256=sha)
    assert "沿用原相机" in s["prompt"]["positive"]
    assert b["source_view_id"] not in s["prompt"]["positive"]
    for src in (None, dict(SOURCE, project_id="prj_house0002"), dict(SOURCE, projection="unknown"),
                dict(SOURCE, camera=None), dict(SOURCE, source_view_id="viw_viewtwo0001")):
        with pytest.raises(InvalidBrief):
            compile_brief(b, CAP, source=src, asset_sha256=sha)
    with pytest.raises(InvalidBrief):
        compile_brief(b, CAP, source=SOURCE, asset_sha256="0"*64)


def test_text(b):
    b.update(subject=" cafe\u0301 ", preserve=[], height={"value": 6000, "unit": "mm"}, avoid="水印")
    prompt = compile_brief(b, CAP)["prompt"]
    assert prompt["positive"].startswith("café。")
    assert "高度 6000 mm。" in prompt["positive"]
    assert "保留" not in prompt["positive"] and prompt["negative"] == "水印"
    with pytest.raises(InvalidBrief, match="avoid"):
        compile_brief(b, dict(CAP, fields=CAP["fields"][:2]))
    b["materials"].append({"part": " 外墙", "finish": "白"})
    with pytest.raises(InvalidBrief, match="materials"):
        compile_brief(b, CAP)


def test_version(b):
    s = compile_brief(b, CAP)
    with pytest.raises(InvalidBrief, match="capability"):
        replay(s, None)
    s["versions"]["compiler"]["version"] = "2"
    with pytest.raises(InvalidBrief, match="compiler"):
        replay(s, CAP)


def test_translation(b):
    rows = compile_brief(b, CAP)["segments"]
    en = ["Two-storey courtyard house.", "Street to the south.", "Perspective view and projection.",
          "Azimuth 0 degrees, elevation 0 degrees, 35 mm equivalent lens.", "Light grey brick exterior walls.",
          "Diffuse light.", "Overcast.", "Architectural realism.", "Keep openings and roof outline.", "Height 6000 mm."]
    tr = dict(approved=True, zh_digest=digest(rows), version="en-1",
              segments=dict(zip([r["key"] for r in rows], en, strict=True)))
    s = compile_brief(b, CAP, translation=tr)
    assert replay(s, CAP, translation=tr)["positive"] == " ".join(en)
    assert s["prompt"]["review_text"] == EXPECTED
    with pytest.raises(InvalidBrief, match="translation"):
        compile_brief(dict(b, site="北侧"), CAP, translation=tr)


def test_counters(b):
    prompt = compile_brief(dict(b, avoid="水印"), LIVE)["prompt"]
    assert prompt["token_checks"] == []
    with pytest.raises(InvalidBrief, match="缺少分词器"):
        check_lengths(prompt, LIVE, {})

    def fixture(text, **options):
        assert options == dict(add_special_tokens=True, padding=False, truncation=False)
        return [0] * (78 if text == "水印" else 77)

    counters = {(s["tokenizer"], s["revision"]): fixture for s in LIVE["tokenizers"]}
    with pytest.raises(InvalidBrief, match="negative.*78.*77"):
        check_lengths(prompt, LIVE, counters)
    assert len(check_lengths(dict(prompt, negative=None), LIVE, counters)) == 2
