# R03c · 本机候选校对

接收 [R03b](../R03b/README.md) 的原件和标记层。仅限独立盲标已经完成、获准本机复核的原图，不能用于收集盲标。调用方须核对授权、项目、操作者和期限。不得把页面、图片或操作记录上传至外部服务。本包不修改 IF。

## 操作

从仓库根目录使用工程锁定的 Python 运行。仅在人确认单幅后显式传入选项。输入和输出均为可信本地路径，输出为新文件。

```sh
python -B -m packages.A.R03c --single-view drawing.png result/markers.json review.html
python -B -m packages.A.R03c --single-view drawing.png result/markers.json final.json --receipt review-record.json
python -B -m pytest -q -p no:cacheprovider packages/A/R03a packages/A/R03b packages/A/R03c
```

第一次调用生成独立页面，内含原图的灰度像素和软件候选。用 Edge 离线打开，按图框或列表选择。逐项填写理由，选择接受、改写或驳回。每次改写只能换为不同的既有要素类型，不改变原图和位置。误操作可在列表中重新选择并再次记录。全量完成后点击导出，保存 JSON。第二次调用用实际保存的文件名替代示例中的 review-record.json，生成确认清单。退出码 2 表示失败，忽略未完成文件。

## 范围与验证

回放重新计算原图、候选与版本，核对摘要、顺序、动作和值、理由和覆盖。清单保留每个软件原值、按序历史及最后选择。驳回的人工作用值为空，不能用驳回抹去原值。记录最多 512 次，理由为单行 1–240 字。未导出前关闭页面会丢失本次操作，离线保存的页面应按源图同等级保管。

规则检查不证明身份或历史从未被编辑，也不代表人工真值裁定。用于软件测试的合成回执不能计作人工复核。未提供坐标重绘、自动填答或云端存储。弃判或缺候选的图不能生成空的通过记录。
