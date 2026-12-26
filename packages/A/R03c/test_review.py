import copy
import json

import pytest

from packages.A.R03a.test_recognize import sample
from packages.A.R03b.markers import locate
from packages.A.R03c import review as r
from packages.A.R03c.__main__ import main


def example():
    raw = sample("立面")
    layer = locate(raw, single_view=True)
    events = [dict(seq=i, id=m["id"], action="接受", value=m["candidate"], reason="矩形")
              for i, m in enumerate(layer["markers"], 1)]
    return raw, layer, dict(schema=r.SCHEMA, layer=r._digest(layer),
                            image=layer["image"], events=events)


def test_keep_software_and_human_history():
    raw, layer, receipt = example()
    events = receipt["events"]
    events[1].update(action="驳回", value=None, reason="家具")
    events.append(dict(seq=11, id=events[0]["id"], action="改写", value="墙", reason="实体"))
    original = copy.deepcopy((layer, receipt))
    out = r.review(raw, layer, receipt, single_view=True)
    assert (layer, receipt) == original
    assert out["adjudicated"] is False and out["event_count"] == 11
    assert out["items"][0]["original"]["candidate"] == "开口"
    assert out["items"][0]["final"]["value"] == "墙"
    assert out["items"][1]["final"]["value"] is None
    assert out["items"][2]["final"]["value"] == "开口"
    events[0]["reason"] = "更改输入"
    assert out["items"][0]["history"][0]["reason"] == "矩形"
    assert [v["seq"] for v in out["items"][0]["history"]] == [1, 11]


@pytest.mark.parametrize("update", [
    {"seq": True}, {"seq": 2}, {"id": "alien"}, {"id": []}, {"action": "自动通过"},
    {"action": "改写"}, {"action": "驳回"}, {"value": None}, {"value": "墙"},
    {"action": "改写", "value": "天空"}, {"action": "改写", "value": []},
    {"reason": " "}, {"reason": "x"*241}, {"reason": "\0"}, {"reason": "\u202eab"},
    {"reason": 4}, {"reason": "x\ny"}, {"extra": "unknown"},
])
def test_invalid_event(update):
    raw, layer, receipt = example()
    receipt["events"][0].update(update)
    with pytest.raises(ValueError):
        r.review(raw, layer, receipt, single_view=True)


@pytest.mark.parametrize("field", ["layer", "schema", "image", "events", "extra"])
def test_invalid_header(field):
    raw, layer, receipt = example()
    receipt[field] = "incorrect"
    with pytest.raises(ValueError):
        r.review(raw, layer, receipt, single_view=True)


def test_source_and_coverage():
    raw, layer, receipt = example()
    with pytest.raises(ValueError):
        r.review(raw, layer, receipt)
    with pytest.raises(ValueError):
        r.review(sample("平面"), layer, receipt, single_view=True)
    with pytest.raises(ValueError):
        r.review(raw, layer, dict(receipt, events=receipt["events"][:-1]), single_view=True)
    with pytest.raises(ValueError):
        r.review(raw, layer, dict(receipt, events=receipt["events"]*52), single_view=True)
    layer["markers"][0]["box"][0] += 1
    with pytest.raises(ValueError):
        r.review(raw, layer, receipt, single_view=True)


def test_abstention():
    raw = sample("轴测")
    with pytest.raises(ValueError):
        r.page(raw, locate(raw, single_view=True), single_view=True)


def test_cli(tmp_path, capsys):
    raw, layer, receipt = example()
    source, marks, page, record, out = [tmp_path/name for name in
                                       ("private.png", "layer.json", "page.html", "raw.json", "result.json")]
    source.write_bytes(raw)
    marks.write_text(json.dumps(layer), encoding="utf-8")
    record.write_text(json.dumps(receipt), encoding="utf-8")
    common = ["--single-view", str(source), str(marks)]
    assert main(common+[str(page)]) == 0
    body = page.read_text(encoding="utf-8")
    assert "private.png" not in body and "/*RECORD*/" not in body
    assert "default-src 'none'" in body and "data:image/png" in body
    assert main(common+[str(page)]) == 2
    assert main(common+[str(out), "--receipt", str(record)]) == 0
    assert json.loads(out.read_bytes()) == r.review(raw, layer, receipt, single_view=True)
    assert source.read_bytes() == raw
    assert source.name not in capsys.readouterr().err


@pytest.mark.parametrize("bad", [b'{"id":1,"id":2}', b"x"*(2**20+1), b"\xff", b"["*5000])
def test_cli_bad_input(bad, tmp_path):
    path = tmp_path/"a.png"
    path.write_bytes(sample("平面"))
    layer = tmp_path/"a.json"
    layer.write_bytes(bad)
    out = tmp_path/"a.html"
    assert main(["--single-view", str(path), str(layer), str(out)]) == 2
    assert not out.exists()


def test_interrupted_file_is_not_published(tmp_path, monkeypatch):
    import os
    raw, layer, _ = example()
    path, marks, out = tmp_path / "a.png", tmp_path / "m.json", tmp_path / "r.html"
    path.write_bytes(raw)
    marks.write_text(json.dumps(layer), encoding="utf-8")

    def fail(_):
        raise OSError("disk full")

    monkeypatch.setattr(os, "fsync", fail)
    assert main(["--single-view", str(path), str(marks), str(out)]) == 2
    assert not out.exists() and set(tmp_path.iterdir()) == {path, marks}


def test_unicode_unassigned_not_a_control_code():
    raw, layer, receipt = example()
    receipt["events"][0]["reason"] = "屋顶\u0378"
    assert r.review(raw, layer, receipt, single_view=True)["event_count"] == 10
