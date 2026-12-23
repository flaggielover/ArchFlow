"""R06a 自测。只核对规则和契约衔接，没有运行 Rhino 或 Grasshopper。"""
import copy
import importlib.util
import json
import random
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

HERE = Path(__file__).resolve().parent
CONTRACTS = HERE.parents[2] / "contracts" / "v1"


def load(name, path):
    module_spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return module


mp = load("r06a_morph_params", HERE / "morph_params.py")
contract = load("archflow_contract_check", CONTRACTS / "check.py")
SPEC = json.loads((HERE / "example_spec.json").read_text("utf8"))
GOOD = [
    {"name": "开间轴距", "unit": "mm", "value": [3600, 3600, 4200]},
    {"name": "进深轴距", "unit": "mm", "value": [4500, 5100.5]},
    {"name": "层高", "unit": "mm", "value": 3000},
    {"name": "层数", "unit": None, "value": 2},
]
SPANS, DEPTH, HEIGHT, FLOORS = range(4)


def changed(i, key, value):
    inputs = copy.deepcopy(GOOD)
    inputs[i][key] = value
    return inputs


def places(errors):
    return [(e["code"], e["field"]) for e in errors]


def contract_errors(parameters):
    """把参数放进契约自带的示例变体，用冻结的契约检查器核对整套记录。"""
    example = json.loads((CONTRACTS / "examples" / "valid.json").read_text("utf8"))
    records = example["records"]
    base = next(r for r in records if r["contract"] == "variant" and r["base_variant_id"] is None)
    for r in records:
        if r["contract"] == "variant":
            r["parameters"] = copy.deepcopy(parameters)
            r["parameters_sha256"] = mp.digest(parameters)
            r["base_variant_id"] = None if r is base else base["variant_id"]
            r["changed_parameters"] = []
    return contract.schema_errors(records) or contract.rule_errors(records, contract.when(example["as_of"]))


def test_valid_values_read_back():
    parameters, errors = mp.build(SPEC, GOOD)
    assert errors == []
    stored = json.loads(json.dumps(parameters, ensure_ascii=False))
    assert {p["name"]: (p["unit"], p["value"]) for p in stored} == {p["name"]: (p["unit"], p["value"]) for p in GOOD}
    assert mp.verify(SPEC, stored, mp.digest(parameters)) == []
    assert contract_errors(stored) == []


@pytest.mark.parametrize("value", [0, -1, -3000, -0.0, 1e-9, 2699.999, 4500.001, 10**400, float("nan"), float("inf"), "3000", None, True, [3000]])
def test_bad_height_is_located(value):
    parameters, errors = mp.build(SPEC, changed(HEIGHT, "value", value))
    assert parameters is None
    assert places(errors) == [("PARAMETER_INVALID", "/parameters/2/value")]


@pytest.mark.parametrize("value", [2.5, 1.0000001, 0, -1, 5, float("nan"), float("inf"), "2", None, True, [2]])
def test_bad_floor_count_is_located(value):
    parameters, errors = mp.build(SPEC, changed(FLOORS, "value", value))
    assert parameters is None
    assert places(errors) == [("PARAMETER_INVALID", "/parameters/3/value")]


def test_messages_name_the_reason():
    assert mp.build(SPEC, changed(HEIGHT, "value", 0))[1][0]["message"] == "须大于 0"
    assert mp.build(SPEC, changed(FLOORS, "value", 2.5))[1][0]["message"] == "须为整数"
    assert mp.build(SPEC, changed(HEIGHT, "value", 5000))[1][0]["message"] == "须在 2700 到 4500 mm 之间"


@pytest.mark.parametrize("i, value", [(HEIGHT, 2700), (HEIGHT, 4500), (FLOORS, 1), (FLOORS, 4), (SPANS, [2400]), (SPANS, [6000] * 100)])
def test_bounds_are_inclusive(i, value):
    assert mp.build(SPEC, changed(i, "value", value))[1] == []


