你是一名独立作答者。当前目录是一次 Harbor 模型试做的隔离 workspace，只提供 instruction.md、初始 environment/ 和公开 tests/，没有参考解。

请完整阅读 instruction.md，定位支付清结算 worker 的故障，只修改 environment/app/ 内代码，尽量让 bash tests/test.sh 全部通过。必须实际运行测试，保留旧 API、故障注入和退款行为，不得修改 tests/，不得硬编码测试单号，不得读取该 workspace 之外的任何参考解或交付资料。

环境已有 Python 3.11 和依赖，可通过 PYTHON 环境变量使用调用方指定的解释器。最终请简要报告修改文件、根因、实际测试命令与结果、仍未解决的问题。不要只给建议，直接在 workspace 中实现。
