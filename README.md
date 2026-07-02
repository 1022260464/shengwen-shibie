# 声纹识别项目文档入口

本仓库当前保留两套相互独立的业务项目代码。请按业务路线阅读对应文档，不要把两套接口、模型和数据库结构混用。

文档总入口：

- [`docs/index.md`（文档总入口）](docs/index.md)

## 项目一：纯声纹识别服务

当前主线项目。

适用场景：

- 业务方只传入 `user_id + 音频文件`。
- ASR、随机数字校验、活体等逻辑由外部系统处理。
- 本服务负责声纹注册、声纹提取、注册前全库相似声纹查重、声纹比对、验证流水落库。

核心技术：

- 后端：`voice_only.main:app`
- 声纹模型：CAM++ ONNX
- embedding 维度：192
- 数据库：PostgreSQL + pgvector，使用 `user_id` 索引做 1:1 验证，使用 HNSW 做注册前 TopK 查重。
- 前端测试页：Vue 测试台的 `纯声纹` 模式

文档：

- [`voice_only_camplus_project.md`（纯声纹项目说明）](docs/voice_only_camplus_project.md)
- [`voice_only_camplus_api.md`（纯声纹接口文档）](docs/voice_only_camplus_api.md)
- [`voice_only_camplus_operations.md`（纯声纹运维说明）](docs/voice_only_camplus_operations.md)
- [`voice_only_camplus_database.md`（纯声纹数据库说明）](docs/voice_only_camplus_database.md)
- [`voice_only_camplus_pgvector_100k_test_report.md`（10 万用户 pgvector 测试报告）](docs/voice_only_camplus_pgvector_100k_test_report.md)
- [`voice_only_camplus_pgvector_1m_lookup_test_report.md`（100 万用户 pgvector 1:1 查询测试报告）](docs/voice_only_camplus_pgvector_1m_lookup_test_report.md)
- [`voice_only_camplus_pgvector_1m_topk_test_guide.md`（100 万用户 pgvector TopK 查重测试说明）](docs/voice_only_camplus_pgvector_1m_topk_test_guide.md)
- [`postgresql_pgvector_voice_only_camplus.sql`（纯声纹建表脚本）](docs/postgresql_pgvector_voice_only_camplus.sql)
- [`voiceprint_model_reference.md`（声纹模型选型参考）](docs/voiceprint_model_reference.md)

## 项目二：完整挑战验证服务

早期 MVP 项目，作为完整防重放方案保留。

适用场景：

- 后端生成随机数字 challenge。
- 用户朗读越南语数字。
- Whisper ASR 校验朗读内容是否等于 challenge。
- WeSpeaker 提取声纹并做 1:1 比对。
- 可选 TTS 生成测试语音。

核心技术：

- 后端：`app.main:app`
- ASR：Whisper 越南语识别
- 声纹模型：WeSpeaker english/VoxCeleb 预训练模型
- embedding 维度：256
- 测试能力：challenge、TTS、注册、验证
- 前端测试页：Vue 测试台的 `完整挑战` 模式

文档：

- [`full_challenge_project.md`（完整挑战项目说明）](docs/full_challenge_project.md)
- [`full_challenge_api.md`（完整挑战接口文档）](docs/full_challenge_api.md)
- [`full_challenge_operations.md`（完整挑战运维说明）](docs/full_challenge_operations.md)
- [`postgresql_pgvector.sql`（完整挑战建表脚本）](docs/postgresql_pgvector.sql)

## 快速选择

| 需求 | 使用项目 | 启动后端 |
| --- | --- | --- |
| 只做声纹，入参只有 user_id 和音频，同时要判断是否同一真实人重复注册 | 纯声纹识别服务 | `.\scripts\start-voice-only.ps1` |
| 要随机数字、防重放、ASR 校验 | 完整挑战验证服务 | `uvicorn app.main:app --host 0.0.0.0 --port 8000` |
| 前端测试纯声纹 | Vue 测试台选择 `纯声纹` | `.\scripts\start-frontend.ps1` |
| 前端测试完整挑战 | Vue 测试台选择 `完整挑战` | `.\scripts\start-frontend.ps1` |

## 目录说明

| 路径 | 归属 | 说明 |
| --- | --- | --- |
| `voice_only/` | 纯声纹项目 | 只处理声纹注册和验证。 |
| `app/` | 完整挑战项目 | challenge、ASR、TTS、声纹完整 MVP。 |
| `frontend/` | 共用测试前端 | Vue 3 + Vite，支持两种模式切换。 |
| `docs/` | 文档 | 两套项目文档和数据库脚本。 |
| `scripts/start-voice-only.ps1` | 纯声纹项目 | 启动纯声纹后端。 |
| `scripts/start-frontend.ps1` | 共用测试前端 | 启动 Vue 测试台。 |
| `scripts/download-campplus-model.ps1` | 纯声纹项目 | 下载 CAM++ ONNX 模型。 |

## 注意

- 两套项目的数据库表结构不同：纯声纹是 `vector(192)`，完整挑战是 `vector(256)`。
- 两套项目的接口不同：纯声纹没有 challenge_id；完整挑战验证需要 challenge_id。
- 两套项目的模型不同：纯声纹使用 CAM++ ONNX；完整挑战使用 WeSpeaker。
- 纯声纹项目里，`user_id` 是业务账号标识；声纹唯一性通过 pgvector TopK 相似搜索和阈值判断实现，不是数据库普通 `UNIQUE` 约束。
- 切换模型或 embedding 维度后，历史声纹模板通常不能直接混用，需要重新注册或做模型版本隔离。
