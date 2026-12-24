from concurrent.futures import ThreadPoolExecutor
import pytest

from packages.A.R16b.projects import Projects, ProjectError
from packages.A.R16c.archive import MIGRATIONS as FILES
from packages.A.R16e.jobs import MIGRATIONS as RUNS
from packages.A.R16f.adapters import profile, LINE, BLOCK
from packages.A.R16g.templates import Templates, MIGRATIONS

FIELDS = dict(subject="住宅", site="南侧临街", view="perspective", projection="perspective",
              camera=dict(mode="unspecified", azimuth=None, elevation=None, focal35=None),
              materials=[dict(part="屋顶", finish="瓦")], light="diffuse", weather="overcast",
              style="建筑写实", preserve=["门窗"], height=None, avoid=None)


@pytest.fixture
def templates(tmp_path):
    db = Projects(tmp_path)
    ex = [FILES, RUNS, MIGRATIONS]
    db.migrate(extensions=ex[:2])
    db.migrate(extensions=ex)
    db.migrate(extensions=ex, rollback=True, target="0003")
    db.migrate(extensions=ex)
    db.migrate(extensions=ex)
    w = db.for_owner("local")
    return Templates(w, [profile(LINE), profile(BLOCK)]), w.create("甲")["project_id"]


def test_version(templates):
    t, p = templates
    old = t.save(p, FIELDS)
    bid = old["brief"]["design_brief_id"]
    new = t.save(p, dict(FIELDS, style="水彩"), bid, 1)
    again = Templates(Projects(t.ws.store.root).for_owner("local"), [])
    assert again.list(p) == [new, old]
    assert again.load(p, bid, 1, LINE) == old
    assert again.load(p, bid, 2, BLOCK)["prompt"] != old["prompt"]
    with pytest.raises(ProjectError, match="REF_MISSING"):
        t.load(t.ws.create("乙")["project_id"], bid, 1, LINE)
    with t.ws.store.engine.begin() as db:
        db.exec_driver_sql("DELETE FROM templates WHERE version=1")
    with pytest.raises(ProjectError, match="REF_MISSING"):
        t.load(p, bid, 1, LINE)


def test_race(templates):
    t, p = templates
    bid = t.save(p, FIELDS)["brief"]["design_brief_id"]

    def edit(style):
        try:
            return t.save(p, dict(FIELDS, style=style), bid, 1)["brief"]["version"]
        except ProjectError as exc:
            return str(exc)
    with ThreadPoolExecutor(2) as pool:
        outcomes = list(pool.map(edit, ["写实", "素描"]))
    assert set(outcomes) == {2, "VERSION_STALE"}


def test_replay_and_nonempty(templates):
    import json
    from packages.A.R02b.compiler import InvalidBrief
    t, pid = templates
    item = t.save(pid, FIELDS)
    bid = item["brief"]["design_brief_id"]
    with pytest.raises(RuntimeError, match="非空"):
        t.ws.store.migrate(extensions=[FILES, RUNS, MIGRATIONS], rollback=True, target="0003")
    t.ws.update(pid, expected=t.ws.open(pid)["updated_at"], archive=True)
    assert t.list(pid) == [item] and t.load(pid, bid, 1, LINE) == item
    with pytest.raises(ProjectError, match="PROJECT_ARCHIVED"):
        t.save(pid, FIELDS)
    with t.ws.store.engine.begin() as db:
        raw = json.loads(db.exec_driver_sql("SELECT record FROM templates").scalar())
        raw[LINE]["snapshot"]["prompt"]["positive"] = "错误文本"
        db.exec_driver_sql("UPDATE templates SET record=?", (json.dumps(raw),))
    with pytest.raises(InvalidBrief):
        t.load(pid, bid, 1, LINE)