@pytest.mark.parametrize(
    "value, field",
    [([], ""), ([3000] * 101, ""), (3600, ""), ("3600", ""), ([3600, 0, 3600], "/1"), ([3600, 3600, 6001], "/2"), ([3600, None], "/1")],
)
def test_bad_grid_is_located(value, field):
    assert places(mp.build(SPEC, changed(SPANS, "value", value))[1]) == [("PARAMETER_INVALID", "/parameters/0/value" + field)]


@pytest.mark.parametrize("i, unit", [(HEIGHT, "m"), (HEIGHT, "MM"), (HEIGHT, None), (SPANS, "cm"), (FLOORS, "mm"), (FLOORS, "")])
def test_wrong_unit_is_rejected_not_converted(i, unit):
    assert places(mp.build(SPEC, changed(i, "unit", unit))[1]) == [("PARAMETER_INVALID", f"/parameters/{i}/unit")]


def test_all_errors_are_reported_together():
    inputs = changed(HEIGHT, "value", 0)
    inputs[FLOORS]["value"] = 2.5
    assert [e["field"] for e in mp.build(SPEC, inputs)[1]] == ["/parameters/2/value", "/parameters/3/value"]


def test_missing_unknown_and_duplicate_names():
    errors = mp.build(SPEC, GOOD[:3])[1]
    assert places(errors) == [("PARAMETER_INVALID", "/parameters")] and "层数" in errors[0]["message"]
    for name in ("屋顶坡度", " 层高", None, ["层高"]):
        assert ("PARAMETER_INVALID", "/parameters/2/name") in places(mp.build(SPEC, changed(HEIGHT, "name", name))[1])
    assert places(mp.build(SPEC, GOOD + [GOOD[HEIGHT]])[1]) == [("PARAMETER_INVALID", "/parameters/4/name")]


def test_input_shape():
    for inputs in (None, {}, "x"):
        assert places(mp.build(SPEC, inputs)[1]) == [("SCHEMA_INVALID", "/parameters")]
    assert len(mp.build(SPEC, [])[1]) == len(SPEC)
    no_unit = copy.deepcopy(GOOD)
    del no_unit[FLOORS]["unit"]
    assert places(mp.build(SPEC, no_unit)[1]) == [("SCHEMA_INVALID", "/parameters/3")]
    # 调用方不能自带范围来放宽限制
    assert places(mp.build(SPEC, changed(HEIGHT, "maximum", 99999))[1]) == [("SCHEMA_INVALID", "/parameters/2")]
    assert ("SCHEMA_INVALID", "/parameters/0") in places(mp.build(SPEC, [7] + GOOD[1:])[1])


def test_same_values_give_same_digest():
    first, _ = mp.build(SPEC, GOOD)
    second, _ = mp.build(SPEC, list(reversed(changed(FLOORS, "value", 2.0))))
    assert first == second and type(second[FLOORS]["value"]) is int
    assert mp.digest(first) == mp.digest(second)


def test_build_does_not_share_or_change_input():
    inputs = copy.deepcopy(GOOD)
    parameters, _ = mp.build(SPEC, inputs)
    parameters[SPANS]["value"].append(1)
    assert inputs == GOOD


def test_verify_finds_tampering():
    parameters, _ = mp.build(SPEC, GOOD)
    sha = mp.digest(parameters)

    def tampered(i, key, value):
        p = copy.deepcopy(parameters)
        p[i][key] = value
        return places(mp.verify(SPEC, p, sha))

    assert tampered(HEIGHT, "value", 3300) == [("DIGEST_MISMATCH", "/parameters_sha256")]
    assert tampered(HEIGHT, "value", 0) == [("PARAMETER_INVALID", "/parameters/2/value")]
    assert tampered(HEIGHT, "maximum", 9000) == [("PARAMETER_INVALID", "/parameters/2/maximum")]
    assert tampered(FLOORS, "minimum", True) == [("PARAMETER_INVALID", "/parameters/3/minimum")]
    assert tampered(HEIGHT, "kind", "angle") == [("PARAMETER_INVALID", "/parameters/2/kind")]
    assert places(mp.verify(SPEC, parameters[::-1], mp.digest(parameters[::-1]))) == [("PARAMETER_INVALID", "/parameters")]


