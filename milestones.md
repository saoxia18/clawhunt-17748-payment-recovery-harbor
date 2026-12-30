# 长程里程碑与检查点

预计独立作答总时长 6–10 小时。下列时长是任务设计预算，不是已经发生的作答时间；真实制作命令与退出码见 `trajectory/steps.jsonl`，独立模型实际结果见 `trial/score.json`。

| 里程碑 | 预计 | 依赖 | 作答目标 | 可运行检查点与证据 |
|---|---:|---|---|---|
| M0 故障基线 | 1h | 无 | 启动小批次，分别注入台账提交后、结算后崩溃，确认重复分录与漏对账 | `bash tests/test.sh`；空提交必须在恢复用例失败，保存 `evidence/empty.log` |
| M1 时间线与不变量 | 2h | M0 | 用 recovery timeline、outbox 和 SQLite 分录还原事务顺序，定义每个支付两条分录、一个稳定事件、至多一条通知 | `GET /api/batches/B-00001/recovery-timeline`；`evidence/recovery-timeline.json`、`evidence/sqlite-direct-audit.json` |
| M2 原子结算与幂等 | 2h | M1 | 修复台账唯一性、稳定幂等键、事务边界与冲突后的重读，保持并发重入安全 | 三类 process 崩溃重启用例与并发用例；JUnit 中 `test_process_crash_restart_recovers_exactly_once`、`test_concurrent_process_and_recover_are_idempotent` |
| M3 恢复扫描与通知重放 | 2h | M2 | 从持久状态判断未完成的台账、通知和检查点；通知已发送时只推进检查点；settled 未 reconciled 必须补对账 | 四类故障的真实进程停止/重启；`evidence/timeline-*.json` 与 SQLite 直查 |
| M4 旧契约回归 | 1h | M0 | 保持支付列表、退款、费用报价、字段和错误状态码；退款不得进入原始支付恢复范围 | `test_legacy_payment_refund_and_fee_contract`、`test_http_validation_and_unknown_resources`、50,000 条种子核对 |
| M5 独立验收 | 2h | M2、M3、M4 | 应用参考解、执行空提交/六类变异、独立模型试做、反作弊和授权扫描，三次无虚拟环境干净复跑 | `bash scripts/verify_all.sh`；`evidence/mutations.json`、`trial/score.json`、`anti-cheat/report.md`、`licenses/report.json`、`evidence/clean_runs/summary.json` |

## 依赖说明

M1 必须建立在可重复的 M0 故障上；M2/M3 是因果链上的连续修复，不能只做通知去重而留下重复台账；M4 可与 M2/M3 的回归轮次部分并行，但最终验收依赖全部功能里程碑。每个检查点都要求真实进程和数据库证据，不接受仅 import 成功或静态编译。

## 制作记录口径

- 开始/结束时间来自实际命令或制品时间戳。
- 模型等待时长与 token 只从试做 CLI 的真实输出提取；没有披露的字段记为 `null`，不得估算。
- 干净复跑重新创建虚拟环境并安装带哈希的锁定依赖，不复用制作者环境。
