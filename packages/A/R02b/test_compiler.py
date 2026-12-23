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


@pytest.mark.parametrize("status", ["pending", "rejected"])
def test_verification(status):
    src = deepcopy(SOURCE)
    src["verification"].update(status=status, reason="待核")
    with pytest.raises(InvalidBrief, match="/source/verification/status"):
        compile_brief(RECORDS[18], CAP, source=src, asset_sha256=src["verification"]["registered_sha256"])


@pytest.mark.parametrize("field,value", [("project_id", "prj_house0002"), ("view_type", "plan"),
                                         ("projection", "orthographic"), ("camera", None)])
def test_source_paths(field, value):
    source = {**SOURCE, field: value}
    if field == "projection":
        source["camera"] = dict(SOURCE["camera"], vertical_fov_deg=None, parallel_height=3000)
    with pytest.raises(InvalidBrief, match="/source/" + field):
        compile_brief(RECORDS[18], CAP, source=source,
                      asset_sha256=SOURCE["verification"]["registered_sha256"])


def test_versions(b):
    s = compile_brief(b, CAP)
    with pytest.raises(InvalidBrief, match=digest(CAP)):
        replay(s, {**CAP, "adapter": dict(CAP["adapter"], version="0.2")})
    changed = deepcopy(s)
    changed["versions"]["compiler"]["version"] = "7.42"
    with pytest.raises(InvalidBrief, match="7.42"):
        replay(changed, CAP)
    changed = deepcopy(s)
    changed["versions"]["template"]["version"] = 914
    with pytest.raises(InvalidBrief, match="914"):
        replay(changed, CAP)
    changed = deepcopy(s)
    changed["versions"]["brief"][1] = 713
    with pytest.raises(InvalidBrief, match="713"):
        replay(changed, CAP)
    s["snapshot_sha256"] = "0" * 64
    with pytest.raises(InvalidBrief, match="快照摘要不一致"):
        replay(s, CAP)


def test_unconfirmed(b):
    rows = compile_brief(b, CAP)["segments"]
    tr = dict(approved=False, zh_digest=digest(rows), version="en-1",
              segments={r["key"]: r["key"] for r in rows})
    with pytest.raises(InvalidBrief, match="人工确认"):
        compile_brief(b, CAP, translation=tr)


def test_both_tokenizers(b):
    s = compile_brief(b, LIVE)
    with pytest.raises(InvalidBrief, match="两套"):
        check_lengths(s["prompt"], dict(LIVE, tokenizers=[]), {})

    def ids(text, **kwargs):
        return range(79 if "浅灰砖" in text else 60)

    counters = {(r["tokenizer"], r["revision"]): ids for r in LIVE["tokenizers"]}
    with pytest.raises(InvalidBrief, match="79.*77.*materials,light.*height"):
        check_lengths(s["prompt"], LIVE, counters, segments=s["segments"])


def test_long(b):
    with pytest.raises(InvalidBrief, match="4000.*site.*height"):
        compile_brief(dict(b, subject="庭" * 3999), CAP)


def test_vocabulary(b):
    from packages.A.R02b.compiler import VIEWS, PROJECTIONS, LIGHT, WEATHER
    assert digest([VIEWS, PROJECTIONS, LIGHT, WEATHER]) == "19e86346d156d013ea5d5804c4bbe159315c1bb783cc64c9bad83d503329f5ab"
    b.update(height={"value": 1.005, "unit": "m"}, light="morning", view="section", projection="orthographic")
    b["materials"] = [{"part": x, "finish": y} for x, y in (("Z", "红"), ("A", "青"))]
    b["camera"]["focal35"] = None
    text = compile_brief(b, CAP)["prompt"]["positive"]
    assert "剖面，平行投影" in text and "Z红、A青。晨光" in text and "高度 1005 mm。" in text


def test_malformed(b):
    with pytest.raises(InvalidBrief):
        replay({}, CAP)
    for bad in ("\ud800", "\u200b"):
        with pytest.raises(InvalidBrief, match="subject"):
            compile_brief(dict(b, subject=bad), CAP)
    with pytest.raises(InvalidBrief, match="/extra"):
        compile_brief(dict(b, extra=True), CAP)
    assert compile_brief(dict(b, subject=b["subject"]+"。"), CAP)["prompt"]["positive"] == EXPECTED
