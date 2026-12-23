"""只读比较两个 R02b 编译快照。版本沿革和用户所改字段分开返回。"""
from copy import deepcopy
from hashlib import sha256
import rfc8785


class InvalidSnapshot(ValueError):
    pass


def digest(obj):
    return sha256(rfc8785.dumps(obj)).hexdigest()


def checked(snapshot, side):
    try:
        expected = snapshot["snapshot_sha256"]
        if digest({k: v for k, v in snapshot.items() if k != "snapshot_sha256"}) != expected:
            raise InvalidSnapshot(f"{side} 快照摘要不匹配")
        if digest(snapshot["prompt"]) != snapshot["prompt_sha256"]:
            raise InvalidSnapshot(f"{side} 提示摘要不匹配")
        b, versions = snapshot["brief"], snapshot["versions"]
        if (versions["brief"] != [b["design_brief_id"], b["version"]]
                or versions["template"] != b["template"] or not versions["capability"]
                or versions["compiler"] != snapshot["prompt"]["compiler"]):
            raise InvalidSnapshot(f"{side} 版本引用不匹配")
        rows = {r["key"]: r for r in snapshot["segments"]}
        if len(rows) != len(snapshot["segments"]) or not rows:
            raise InvalidSnapshot(f"{side} 分段缺失或重复")
        if not {"project_id", "contract", "contract_version"} <= b.keys() or "source_digest" not in snapshot:
            raise InvalidSnapshot(f"{side} 项目、契约或源引用缺失")
        if any(not isinstance(r["paths"], list) or not all(isinstance(p, str) for p in r["paths"])
               for r in rows.values()):
            raise InvalidSnapshot(f"{side} 段落路径有误")
        prompt = snapshot["prompt"]
        lang = prompt["language"]
        ordered = [row for k, row in rows.items() if k != "avoid"]
        zh = "".join(r["zh"].rstrip("。") + "。" for r in ordered)
        if lang == "en":
            positive = " ".join(r["en"] for r in ordered)
            review = zh
        elif lang == "zh" and not any("en" in r for r in rows.values()):
            positive, review = zh, None
        else:
            raise InvalidSnapshot(f"{side} 分段语言不匹配")
        negative = rows["avoid"][lang] if "avoid" in rows else None
        if (positive, negative, review) != (prompt["positive"], prompt["negative"], prompt["review_text"]):
            raise InvalidSnapshot(f"{side} 分段与提示不一致")
        return b, rows
    except (KeyError, TypeError, AttributeError, rfc8785.CanonicalizationError) as exc:
        raise InvalidSnapshot(f"{side} 结构或版本缺失") from exc


def changes(left, right, path=""):
    if isinstance(left, dict) and isinstance(right, dict):
        for key in sorted(left.keys() | right.keys()):
            field = key.replace("~", "~0").replace("/", "~1")
            yield from changes(left.get(key), right.get(key), path + "/" + field)
    elif isinstance(left, list) and isinstance(right, list):
        for i in range(max(len(left), len(right))):
            yield from changes(left[i] if i < len(left) else None,
                               right[i] if i < len(right) else None, f"{path}/{i}")
    elif left != right:
        yield {"path": path, "before": left, "after": right}


def compare(before, after):
    before, after = deepcopy(before), deepcopy(after)
    a, old = checked(before, "旧版")
    b, new = checked(after, "新版")
    if a["project_id"] != b["project_id"]:
        raise InvalidSnapshot("禁止跨项目比较")
    metadata = {"project_id", "version", "template", "created_at", "design_brief_id", "contract", "contract_version"}
    if (a["contract"], a["contract_version"]) != (b["contract"], b["contract_version"]):
        raise InvalidSnapshot("请先核对契约版本")
    fields = list(changes({k: v for k, v in a.items() if k not in metadata},
                          {k: v for k, v in b.items() if k not in metadata}))
    text = []
    for key in dict.fromkeys([*old, *new]):
        left, right = old.get(key, {}), new.get(key, {})
        for lang in ("zh", "en"):
            if left.get(lang) != right.get(lang):
                paths = set(left.get("paths", [])) | set(right.get("paths", []))
                affected = [f["path"] for f in fields if any(
                    p == f["path"] or p.startswith(f["path"] + "/") or f["path"].startswith(p + "/")
                    for p in paths)]
                text.append({"segment": key, "language": lang, "before": left.get(lang),
                             "after": right.get(lang), "paths": affected})
    return {"fields": fields, "text": text, "versions": [before["versions"], after["versions"]],
            "source_changed": before["source_digest"] != after["source_digest"],
            "prompt_changed": before["prompt_sha256"] != after["prompt_sha256"]}
