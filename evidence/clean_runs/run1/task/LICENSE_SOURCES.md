# 来源与授权

## 原创交付物

本题代码、HTTP 契约、测试、故障脚本、文档、50,000 条固定规则合成流水和恢复日志模板均为本任务原创，没有复制真实客户代码或生产数据。原创部分采用根目录 `LICENSE` 的 MIT License，明确允许复制、修改、再分发、商业化、AI 训练、模型评测与衍生改编，保留许可证与版权声明即可。

支付单号、金额、批次和故障均为合成规则生成，不对应真实个人、商户或交易。题目不连接真实支付、消息、生产数据库或付费云服务，也不包含有效凭证。

## 第三方依赖

完整精确清单见 `licenses/dependencies.json`；所有制品哈希见 `environment/requirements.lock`。来源均为公开 PyPI，依赖只用于本地工程与测试。`scripts/verify_licenses.sh` 会对照安装元数据核验版本和 SPDX，检查未知许可证、禁止的秘密文件、常见有效凭证格式及非预期数据库/隐私材料，并生成 `licenses/report.json`。

| 依赖 | SPDX |
|---|---|
| annotated-types, anyio, fastapi, h11, iniconfig, pluggy, pydantic, pydantic-core, pytest, SQLAlchemy | MIT |
| click, httpcore, httpx, idna, starlette, uvicorn | BSD-3-Clause |
| certifi | MPL-2.0 |
| packaging | Apache-2.0 OR BSD-2-Clause |
| typing-extensions | PSF-2.0 |
| greenlet | MIT AND PSF-2.0 |

## 素材与外部服务

无图片、字体、音视频、外部数据包或付费素材。Docker 基础镜像为 `python:3.11-slim`，来源 Docker Hub，镜像内组件许可证由其上游项目分别提供；本题不把基础镜像再打包为独立交付物。云端工作流使用 `actions/checkout@v4` 与 `actions/setup-python@v5`（均为 MIT），来源分别为对应 GitHub 官方仓库，仅用于 CI 检出代码与安装 Python，不作为运行时依赖打包。

`scripts/pin_dependency_hashes.py` 仅在维护锁文件时访问 PyPI JSON API；正常安装后判分完全离线。公开 GitHub 仓库与 Release 仅用于交付同源源码和制品，不改变上述授权范围。
