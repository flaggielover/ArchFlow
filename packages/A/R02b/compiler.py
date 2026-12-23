"""住宅简报编译器。只生成快照，不排队、不访问网络或模型。"""
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from unicodedata import normalize

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
import rfc8785


SCHEMA_DIR = Path(__file__).resolve().parents[3] / "contracts/v1/schemas"
SCHEMAS = {p.name.split(".")[0]: json.loads(p.read_text("utf8"))
           for p in SCHEMA_DIR.glob("*.schema.json")}
REGISTRY = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in SCHEMAS.values())
COMPILER = {"name": "archflow-brief", "version": "1.0.0"}
VIEWS = {"plan": "平面", "elevation": "立面", "section": "剖面", "axon": "轴测", "perspective": "透视"}
PROJECTIONS = {"orthographic": "正投影", "perspective": "透视投影"}
LIGHT = {"diffuse": "漫射光", "morning": "晨光", "noon": "正午光", "dusk": "暮光", "night": "夜景照明"}
WEATHER = {"clear": "晴天", "overcast": "阴天", "rain": "雨天", "fog": "雾天", "indoor": "室内"}


class InvalidBrief(ValueError):
    def __init__(self, problems):
        self.problems = problems
        super().__init__("；".join(f"{k} {v}" for k, v in problems.items()))


def digest(data):
    return sha256(rfc8785.dumps(data)).hexdigest()


def clean(value, path=""):
    if isinstance(value, str):
        return normalize("NFC", value.strip())
    if isinstance(value, list):
        return [clean(x, f"{path}/{i}") for i, x in enumerate(value)]
    if isinstance(value, dict):
        return {k: clean(v, f"{path}/{k}") for k, v in value.items()}
    if isinstance(value, (int, float)) and not -9007199254740991 <= value <= 9007199254740991:
        raise InvalidBrief({path: "请填写有限且可精确保存的数值"})
    return value


def validate(row, schema, prefix=""):
    problems = {}
    for err in Draft202012Validator(SCHEMAS[schema], registry=REGISTRY).iter_errors(row):
        path = prefix + "".join(f"/{x}" for x in err.absolute_path)
        if err.validator == "required":
            for k in err.validator_value:
                if k not in err.instance:
                    problems[f"{path}/{k}"] = "请补全此项"
        elif path.endswith("/height") and isinstance(err.instance, dict):
            for child in err.context:
                problems[prefix + "".join(f"/{x}" for x in child.absolute_path)] = "请核对高度和单位"
        else:
            problems[path] = "请核对取值和类型"
    if isinstance(row, dict) and "created_at" in row:
        try:
            datetime.fromisoformat(row["created_at"])
        except (TypeError, ValueError):
            problems[prefix + "/created_at"] = "日期无效"
    if schema == "design_brief":
        if "/view" in problems:
            problems["/view"] = "请选择平面、立面、剖面、轴测或透视"
        if "/projection" in problems:
            problems.setdefault("/view", "视图与投影不一致")
        if "/camera/focal35" in problems:
            problems["/camera/focal35"] = "透视显式相机须填正焦距，其他情况须为空"
    if problems:
        raise InvalidBrief(problems)


def number(value, scale=1):
    return format((Decimal(str(value)) * scale).normalize(), "f") if value else "0"


def segments(b):
    result = []

    def add(key, text, *paths):
        result.append({"key": key, "paths": list(paths) or ["/" + key], "zh": text})

    add("subject", b["subject"])
    add("site", b["site"])
    add("view", VIEWS[b["view"]] + "，" + PROJECTIONS[b["projection"]], "/view", "/projection")
    c = b["camera"]
    if c["mode"] == "explicit":
        fields = [("azimuth", "方位 ", "°"), ("elevation", "仰角 ", "°"), ("focal35", "等效焦距 ", " mm")]
        parts = [label + number(c[k]) + unit for k, label, unit in fields if c[k] is not None]
        add("camera", "，".join(parts), "/camera/mode", *("/camera/" + k for k, _, _ in fields if c[k] is not None))
    else:
        add("camera", "沿用原相机" if c["mode"] == "source" else "未指定相机", "/camera/mode")
    materials = b["materials"]
    add("materials", "、".join(m["part"] + m["finish"] for m in materials),
        *(f"/materials/{i}/{key}" for i in range(len(materials)) for key in ("part", "finish")))
    add("light", LIGHT[b["light"]])
    add("weather", WEATHER[b["weather"]])
    add("style", b["style"])
    if b["preserve"]:
        add("preserve", "保留" + "、".join(b["preserve"]), *(f"/preserve/{i}" for i in range(len(b["preserve"]))))
    h = b["height"]
    if h:
        add("height", "高度 " + number(h["value"], 1000 if h["unit"] == "m" else 1) + " mm",
            "/height/value", "/height/unit")
    if b["avoid"]:
        add("avoid", b["avoid"])
    return result


