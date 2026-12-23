"""R06a 形态参数：按规格校验输入，产出 Variant 契约 1.0 的 parameters 数组。

纯函数，不读写文件，不调用 Rhino 或 Grasshopper。用法与约定见同目录 README.md。
"""
import hashlib
import math

import rfc8785

UNITS = {"length": ("mm", "cm", "m"), "length_list": ("mm", "cm", "m"), "count": (None,), "angle": ("deg",)}
MAX_ITEMS = 100  # 契约对 length_list 的上限
MAX_NAME = 200
MAX_INT = 2**53 - 1  # RFC 8785 能精确表示的最大整数
SPEC_KEYS = {"name", "kind", "unit", "minimum", "maximum"}
INPUT_KEYS = {"name", "unit", "value"}
STORED_KEYS = SPEC_KEYS | {"value"}


def error(code, field, message):
    """契约 common.schema.json 的统一错误。消息不回显输入值，以免带出敏感内容。"""
    return {"code": code, "field": field, "message": message, "stage": "validate", "retryable": False}


def digest(parameters):
    """parameters_sha256：RFC 8785 规范化后的 SHA-256。"""
    return hashlib.sha256(rfc8785.dumps(parameters)).hexdigest()


def number_problem(kind, x):
    """数值本身的问题，与范围无关。没有问题时返回 None。"""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return "须为数字"
    if isinstance(x, float) and not math.isfinite(x):
        return "须为有限数字"
    if kind == "count" and x != int(x):
        return "须为整数"
    if kind == "count" and x < 1:
        return "须至少为 1"
    if kind in ("length", "length_list") and x <= 0:
        return "须大于 0"
    return None


def check_spec(spec):
    """核对规格本身。返回错误列表，位置相对规格数组。"""
    if not isinstance(spec, list) or not spec:
        return [error("SCHEMA_INVALID", "", "规格须为非空数组")]
    out, seen = [], set()
    for i, s in enumerate(spec):
        if not isinstance(s, dict) or s.keys() != SPEC_KEYS:
            out.append(error("SCHEMA_INVALID", f"/{i}", "须且只能包含 name、kind、unit、minimum、maximum"))
            continue
        name, kind = s["name"], s["kind"]
        if not isinstance(name, str) or not 1 <= len(name) <= MAX_NAME:
            out.append(error("SCHEMA_INVALID", f"/{i}/name", "名称须为 1 到 200 字的文本"))
        elif name in seen:
            out.append(error("PARAMETER_INVALID", f"/{i}/name", "名称重复"))
        else:
            seen.add(name)
        if not isinstance(kind, str) or kind not in UNITS:
            out.append(error("SCHEMA_INVALID", f"/{i}/kind", "类型须为 length、length_list、count 或 angle"))
            continue
        if s["unit"] not in UNITS[kind]:
            out.append(error("PARAMETER_INVALID", f"/{i}/unit", "单位与类型不符"))
        bounds_ok = True
        for f in ("minimum", "maximum"):
            problem = number_problem(kind, s[f])
            if problem is None and abs(s[f]) > MAX_INT:
                problem = "超出可精确保存的范围"
            if problem:
                bounds_ok = False
                out.append(error("PARAMETER_INVALID", f"/{i}/{f}", problem))
        if bounds_ok and s["minimum"] > s["maximum"]:
            out.append(error("PARAMETER_INVALID", f"/{i}/minimum", "下限大于上限"))
    return out


def check_value(rule, value, path):
    """核对一个参数的值。列表逐项定位。"""
    if rule["kind"] == "length_list":
        if not isinstance(value, list):
            return [error("PARAMETER_INVALID", path, "须为数组")]
        if not 1 <= len(value) <= MAX_ITEMS:
            return [error("PARAMETER_INVALID", path, f"须有 1 到 {MAX_ITEMS} 项")]
        numbers = [(x, f"{path}/{k}") for k, x in enumerate(value)]
    else:
        numbers = [(value, path)]
    out = []
    for x, where in numbers:
        problem = number_problem(rule["kind"], x)
        if problem is None and not rule["minimum"] <= x <= rule["maximum"]:
            problem = f"须在 {rule['minimum']} 到 {rule['maximum']} {rule['unit'] or ''}".rstrip() + " 之间"
        if problem:
            out.append(error("PARAMETER_INVALID", where, problem))
    return out


def check_items(spec, items, keys):
    """逐项核对，返回（按名称索引的值，错误列表）。"""
    problems = check_spec(spec)
    if problems:
        raise ValueError(f"规格无效：{problems}")  # 规格由开发者提供，不是用户输入
    if not isinstance(items, list):
        return {}, [error("SCHEMA_INVALID", "/parameters", "须为数组")]
    rules = {s["name"]: s for s in spec}
    values, out = {}, []
    for i, p in enumerate(items):
        path = f"/parameters/{i}"
        if not isinstance(p, dict) or p.keys() != keys:
            out.append(error("SCHEMA_INVALID", path, "须且只能包含 " + "、".join(sorted(keys))))
            # 名称可辨认时记为已出现，免得再误报缺少该参数
            if isinstance(p, dict) and isinstance(p.get("name"), str) and p["name"] in rules:
                values.setdefault(p["name"], None)
            continue
        name = p["name"]
        if not isinstance(name, str) or name not in rules:
            out.append(error("PARAMETER_INVALID", f"{path}/name", "规格中没有这个参数"))
            continue
        if name in values:
            out.append(error("PARAMETER_INVALID", f"{path}/name", "参数重复"))
            continue
        rule = rules[name]
        values[name] = p["value"]
        for f in sorted(keys - {"name", "value"}):
            if type(p[f]) is bool or p[f] != rule[f]:
                out.append(error("PARAMETER_INVALID", f"{path}/{f}", f"须与规格一致：{rule[f]}"))
        out += check_value(rule, p["value"], f"{path}/value")
    for name in rules:
        if name not in values:
            out.append(error("PARAMETER_INVALID", "/parameters", f"缺少参数：{name}"))
    return values, out


def build(spec, inputs):
    """校验输入 [{name, unit, value}]，返回（parameters 数组，错误列表）。

    有任何错误时数组为 None，不产出部分结果。结果按规格的顺序排列，因此摘要与填写顺序无关。
    """
    values, errors = check_items(spec, inputs, INPUT_KEYS)
    if errors:
        return None, errors
    out = []
    for s in spec:
        v = values[s["name"]]
        if s["kind"] == "count":
            v = int(v)  # JSON 中 2.0 与 2 相同，统一存为整数
        elif s["kind"] == "length_list":
            v = list(v)
        out.append({"name": s["name"], "kind": s["kind"], "unit": s["unit"], "value": v, "minimum": s["minimum"], "maximum": s["maximum"]})
    return out, []


def verify(spec, parameters, sha256):
    """读回核对：已保存的数组仍符合规格、范围没有被改过、摘要相符。返回错误列表。"""
    _, errors = check_items(spec, parameters, STORED_KEYS)
    if errors:
        return errors
    if [p["name"] for p in parameters] != [s["name"] for s in spec]:
        return [error("PARAMETER_INVALID", "/parameters", "顺序与规格不同")]
    if digest(parameters) != sha256:
        return [error("DIGEST_MISMATCH", "/parameters_sha256", "参数与摘要不符")]
    return []
