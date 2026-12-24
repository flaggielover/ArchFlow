# R05a · 边缘条件图

状态：B 线离线实现，已在云端 Linux 自测，待 A 线在 Windows 复算。**输入全是自制图，没有真实导图，不是 R05a 的正式验收。**

对应条款 W910-02、用例 UC05。基线 main `759b4ba`，契约 [IF 1.0.1](../../../contracts/v1/README.md)，算法约定取自 [PX](../../../docs/management/Phase-02-PoC-Supplement.md)“条件图规则”。未改动契约和 A 线文件。

通过条件：调整阈值可重算，条件与输入逐像素对齐且可叠显。目前只在自制夹具上满足。

## 用法

```python
from packages.B.R05a import edge
r = edge.extract(view, original, normalized, normalized_png, edge.PX_CANNY, ids)
errors = edge.recheck(r["control"], r["control_asset"], r["control_png"], view, original, normalized, normalized_png)
png = edge.overlay(normalized_png, r["control_png"])
```

`view` 是 R04a/b 产出的 `source_view`，`original` 和 `normalized` 是导图原件与归一图的归档记录，`ids` 含 `control_id`、`asset_id`、`created_at`。全部是纯函数，不读写文件，不联网。

`extract` 返回 `control`、`control_asset`、`control_png`、`mask_png`、`params`、`errors`、`pending`。有错误时前五项为 `None`。`pending` 只供 R05b 使用，这里总是空。

## 规则

- **算法。** 归一图转灰度后做 OpenCV Canny。PX 三臂固定为 100/200、孔径 3、L1 梯度。边缘为 255，其余为 0。
- **留边。** 只对有效内容计算，留边填 0。若连留边一起算，内容边界会多出一圈假边。
- **掩膜。** 有效内容为 255，留边为 0，尺寸与归一图相同。IF 没有掩膜的字段和文件角色，所以单独返回字节，像素摘要写进 `params`。
- **参数摘要。** `params` 含阈值、灰度方法、归一参数和掩膜摘要，`params_sha256` 按 RFC 8785 计算。请把 `params` 一并保存，IF 只存摘要。
- **阈值。** 低阈值须小于高阈值。两值颠倒时 OpenCV 会自行交换，记录就与实际不符，所以直接拒绝。
- **重算。** 按记录里的阈值重算，比较像素和参数摘要，不比较 PNG 文件摘要。OpenCV 版本写在 `processor`，版本不同但像素相同仍算一致。
- **检不出边缘不报错。** 全黑图是合法结果，能否入组由 R05c 判断。

## 拒绝的错配

|情况|错误码|
|---|---|
|源视图未核验（`pending`、`rejected`）|`STATE_INCONSISTENT`|
|原件或归一图属于另一视图|`CONTROL_MISMATCH`|
|文件与记录、原件与登记摘要不符|`DIGEST_MISMATCH`|
|归一参数不符合 R04a 的取整规则，裁切越界，归一图的留边位置不对|`TRANSFORM_INVALID`|
|跨项目|`PROJECT_MISMATCH`|
|原件或归一图无许可、已到期或撤回|`AUTH_DENIED`|

撤回后不能再生成新条件图。`recheck` 按记录当时的时间判断，所以旧记录仍可核对。

## 共用部分

`packages/B/R04a/control.py` 由 R05a 和 R05b 共用，包括视图核对、记录生成和重算比对。它是单独一个提交，两个分支都含同一提交，按任意顺序合并都不会冲突。

## 核对方法

仓库根目录，使用 CI 锁定环境：

```bash
python -B -m pytest -q -p no:cacheprovider packages/B/R05a
```

2026-12-24 在 Linux、Python 3.13.18、OpenCV 5.1.0 上 35 项通过，产出的记录也交给 `check.py` 核过。

W710-Prep 的 `edge-depth.csv` 用的是相邻像素差，不是 Canny，按其说明不用来验收本包。

## 仍待核实

1. 真实导图的叠显，由 A 线在取得获准的标准图后人工核对窗角和门洞。
2. 阴影、纹理和文字会产生伪边，本包不处理。
3. 100/200 是否适合真实导图。PX 要求首轮不改。
4. Windows 与 Linux 的像素是否一致。
