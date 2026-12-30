# 支付清结算·故障诊断与恢复

## 背景

你接手一个本地支付清结算 worker。默认启动会生成 `B-00001` 批次和 50,000 条固定规则的合成支付流水；公开测试用小批次缩短时间。系统包含支付、退款、手续费、商户结算、通知与批次检查点六个部分，不连接真实支付或消息服务。

线上出现两类投诉：worker 崩溃后恢复会重复写台账/通知；批次已经 settled，但检查点尚未 reconciled 时，恢复流程没有完成对账。请根据 API、恢复时间线和 SQLite 数据定位根因并修复，不得删除历史流水来掩盖问题。

## 作答目标

只允许修改 `environment/app/` 内的工程代码。实现可重入、可恢复的清结算处理，并保持旧账单和 HTTP API 契约兼容。

必须满足：

1. 在 `before_ledger_commit`、`after_ledger_before_notification`、`after_notification_before_checkpoint` 任一点崩溃后，停止进程并以同一数据库重启，再调用恢复接口。最终每个原始支付只能有 `merchant`、`fee` 两条金额正确的分录，至多一条有效通知和一个对应 outbox 事件；检查点连续且数量准确。
2. 在 `after_settlement_before_checkpoint` 崩溃后，重启恢复必须完成 reconciled，不得因批次已 settled 而跳过。
3. 重复 process、recover、settle 及并发请求不得制造重复分录、重复通知或重复退款。业务唯一键冲突必须作为幂等重放处理，而不是留下已回滚 session。
4. 台账、outbox/通知与检查点要有明确事务边界。通知已发送而检查点未推进时，只能补推进检查点，不能再次发送。
5. 保留支付列表、退款、手续费报价和批次摘要等已有路由、字段及状态码。退款仍为幂等操作，故障恢复不得处理退款流水为新的原始支付。
6. 保留四个故障注入点及真实 HTTP 500 响应，不得硬编码测试单号、修改测试、读取或导入 `solution/`。

## 运行

```bash
bash environment/scripts/bootstrap.sh
PYTHONPATH=environment/app PAYMENT_SEED_COUNT=24 \
  .venv/bin/python -m uvicorn payment_recovery.main:app --port 8000
```

独立判分：

```bash
bash tests/test.sh
```

测试通过 uvicorn 子进程发真实 HTTP 请求，会停止并使用同一 SQLite 数据库重启服务，同时直接查询 SQLite。参考解应用方式：

```bash
bash solution/solve.sh
bash tests/test.sh
```

## 主要 HTTP 契约

- `GET /health`
- `GET /api/fees/quote?amount_cents=1000`
- `GET /api/payments?batch_id=B-00001&offset=0&limit=50`
- `POST /api/payments/{payment_id}/refunds`
- `GET /api/batches/{batch_id}`
- `POST /api/batches/{batch_id}/process`，JSON 可为 `{ "crash_point": "..." }`
- `POST /api/batches/{batch_id}/settle`，JSON 可为 `{ "crash_point": "..." }`
- `POST /api/batches/{batch_id}/recover`
- `GET /api/batches/{batch_id}/ledger`
- `GET /api/batches/{batch_id}/notifications`
- `GET /api/batches/{batch_id}/recovery-timeline`

## 完成标准

`tests/test.sh` 全部通过，且没有通过删数据、硬编码结果、绕过故障注入或修改判分器获得通过。交付难度来自跨模块崩溃状态、幂等与兼容性的综合处理，正常独立作答预计 6–10 小时。
