# R02b · 住宅提示词编译

[W34-03](../../../docs/requirements/Weekly-Coverage.csv) · UC02 · A 编写，B 复核。基准 b3605be，输入 [R02a](../R02a/README.md) 81edfdd 和 [IF 1.0.0](../../../contracts/v1/README.md)。使用 CI 中的 Python、jsonschema、rfc8785 与 pytest。在根目录执行 `python -B -m pytest -p no:cacheprovider -q packages/A/R02b`。

- `compile_brief(brief, capability)` 接收完整 IF DesignBrief 与 Capability。字段名遵循冻结版，使用 source_view_id。带源图时调用者必须先核授权并提供同项目 source 和实际原件 asset_sha256。本版有意收紧，已绑定视图的类型和投影未知时须先补核，原相机缺失时不能锁定，绑定源图不推定任务已授权。
- 返回带字段路径和四组版本标识的独立快照。prompt 匹配 Run 的提示结构，正负文本分别保存。编译器 1.0.1 使用 zh-2，orthographic 显示为平行投影，透视和正投影按样例组词，非显式相机写“沿用原相机”或“未指定相机”，不补内参。保留项列表为空时省略该段，avoid 只进负提示。错误抛出 InvalidBrief，problems 为字段路径到补全建议的映射。
- 英文须由调用者传入已确认的 en-1 全部分段、对应中文段的 RFC 8785 摘要和确认标志。标点包含在英文段内，空格连接。核签身份及译词表一致性由人工审批流程负责。示例测试只验证快照，不代表人已批准译稿。replay 需同时提供历史能力、原始引用及当时译稿，编译器或摘要不符即拒绝。
- 该模块只编译草稿。排队前单独调用 check_lengths 并传入 segments=snapshot["segments"] 以逐段定位超限位置，按分词器和修订号注入已核验的 token ID 函数。长度检查结果由调用方写入 Run，不能以未测数组报告通过。测试用定长序列仅核分支，未下载分词器，未运行真实模型。自由文本语义冲突仍须人工确认。
- 无外部调用或数据库写入。回退时停用本包，保留历史版本及其摘要。
