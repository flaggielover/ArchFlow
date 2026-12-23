# R06a · 形态参数

状态：B 线实现，已在云端 Linux 自测，待 A 线复验、负责人签收。**没有运行过 Rhino 或 Grasshopper。**

对应条款 W910-04、用例 UC06。基线为 main `b3605be`，契约为 [IF 1.0.0](../../../contracts/v1/README.md) 的 `variant.parameters`，本包没有改动契约。

通过条件：有效值可读回，非正层高和非整数层数被拒并定位字段。

## 做什么

输入轴网、层高、层数，按一份规格核对，输出契约规定的带单位参数集。R06b 拿这个数组去驱动 GH 定义，并写入 Variant。

|文件|内容|
|---|---|
|`morph_params.py`|三个函数：`build` 校验并生成，`verify` 读回核对，`check_spec` 核对规格|
|`example_spec.json`|示例规格：开间轴距、进深轴距、层高、层数|
|`test_morph_params.py`|自测，含与冻结契约的衔接|

```python
parameters, errors = build(spec, [
    {"name": "开间轴距", "unit": "mm", "value": [3600, 3600, 4200]},
    {"name": "进深轴距", "unit": "mm", "value": [4500, 5100]},
    {"name": "层高", "unit": "mm", "value": 3000},
    {"name": "层数", "unit": None, "value": 2},
])
```

把层高改为 0，`parameters` 为 `None`，`errors` 为：

```json
[{"code": "PARAMETER_INVALID", "field": "/parameters/2/value", "message": "须大于 0", "stage": "validate", "retryable": false}]
```

## 为什么这样设计

**已有契约，为什么还要这一层。** 契约检查遇到层高为 0 时，只能指到第几个参数，报的是笼统的格式错误。界面需要知道是哪个字段、为什么错，所以这里逐项判断，数组还会指到第几跨。

**范围写在规格里，不由填写者提交。** 契约把上下限和数值存在同一条记录中，只检查数值是否落在记录自带的范围内。如果范围也由填写者提交，把上限改大就能绕过限制。这里的输入不接受 `minimum` 和 `maximum`，`verify` 还会核对已保存的范围没有被改过。

**单位不符直接拒绝，不自动换算。** 契约比较两个变体时，3000 mm 和 3 m 会被当成改动。固定单位能避免误报，也不会悄悄改掉填写的数。界面若要支持换算，应在提交前完成并让人看到。

**输出按规格的顺序排列。** 摘要对数组顺序敏感。固定顺序后，同一组参数无论先填哪项，摘要都相同。层数写成 2.0 时存为 2，两者在 JSON 中是同一个数。

**有错就不产出。** 一次列出全部错误，但不返回只对了一半的参数，避免下游误用。

## 核对方法

在仓库根目录运行，Python 3.12 以上：

```bash
pip install jsonschema==4.26.0 rfc8785==0.1.4 pytest==9.2.0
python -B -m pytest -q -p no:cacheprovider packages/B/R06a
```

|通过条件|对应测试|
|---|---|
|有效值可读回|`test_valid_values_read_back`、`test_frozen_example_reads_back`|
|非正层高被拒并定位|`test_bad_height_is_located`|
|非整数层数被拒并定位|`test_bad_floor_count_is_located`|
|与冻结契约判断一致|`test_agrees_with_contract_on_random_values`，固定种子抽 300 组|

2026-12-23 在 Linux、Python 3.13.18 上 66 项全部通过。“读回”指存成 JSON 再读出并核对摘要，不是从 GH 读回，后者属于 R06b。

## 已知缺口

- 示例规格的范围沿用契约示例，**不是设计规范或已核实的定义范围**。真实 GH 定义确定后须换成它自己的规格。
- 只核对单个参数，不核对组合限制，例如层高乘层数的总高。需求没有给出这类规则，契约也没有存放位置。
- 轴网用两个方向的轴距表示，限于正交轴网。
- Windows 上还没有复跑。
