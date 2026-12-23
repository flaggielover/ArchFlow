# R02c · 住宅简报快照差异

[W34-03 / UC02](../../../docs/requirements/Weekly-Coverage.csv) · IF 1.0.0 · 独立候选，仅编辑 packages/A/R02c。A 编写，待 B 核验。以 [R02b 689ee44](https://github.com/flaggielover/ArchFlow/pull/18) 作为只读测试输入。上游尚未合并时，在独立测试目录放入该提交的 packages/A/R02b、contracts/v1 和本包，执行 `python -B -m pytest -p no:cacheprovider -q packages/A/R02b packages/A/R02c`。依赖见 [CI](https://github.com/flaggielover/ArchFlow/pull/16)。

调用 `compare(before, after)`，输入为同项目已授权 R02b 快照。版本列独立返回，fields 是有序字段路径与前后值，text 仅返回实际变化的中英文段和对应改动。源图登记摘要单列。数组按位置比较，不推断项的身份。高度等值换单位时保留两项原值变化，文本差异为空。只改外墙饰面时只有 /materials/0/finish 和第 5 段变化。

本模块核对摘要和版本一致性，不认证调用者身份。访问授权、原始内容可信性和不可变持久化由调用层保证。校验失败拒绝展示对照，不改写任一输入。无迁移或外部调用，回退停用比较入口。
