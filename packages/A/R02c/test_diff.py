from copy import deepcopy
import json
from pathlib import Path
import pytest

from packages.A.R02b.compiler import compile_brief, replay
from packages.A.R02c.diff import InvalidSnapshot, compare


ROOT = Path(__file__).resolve().parents[3]
DATA = json.loads((ROOT / "contracts/v1/examples/valid.json").read_text("utf8"))["records"]
CAP = next(x for x in DATA if x["contract"] == "capability")
BRIEF = dict(DATA[18], camera=dict(mode="explicit", azimuth=0, elevation=0, focal35=35), source_view_id=None)
OLD = compile_brief(BRIEF, CAP)


def edit(**kwargs):
    return compile_brief(dict(BRIEF, version=2, **kwargs), CAP)


def test_material_only():
    new = edit(materials=[dict(part="外墙", finish="清水混凝土")])
    report = compare(OLD, new)
    assert report["fields"] == [{"path": "/materials/0/finish", "before": "浅灰砖", "after": "清水混凝土"}]
    assert report["text"] == [{"segment": "materials", "language": "zh", "before": "外墙浅灰砖",
                               "after": "外墙清水混凝土", "paths": ["/materials/0/finish"]}]
    assert report["prompt_changed"]
    assert replay(OLD, CAP)["positive"].split("。")[4] == "外墙浅灰砖"


def test_unit_only():
    report = compare(OLD, edit(height=dict(value=6000, unit="mm")))
    assert [f["path"] for f in report["fields"]] == ["/height/unit", "/height/value"]
    assert not report["text"] and not report["prompt_changed"]


def test_ordered_lists():
    report = compare(OLD, edit(preserve=["屋顶轮廓", "门窗位置"]))
    assert report["text"][0]["paths"] == ["/preserve/0", "/preserve/1"]


def test_add_and_remove():
    before = deepcopy(OLD)
    new = edit(height=None, preserve=[], avoid="招牌")
    assert [x["segment"] for x in compare(before, new)["text"]] == ["preserve", "height", "avoid"]
    assert compare(new, before)["fields"][0]["after"] is None
    assert OLD == before


def test_only_version():
    report = compare(OLD, edit())
    assert not report["fields"] and not report["text"]
    assert report["versions"][0] != report["versions"][1]


def test_cross_project():
    with pytest.raises(InvalidSnapshot, match="跨项目"):
        compare(OLD, edit(project_id="prj_house0002"))


@pytest.mark.parametrize("field", ["versions", "snapshot_sha256", "segments", "prompt", "brief"])
def test_missing(field):
    bad = deepcopy(OLD)
    del bad[field]
    with pytest.raises(InvalidSnapshot):
        compare(OLD, bad)


def test_drift():
    bad = deepcopy(OLD)
    bad["segments"][4]["zh"] = "外墙红砖"
    with pytest.raises(InvalidSnapshot, match="摘要"):
        compare(OLD, bad)
