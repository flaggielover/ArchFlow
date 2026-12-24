"""只读配置与来源复查。此处没有宿主启动、模型调用或上传入口。"""
from copy import deepcopy
from hashlib import sha256
import json
from math import hypot
import os
import re
from secrets import token_hex

import rfc8785

from packages.A.R02b.compiler import digest, validate
from packages.A.R16b.projects import ProjectError
from packages.A.R16c.archive import read_scope
from packages.A.R16f.adapters import prepare, profile


def inspect_source(archive, pid, registered, brief):
    """registered 必须来自独立登记索引，不能由浏览器提供或自行升级核验状态。"""
    validate(registered, "source_view")
    if registered["project_id"] != pid or brief["project_id"] != pid:
        raise ProjectError("PROJECT_MISMATCH")
    auth = registered["verification"]
    if auth["status"] != "verified" or not auth["registration_ref"]:
        raise ProjectError("APPROVAL_MISSING")
    if registered["host"]["kind"] not in ("rhino", "sketchup"):
        raise ProjectError("HOST_MISSING")
    if (brief["source_view_id"] not in (None, registered["source_view_id"])
            or brief["view"] != registered["view_type"]
            or brief["projection"] != registered["projection"]):
        raise ProjectError("SOURCE_MISMATCH")
    image, data = archive.read(pid, registered["asset_id"])
    if (image["role"] != "original" or image["project_id"] != pid
            or image["asset_id"] != registered["asset_id"]):
        raise ProjectError("SOURCE_MISMATCH")
    if sha256(data).hexdigest() != image["sha256"] or image["sha256"] != auth["registered_sha256"]:
        raise ProjectError("DIGEST_MISMATCH")
    camera = registered["camera"]
    if not camera or registered["projection"] not in ("orthographic", "perspective"):
        raise ProjectError("PARAMETER_INVALID")
    direction = [b - a for a, b in zip(camera["position"], camera["target"], strict=True)]
    up = camera["up"]
    normal = [direction[i-2] * up[i-1] - direction[i-1] * up[i-2] for i in range(3)]
    if hypot(*normal) <= 1e-9 * hypot(*direction) * hypot(*up):
        raise ProjectError("PARAMETER_INVALID")
    norm = registered["normalization"]
    target, _ = archive.read(pid, norm["asset_id"])
    if (target["role"] != "normalized" or target["origin"].get("parent_asset_id") != image["asset_id"]
            or target["pixel_size"] != norm["target_size"] or (target["exif_orientation"] or 1) != 1):
        raise ProjectError("TRANSFORM_INVALID")
    crop, size, offset = norm["crop"], norm["scaled_size"], norm["offset"]
    w, h = image["pixel_size"]["width"], image["pixel_size"]["height"]
    if (image["exif_orientation"] or 1) >= 5:
        w, h = h, w
    sx, sy = size["width"] / crop["width"], size["height"] / crop["height"]
    if (crop["x"] + crop["width"] > w or crop["y"] + crop["height"] > h
            or offset["x"] + size["width"] > target["pixel_size"]["width"]
            or offset["y"] + size["height"] > target["pixel_size"]["height"]
            or abs(sx - sy) * min(crop["width"], crop["height"]) > 1):
        raise ProjectError("TRANSFORM_INVALID")
    points = set()
    for anchor in registered["anchors"]:
        x, y = anchor["source"]
        u, v = anchor["normalized"]
        dx, dy = x - crop["x"], y - crop["y"]
        if not (0 <= dx <= crop["width"] and 0 <= dy <= crop["height"]
                and abs(dx * sx + offset["x"] - u) <= 1
                and abs(dy * sy + offset["y"] - v) <= 1):
            raise ProjectError("TRANSFORM_INVALID")
        points.add((x, y))
    if len(points) < 4 or min(len(set(axis)) for axis in zip(*points)) < 2:
        raise ProjectError("TRANSFORM_INVALID")
    try:
        digest(registered)
    except (ValueError, TypeError, OverflowError, rfc8785.CanonicalizationError) as exc:
        raise ProjectError("PARAMETER_INVALID") from exc
    return dict(view=deepcopy(registered), original_sha256=image["sha256"],
                original_size=image["pixel_size"], orientation=image["exif_orientation"],
                normalized_sha256=target["sha256"], normalization_checked=True, executable=False)