@pytest.mark.parametrize(
    "i, key, value, field",
    [
        (HEIGHT, "minimum", 0, "/2/minimum"),
        (HEIGHT, "minimum", 5000, "/2/minimum"),
        (HEIGHT, "maximum", float("inf"), "/2/maximum"),
        (HEIGHT, "maximum", 2**60, "/2/maximum"),
        (HEIGHT, "unit", "inch", "/2/unit"),
        (HEIGHT, "kind", "text", "/2/kind"),
        (HEIGHT, "name", "层数", "/3/name"),
        (HEIGHT, "name", "", "/2/name"),
        (FLOORS, "maximum", 4.5, "/3/maximum"),
        (FLOORS, "unit", "mm", "/3/unit"),
    ],
)
def test_bad_spec_is_refused(i, key, value, field):
    spec = copy.deepcopy(SPEC)
    spec[i][key] = value
    assert [e["field"] for e in mp.check_spec(spec)] == [field]
    with pytest.raises(ValueError):
        mp.build(spec, GOOD)


def test_angle_may_be_zero_or_negative():
    spec = [{"name": "旋转", "kind": "angle", "unit": "deg", "minimum": -45, "maximum": 45}]
    for value in (-45, 0, 12.5):
        parameters, errors = mp.build(spec, [{"name": "旋转", "unit": "deg", "value": value}])
        assert errors == [] and contract_errors(parameters) == []
    assert places(mp.build(spec, [{"name": "旋转", "unit": "deg", "value": -46}])[1]) == [("PARAMETER_INVALID", "/parameters/0/value")]


def test_frozen_example_reads_back():
    """契约自带的两个示例变体也能按各自的规格重建，摘要不变。"""
    records = json.loads((CONTRACTS / "examples" / "valid.json").read_text("utf8"))["records"]
    variants = [r for r in records if r["contract"] == "variant"]
    assert len(variants) == 2
    for r in variants:
        spec = [{k: p[k] for k in mp.SPEC_KEYS} for p in r["parameters"]]
        parameters, errors = mp.build(spec, [{k: p[k] for k in mp.INPUT_KEYS} for p in r["parameters"]])
        assert errors == [] and mp.digest(parameters) == r["parameters_sha256"]
        assert mp.verify(spec, r["parameters"], r["parameters_sha256"]) == []


def test_errors_follow_the_contract():
    schema = {"$ref": "https://archflow.invalid/contracts/v1/common.schema.json#/$defs/error"}
    check = Draft202012Validator(schema, registry=contract.REGISTRY)
    errors = mp.build(SPEC, changed(HEIGHT, "value", 0))[1] + mp.build(SPEC, None)[1] + mp.build(SPEC, [])[1]
    errors += mp.build(SPEC, changed(HEIGHT, "unit", "m"))[1]
    for e in errors:
        check.validate(e)


def test_agrees_with_contract_on_random_values():
    """固定种子抽样：本模块接受与否，须和冻结契约对同一数组的判断一致。"""
    rng = random.Random(20261223)
    heights = [0, -1, 2699, 2700, 3000.5, 4500, 4501, "3000", None]
    floors = [0, 1, 2, 2.0, 2.5, 4, 5, None]
    spans = [2399, 2400, 3600, 6000, 6000.1, 0]
    seen = set()
    for _ in range(300):
        inputs = copy.deepcopy(GOOD)
        inputs[SPANS]["value"] = [rng.choice(spans[1:4]) if rng.random() < 0.8 else rng.choice(spans) for _ in range(rng.randint(0, 4))]
        inputs[HEIGHT]["value"], inputs[FLOORS]["value"] = rng.choice(heights), rng.choice(floors)
        raw = [{**{k: s[k] for k in s}, "value": p["value"]} for s, p in zip(SPEC, inputs)]
        accepted = mp.build(SPEC, inputs)[1] == []
        assert accepted == (contract_errors(raw) == []), inputs
        seen.add(accepted)
    assert seen == {True, False}
