"""R03c · 只复核已定位的候选。独立盲标必须在此之前完成。"""
from base64 import b64encode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import unicodedata

from PIL import Image

from packages.A.R03a.recognize import _pixels
from packages.A.R03b.markers import COLORS, validate

SCHEMA = "marker-review-v1"
MAX_EVENTS = 512


def _digest(layer):
    return sha256(json.dumps(layer, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


def _checked(raw, layer, single_view):
    fresh = validate(raw, layer, single_view=single_view)
    if not fresh["markers"] or fresh["abstention"] or single_view is not True:
        raise ValueError("无可复核的单幅候选")
    return fresh


def review(raw, layer, response, *, single_view=False):
    """只接受与当前候选全集绑定的完整记录。保留每次提交，不把记录当作人工真值。"""
    source = _checked(raw, layer, single_view)
    digest = _digest(source)
    if (type(response) is not dict or set(response) != {"schema", "image", "layer", "events"}
            or response["schema"] != SCHEMA or response["image"] != source["image"]
            or response["layer"] != digest or type(response["events"]) is not list
            or not 1 <= len(response["events"]) <= MAX_EVENTS):
        raise ValueError("回执来源、版本或条数错误")
    originals = {marker["id"]: marker for marker in source["markers"]}
    history = {key: [] for key in originals}
    for seq, event in enumerate(response["events"], 1):
        if (type(event) is not dict or set(event) != {"seq", "id", "action", "value", "reason"}
                or type(event["seq"]) is not int or event["seq"] != seq
                or type(event["id"]) is not str or event["id"] not in originals):
            raise ValueError(f"第 {seq} 项候选或顺序无效")
        key, act, value = event["id"], event["action"], event["value"]
        label = originals[key]["candidate"]
        if not ((act == "接受" and value == label) or (act == "驳回" and value is None)
                or (act == "改写" and type(value) is str and value in COLORS and value != label)):
            raise ValueError(f"第 {seq} 项动作与人工值不一致")
        reason = event["reason"]
        if (type(reason) is not str or not reason.strip() or len(reason) > 240
                or any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co") or c in "\u2028\u2029" for c in reason)):
            raise ValueError(f"第 {seq} 项需要 1 至 240 字的单行依据")
        history[key].append(event.copy())
    if any(not records for records in history.values()):
        raise ValueError("仍有未处理候选")
    rows = [dict(original=marker, history=history[key], final=history[key][-1].copy())
            for key, marker in originals.items()]
    return dict(schema=SCHEMA, image=source["image"], layer=digest, method=source["method"],
                view=source["view"], width=source["width"], height=source["height"],
                event_count=len(response["events"]), adjudicated=False, items=rows)


def page(raw, layer, *, single_view=False):
    source = _checked(raw, layer, single_view)
    png = BytesIO()
    Image.fromarray(_pixels(raw)).save(png, "PNG")
    data = dict(schema=SCHEMA, layer=_digest(source), image=source["image"],
                view=source["view"], markers=source["markers"], colors=COLORS,
                max_events=MAX_EVENTS, png=b64encode(png.getvalue()).decode("ascii"))
    template = Path(__file__).with_name("review.html").read_text(encoding="utf-8")
    return template.replace("/*RECORD*/", json.dumps(data, ensure_ascii=True).replace("<", "\\u003c"))