class Configurations:
    """以内容摘要寻址，保留提示、显式参数、默认参数和可选设计参考。"""
    def __init__(self, archive, templates, registry=None):
        self.archive = archive
        self.templates = templates
        self.registry = registry

    def build(self, pid, brief_id, version, capability_id, options, view_id=None):
        if (type(version) is not int or not 1 <= version <= 2**53 - 1
                or not isinstance(options, dict)
                or not all(isinstance(k, str) and k.strip() for k in options)):
            raise ProjectError("PARAMETER_INVALID")
        snap = self.templates.load(pid, brief_id, version, capability_id)
        cap = profile(capability_id)
        request = prepare(capability_id, snap, options)
        reference = None
        if view_id is not None:
            if self.registry is None:
                raise ProjectError("APPROVAL_MISSING")
            registered = self.registry(pid, view_id)
            if not registered or registered.get("source_view_id") != view_id:
                raise ProjectError("REF_MISSING")
            reference = inspect_source(self.archive, pid, registered, snap["brief"])
        return dict(project_id=pid, capability=cap, request=request,
                    template_sha256=snap["snapshot_sha256"], reference=reference,
                    mode="simulated", schema_version=1)

    def save(self, pid, *args, **kwargs):
        item = self.build(pid, *args, **kwargs)
        key = digest(item)
        folder = self.archive.ws.scope(pid, "tasks")
        final = folder / (key + ".json")
        tmp = folder / (token_hex(16) + ".pending")
        with tmp.open("xb") as f:
            try:
                f.write(rfc8785.dumps(item))
                f.flush()
                os.fsync(f.fileno())
            except Exception:
                f.close()
                tmp.unlink(missing_ok=True)
                raise
        try:
            try:
                os.link(tmp, final)
            except FileExistsError:
                pass
        finally:
            tmp.unlink(missing_ok=True)
        self.load(pid, key)
        return key

    def _stored(self, pid, key):
        if not isinstance(key, str) or not re.fullmatch("[a-f0-9]{64}", key):
            raise ProjectError("REF_MISSING")
        path = read_scope(self.archive.ws, pid, "tasks") / (key + ".json")
        if not path.is_file() or path.is_symlink() or path.resolve() != path:
            raise ProjectError("REF_MISSING")
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != key:
            raise ProjectError("DIGEST_MISMATCH")
        item = json.loads(raw)
        if item["project_id"] != pid:
            raise ProjectError("PROJECT_MISMATCH")
        return item

    def history(self, pid, key):
        """仅显示原记录。不给出源图或可执行请求，也不代替 load 的当前资格复核。"""
        item = self._stored(pid, key)
        request = item["request"]
        return dict(mode=item["mode"], executable=False, brief=request["brief"],
                    prompt=request["prompt"], settings=request["settings"],
                    adapter=item["capability"]["adapter"], capability_id=request["capability_id"])

    def load(self, pid, key):
        self.archive.ws.scope(pid, "tasks")
        item = self._stored(pid, key)
        req = item["request"]
        brief = req["brief"]
        view_id = item["reference"]["view"]["source_view_id"] if item["reference"] else None
        options = {s["name"]: s["value"] for s in req["settings"] if s["source"] == "explicit"}
        rebuilt = self.build(pid, brief["design_brief_id"], brief["version"],
                             req["capability_id"], options, view_id)
        if digest(rebuilt) != key:
            raise ProjectError("VERSION_STALE")
        return item
