"""本地离线图生图模拟，固定配置重放，禁止模型和外部访问。"""
from contextlib import contextmanager
from io import BytesIO
import json

from PIL import Image, ImageDraw, ImageOps

from packages.A.R02b.compiler import digest, validate
from packages.A.R16b.projects import ProjectError
from packages.A.R16c.archive import MIGRATIONS as FILES
from packages.A.R16e.jobs import Jobs, failure, uid, MIGRATIONS as RUNS
from packages.A.R16f.adapters import LINE, profile
from packages.A.R16g.templates import Templates, MIGRATIONS as BRIEFS
from packages.A.R17a.configuration import Configurations, inspect_source
from .registry import SourceArchive, MIGRATIONS as VIEWS

MIGRATIONS = [FILES, RUNS, BRIEFS, VIEWS]
CID = "cap_localimage01"


def capability():
    cap = profile(LINE)
    cap.update(capability_id=CID, tasks=["image_to_image"],
               adapter=dict(name="image-proof", version="1.0"),
               model=dict(model_id="simulation-image", revision=None),
               evidence=dict(level="documented", ref="R04c 离线像素模拟",
                             checked_at="2026-12-26T14:00:00Z"))
    cap["fields"] = [f for f in cap["fields"] if f["name"] == "seed"]
    validate(cap, "capability")
    return cap


class ImageConfigurations(Configurations):
    def build(self, pid, brief_id, version, capability_id, options, view_id=None):
        if (capability_id != CID or not view_id or type(version) is not int
                or not 1 <= version < 2**53 or type(options) is not dict or set(options) != {"seed"}
                or type(options["seed"]) is not int or not 0 <= options["seed"] < 2**32):
            raise ProjectError("PARAMETER_INVALID")
        snap = self.templates.load(pid, brief_id, version, CID)
        cap = capability()
        if snap["versions"]["capability"] != [CID, digest(cap)] or snap["prompt"]["negative"] is not None:
            raise ProjectError("VERSION_STALE")
        view = self.registry(pid, view_id)
        source = inspect_source(self.archive, pid, view, snap["brief"])
        request = dict(task="image_to_image", capability_id=CID, source_view_id=view_id,
                       input_asset_id=view["normalization"]["asset_id"], parent_result_id=None,
                       controls=[], prompt=snap["prompt"],
                       brief=dict(design_brief_id=brief_id, version=version),
                       settings=[dict(name="seed", value=options["seed"], source="explicit")])
        return dict(project_id=pid, capability=cap, request=request,
                    template_sha256=snap["snapshot_sha256"], reference=source,
                    mode="simulated", schema_version=1)


def simulate(raw, request):
    """把标准图映射为双色校样并打模拟标记，不解释提示的语义。"""
    key = digest(request)
    with Image.open(BytesIO(raw), formats=["PNG"]) as src:
        if src.size != (1024, 1024):
            raise ProjectError("TRANSFORM_INVALID")
        image = ImageOps.colorize(src.convert("L"), "#" + key[:6], "#f7efdf")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 395, 44), fill="#ffffff")
    draw.text((10, 7), "SIMULATION / IMAGE PROOF", fill="#172932", font_size=23)
    out = BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


class _BoundJobs(Jobs):
    """每次写入持有 SQLite 写锁后再复核授权。禁止借旧任务重试不同的配置。"""
    def __init__(self, configs, key, request):
        super().__init__(configs.archive.ws)
        self.configs, self.key, self.request = configs, key, request

    @contextmanager
    def transaction(self, pid):
        with super().transaction(pid) as db:
            item = self.configs.load(pid, self.key)
            if digest(item["request"]) != digest(self.request):
                raise ProjectError("VERSION_STALE")
            yield db

    def _get(self, db, pid, rid):
        item = super()._get(db, pid, rid)
        if item["run"]["request_sha256"] != digest(self.request):
            raise ProjectError("SOURCE_MISMATCH")
        return item

    def _store_output(self, db, run, png):
        row, result = super()._store_output(db, run, png)
        source = self.configs.archive._get(db, run["project_id"], self.request["input_asset_id"])
        if row["pixel_size"] != source["pixel_size"]:
            raise ProjectError("TRANSFORM_INVALID")
        row["rights"] = dict(source["rights"], external_processing="denied")
        validate(row, "asset")
        db.exec_driver_sql("UPDATE assets SET record=? WHERE project_id=? AND asset_id=?",
                           (json.dumps(row), row["project_id"], row["asset_id"]))
        return row, result


class Workflow:
    """独立模拟项目库。使用调用方明确选定的提示版本和已登记视图。"""
    def __init__(self, workspace):
        self.archive = SourceArchive(workspace)
        self.templates = Templates(workspace, [capability()])
        self.configs = ImageConfigurations(self.archive, self.templates, self.archive.view)

    def configure(self, pid, bid, version, vid, seed):
        return self.configs.save(pid, bid, version, CID, {"seed": seed}, vid)

    def _bound(self, pid, key):
        request = self.configs.load(pid, key)["request"]
        return _BoundJobs(self.configs, key, request)

    def submit(self, pid, key, idem):
        jobs = self._bound(pid, key)
        return jobs.submit(pid, idem, jobs.request)

    def retry(self, pid, key, rid, expected):
        if type(expected) is not int or expected < 1:
            raise ProjectError("PARAMETER_INVALID")
        return self._bound(pid, key).retry(pid, rid, expected)

    def execute(self, pid, key, rid, number):
        jobs = self._bound(pid, key)
        item = jobs.read(pid, rid)
        run = item["run"]
        if type(number) is not int or run["status"] != "running" or len(run["attempts"]) != number:
            raise ProjectError("STATE_INCONSISTENT")
        req = jobs.request
        _, data = self.archive.read(pid, req["input_asset_id"])
        try:
            png = simulate(data, req)
            with Image.open(BytesIO(png), formats=["PNG"]) as result:
                if result.size != (1024, 1024) or result.is_animated:
                    raise ProjectError("TRANSFORM_INVALID")
                result.load()
        except (ValueError, OSError, RuntimeError, TypeError, ProjectError):
            error = failure("INTERRUPTED", "模拟生成中断或输出图像无效")
            return jobs.receive(pid, rid, number, uid("receipt"), error=error)
        seed = req["settings"][0]["value"]
        return jobs.receive(pid, rid, number, uid("receipt"), png=png,
                            settings=[dict(name="seed", value=seed, known=True)])
