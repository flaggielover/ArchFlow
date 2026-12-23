# LOG · 实验台账提案 v0.1

2026-12-23 · A 制作，B 复核。交 IF 讨论，供 [UC01、UC05、UC12、UC23、UC24](../../../docs/requirements/Use-Cases.md) 消费。仅含空表，不计为 R12a 或实测。三表用 UTF-8、LF，日期带时区，时长毫秒，显存 MiB，费用用十进制加币种。原件、请求正文、许可与带身份的索引存本地隔离区。入库仅用匿名标识与脱敏汇总。

1. [样本表](samples.csv)用 sample_id 唯一标识。同一原件的裁剪、变体与增强沿用 family_id，整族只进一个 split（development、held_out）。原图与标准图各存 SHA-256。source_view_ref 引用相机、变换及宿主记录。授权记录须覆盖用途、时效、外发和撤回，失效冻结派生使用，撤回按许可处置，保留非识别性计数和原因。
2. [批次表](batches.csv)在执行前冻结。batch_id 唯一，repeat_of 仅指已存在的前批，重做使用新号。protocol_ref 锁定版本、计划臂、每臂次数、指标及排除规则。brief_ref 固定字段与编译快照。受控批次 env_ref 记录 OS、驱动、GPU、依赖锁和执行位置。config_ref 保存共享参数、卸载模式、分辨率、调度器和代码 SHA。运行引用均为不可变版本及摘要。受控比较更换底模、环境或共用设置必须重建整组。
3. [尝试表](attempts.csv)中 attempt_id 全局唯一，run_id 对应一项计划任务，retry_of 串联前次失败。按事件号追加，不覆盖原行。以 (attempt_id,event_no) 去重，迟到回执保留事件但不变更胜出结果。mode 取 real、simulation、diagnostic，分开统计。arm 记录工具或 none、canny、depth。model_ref 锁完整 ID 与 revision，control_ref 关联条件图、权重及源摘要。params_ref 分开请求、有效、默认、不支持字段与服务返回版本。seed 未暴露时留空并写 missing_reason，不填零。
4. 以 IF 的 Run 状态映射为唯一裁决来源。建议 planned、queued、running、pending_review、succeeded、failed、cancelled，资格阻塞另记 blocked，重试另建尝试。失败保留阶段、原因与脱敏证据引用；超时未结算不释放费用预留。成功须有输出摘要、耗时和凭证。显存分别记录运行前空闲、框架分配峰值、保留峰值与设备峰值；不可观测写原因。operator、reviewer 为不同角色，不存姓名。缺失非适用项用空字段和原因区分。
5. 分母同时报告预注册任务数、被阻塞数、实际发出的唯一任务数、实际尝试数、成功任务数与有效输出数。任务成功率按成功任务除以已发任务，失败尝试率按最终失败尝试除以已发尝试，另报超时事件、待核与取消数。零分母写未测。迟到、重复回执不增加尝试数，重试不抹除原失败。质量统计仅在同组可比较有效输出上做，同时报告缺测。模拟与 384 诊断不补真实组。

## 批次与回执裁决

- controlled 受控对照。批次与每条尝试的 env_ref 必须相同。三臂同环境同底模，仅改变预先允许的控制变量。正例为同一台机器同一组的无控制、边缘与深度各冷、热一次。仅把深度臂换到云端则拒绝。
- tool_comparison 工具横评。批次 env_ref 留空，每次尝试必填各自环境。组内锁样本版本、同源图、简报和实际共同提示。允许云端编辑与本机 SDXL 并列，各自保留服务版本可见性和不可比参数，仅作工具描述。换源、不同提示、同一模型重复充数或模拟混入则拒绝。R01b、R17d 至少两种真实工具有有效结果才计通过。
- run_phase 取 cold、warm、unobserved，冷暖未知须说明。output_valid 为 true、false 或留空待核，validity_reason 记录判定依据。成功但空白的输出无效，不计有效输出。
- IF 待签收的映射依据为 [任务状态](https://github.com/flaggielover/ArchFlow/blob/93f931ef7e4de2b1c6e005076548f190c49f16c6/packages/B/R15a/Architecture.md)。外部超时仍待核，禁止重复发起。未重试且无胜出结果时，迟到成功须归原尝试，经任务端核验后仅发布一次。取消须确认已停止，本地中断记 failed 并写 interrupted，远端中断转待核。既有胜出、已取消或已被替代的尝试仅追加回执，不改有效版本。

## 签收前纸面检查

把同一 family 分到两个 split、换同尺寸错源条件图、把重试指向其他 run、缺失固定版本、用同一角色自审、将受控对照的本地和云端臂混组，均应拒绝。重放需从一次 attempt 反查批次、样本、授权、版本和制品。IF 还需约定撤回事件、重试幂等键及并发回执裁决。以上为验收要求，尚无运行记录。
