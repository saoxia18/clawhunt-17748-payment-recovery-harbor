# Payment Recovery Harbor Task

原创的支付清结算故障诊断与恢复题包。初始工程故意包含崩溃恢复缺陷；`solution/` 是独立参考解，公开判分器不会导入它。

## 快速开始

```bash
bash environment/scripts/bootstrap.sh
bash tests/test.sh                 # 空提交：预期失败
bash solution/solve.sh
bash tests/test.sh                 # 参考解：预期全部通过
```

完整说明见 `instruction.md`，长程拆解见 `milestones.md`，第三方来源与授权见 `LICENSE_SOURCES.md`。所有支付数据均为固定规则生成的合成数据，不需要真实账号、凭证、GPU 或外部服务。

## 目录

- `environment/`：FastAPI + SQLAlchemy + SQLite 初始工程与锁定依赖
- `solution/`：参考修复与应用脚本
- `tests/`：真实 HTTP、进程重启、SQLite 直查和测试完整性校验
- `trial/`：一次独立模型试做的真实提示、输出与结果
- `evidence/`：判分、恢复时间线、变异矩阵与干净复跑证据
- `anti-cheat/`：空实现、部分实现、硬编码与测试篡改审计
- `trajectory/`：实际执行命令记录

本仓库代码、测试和合成素材按 `LICENSE_SOURCES.md` 说明授权，可用于 AI 训练、评测与改写。
