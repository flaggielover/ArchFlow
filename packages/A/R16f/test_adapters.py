from io import BytesIO
import pytest
from PIL import Image

from packages.A.R02b.compiler import InvalidBrief, digest
from packages.A.R16f.adapters import LINE, BLOCK, prepare, profile, simulate


def make(cid, opts):
    return prepare(cid, dict(versions=dict(capability=[cid, digest(profile(cid))]),
                             brief=dict(design_brief_id="brf_test0001", version=1),
                             prompt=dict(positive="住宅", negative=None)), opts)


def test_common_request():
    a, b = [make(c, {"width": 512}) for c in (LINE, BLOCK)]
    assert a["prompt"] == b["prompt"] and a["brief"] == b["brief"]
    first, second = map(simulate, (a, b))
    assert first != second and simulate(a) == first
    for out in (first, second):
        assert Image.open(BytesIO(out["png"])).size == (512, 320)
        assert out["settings"][0]["value"] == 512


@pytest.mark.parametrize("cid,field,val", [
    (BLOCK, "seed", 1), (LINE, "quality", "low"), (LINE, "width", True),
    (LINE, "width", 9999), (BLOCK, "quality", "unknown"), (LINE, "url", "x")])
def test_fields(cid, field, val):
    with pytest.raises(InvalidBrief) as err:
        make(cid, {field: val})
    assert "/settings/" + field in err.value.problems


def test_no_live():
    with pytest.raises(InvalidBrief):
        profile("cap_live00001")


def test_explicit_and_default():
    req = make(LINE, {"width": 640})
    assert req["settings"] == [dict(name="width", value=640, source="explicit"),
                               dict(name="seed", value=0, source="default")]
    assert all(s["source"] == "default" for s in make(BLOCK, {})["settings"])
    req["settings"][1]["value"] = 8
    with pytest.raises(InvalidBrief, match="PARAMETER_INVALID"):
        simulate(req)
    with pytest.raises(InvalidBrief, match="PARAMETER_INVALID"):
        simulate(dict(make(LINE, {}), unexpected=True))


def test_stale_and_negative():
    snap = dict(versions=dict(capability=[LINE, digest(profile(LINE))]),
                brief=dict(design_brief_id="brf_test0001", version=1),
                prompt=dict(positive="住宅", negative=None))
    with pytest.raises(InvalidBrief, match="VERSION_STALE"):
        prepare(BLOCK, snap, {})
    with pytest.raises(InvalidBrief, match="VERSION_STALE"):
        prepare(LINE, dict(snap, versions=dict(capability=[LINE, "0" * 64])), {})
    snap["prompt"]["negative"] = "禁止项"
    with pytest.raises(InvalidBrief, match="FIELD_UNSUPPORTED"):
        prepare(LINE, snap, {})
