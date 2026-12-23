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