def compile_brief(brief, capability, *, source=None, asset_sha256=None, translation=None):
    """source 与 asset_sha256 由调用方从已授权的项目、原件索引提供。"""
    b = clean(brief)
    if isinstance(b, dict):
        for key in ("avoid", "height", "source_view_id"):
            if b.get(key) == "" or key not in b:
                b[key] = None
    validate(b, "design_brief")
    validate(capability, "capability", "/capability")
    if len({m["part"] for m in b["materials"]}) != len(b["materials"]):
        raise InvalidBrief({"/materials": "部位重复"})
    if b["source_view_id"] or source is not None:
        validate(source, "source_view", "/source")
        check = source["verification"]
        if (not b["source_view_id"] or source["project_id"] != b["project_id"]
                or source["source_view_id"] != b["source_view_id"] or source["view_type"] != b["view"]
                or source["projection"] != b["projection"] or check["status"] != "verified"
                or not asset_sha256 or asset_sha256 != check["registered_sha256"]
                or (b["camera"]["mode"] == "source" and not source["camera"])):
            raise InvalidBrief({"/source_view_id": "请核对项目、原件摘要、视图、投影及相机"})
    neg = [f for f in capability["fields"] if f["name"] == "negative_prompt"]
    if b["avoid"] and (len(neg) != 1 or neg[0]["support"] != "supported" or neg[0]["type"] != "string"
                       or (neg[0]["allowed"] is not None and b["avoid"] not in neg[0]["allowed"])):
        raise InvalidBrief({"/avoid": "该能力版本不支持独立排除项"})
    rows = segments(b)
    zh = "。".join(r["zh"] for r in rows if r["key"] != "avoid") + "。"
    lang, positive, negative = "zh", zh, b["avoid"]
    if translation is not None:
        if (not isinstance(translation, dict) or translation.get("approved") is not True
                or translation.get("version") != "en-1" or translation.get("zh_digest") != digest(rows)):
            raise InvalidBrief({"/translation": "缺少与本稿匹配的 en-1 人工确认"})
        english = translation.get("segments")
        if not isinstance(english, dict) or set(english) != {r["key"] for r in rows}:
            raise InvalidBrief({"/translation/segments": "请按当前分段完整确认"})
        for row in rows:
            wording = english[row["key"]]
            if not isinstance(wording, str) or not wording.strip():
                raise InvalidBrief({"/translation/" + row["key"]: "请补充译文"})
            row["en"] = clean(wording)
        lang = "en"
        positive = " ".join(r["en"] for r in rows if r["key"] != "avoid")
        negative = rows[-1]["en"] if b["avoid"] else None
    if max(len(positive), len(negative or ""), len(zh)) > 4000:
        raise InvalidBrief({"/prompt": "超出契约 4000 字符，请确认缩写"})
    if negative and neg[0]["allowed"] is not None and negative not in neg[0]["allowed"]:
        raise InvalidBrief({"/avoid": "排除项不在当前能力允许范围内"})
    prompt = dict(positive=positive, negative=negative, compiler=dict(COMPILER), language=lang,
                  review_text=zh if lang == "en" else None, vocabulary_version=lang + "-1", token_checks=[])
    versions = dict(template=dict(b["template"]), brief=[b["design_brief_id"], b["version"]],
                    compiler=dict(COMPILER), capability=[capability["capability_id"], digest(capability)])
    result = dict(brief=b, versions=versions, segments=rows, prompt=prompt,
                  source_digest=digest(source) if source else None, prompt_sha256=digest(prompt))
    return {**result, "snapshot_sha256": digest(result)}


def replay(snapshot, capability, **inputs):
    """历史版本由调用方按不可变引用取回，不使用当前默认值。"""
    expected = snapshot["versions"]
    if expected["compiler"] != COMPILER:
        raise InvalidBrief({"/versions/compiler": "缺少指定编译器版本"})
    if capability is None or [capability["capability_id"], digest(capability)] != expected["capability"]:
        raise InvalidBrief({"/versions/capability": "缺少指定能力版本"})
    if snapshot["brief"].get("template") != expected["template"]:
        raise InvalidBrief({"/versions/template": "模板版本不匹配"})
    if digest({k: v for k, v in snapshot.items() if k != "snapshot_sha256"}) != snapshot["snapshot_sha256"]:
        raise InvalidBrief({"/snapshot_sha256": "快照摘要不一致"})
    built = compile_brief(snapshot["brief"], capability, **inputs)
    if built != snapshot:
        raise InvalidBrief({"/snapshot_sha256": "历史输入不匹配，请补齐当时的版本及译稿"})
    return built["prompt"]


def check_lengths(prompt, capability, counters):
    """由适配器传入已验证的本地分词函数。无可用函数时拒绝，不回退到字符数。"""
    checks = []
    specs = capability["tokenizers"]
    if capability["model"]["model_id"] == "stabilityai/stable-diffusion-xl-base-1.0":
        names = {capability["model"]["model_id"] + suffix for suffix in ("/tokenizer", "/tokenizer_2")}
        if (len(specs) != 2 or {s["tokenizer"] for s in specs} != names
                or any(s["limit"] != 77 or s["revision"] != capability["model"]["revision"] for s in specs)):
            raise InvalidBrief({"/tokenizers": "须提供同修订的两套 SDXL 分词器"})
    for spec in specs:
        key = spec["tokenizer"], spec["revision"]
        if key not in counters:
            raise InvalidBrief({"/tokenizers": f"缺少分词器 {key[0]} @ {key[1]}"})
        item = dict(spec)
        for side in ("positive", "negative"):
            text = prompt[side]
            amount = None
            if text is not None:
                ids = counters[key](text, add_special_tokens=True, padding=False, truncation=False)
                amount = len(ids)
                if not 1 <= amount <= spec["limit"]:
                    raise InvalidBrief({"/prompt/" + side: f"{key[0]} 计数 {amount}，上限 {spec['limit']}，请确认缩写"})
            item[side] = amount
        checks.append(item)
    return checks
