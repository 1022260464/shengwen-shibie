# 纯声纹 CAM++ Demo 项目说明

本文档描述 `voice_only` demo 服务的当前实现。

## 服务入口

```text
voice_only.main:app
```

启动示例：

```powershell
uvicorn voice_only.main:app --host 0.0.0.0 --port 8000
```

## 核心能力

- 使用 CAM++ ONNX 提取 192 维声纹 embedding。
- `/api/enroll` 保存注册音频、模型音频和注册流水。
- demo 版 `/api/enroll` 会把本次注册 embedding 写入 `voiceprint_enrollments.embedding`。
- `/api/topk-check` 使用当前上传音频在 active 模板表 `voiceprint_templates` 中做 TopK 查重。
- `/api/verify` 读取 `voiceprint_templates` 中指定 `user_id` 的 active 模板并做 1:1 比对。

## 目录说明

| 路径 | 说明 |
| --- | --- |
| `voice_only/main.py` | FastAPI 入口，提供 `/health`、`/api/enroll`、`/api/topk-check`、`/api/verify`。 |
| `voice_only/storage.py` | SQLite/PostgreSQL 存储实现。 |
| `voice_only/voiceprint.py` | CAM++ ONNX 推理、embedding 提取、cosine similarity。 |
| `voice_only/config.py` | 纯声纹服务配置。 |
| `docs/postgresql_pgvector_voice_only_camplus.sql` | 192 维 pgvector 建表和迁移脚本。 |

## 接口流程

### 注册 `/api/enroll`

```text
POST /api/enroll
  -> 校验 user_id、appid、audio
  -> 保存原始音频
  -> 转换为 16kHz 单声道 WAV
  -> CAM++ ONNX 提取 192 维 embedding
  -> 插入 voiceprint_enrollments 审计记录，并保存 embedding
  -> 返回 enrolled=true/false
```

注意：当前 demo 版注册接口不写入 `voiceprint_templates`。如果业务要求注册后立即成为 active 模板，需要改成同时调用 `save_voiceprint()`，或由外部流程写入模板表。

### 查重 `/api/topk-check`

```text
POST /api/topk-check
  -> 校验 user_id、appid、audio
  -> 保存并转换音频
  -> 提取 192 维 embedding
  -> 查询 voiceprint_templates active 模板 TopK
  -> 根据 duplicate_threshold 返回候选和 reasons
```

### 验证 `/api/verify`

```text
POST /api/verify
  -> 校验 user_id、appid、audio
  -> 查询 voiceprint_templates 中该 user_id 的 active 模板
  -> 保存并转换验证音频
  -> 提取当前音频 embedding
  -> 与 active 模板 embedding 计算 cosine similarity
  -> 写入 voiceprint_verifications 审计记录
  -> 返回 passed、voiceprint_score、reasons
```

## 数据库表

| 表 | 用途 |
| --- | --- |
| `voiceprint.voiceprint_templates` | active 声纹模板表，保存 `embedding vector(192)`，供验证和 TopK 查重使用。 |
| `voiceprint.voiceprint_enrollments` | 注册审计表，demo 版保存每次注册的 `embedding vector(192)`。 |
| `voiceprint.voiceprint_verifications` | 验证审计表。 |

## 字段约定

- 前端只需要传 `user_id`、`appid`、`audio`。
- 后端兼容接收 `app_id`。
- 前端不需要传 `order_id` 或 `orderid`。
- demo 代码为了兼容旧表结构，写库时内部传 `order_id=""`。

## 部署注意

- 线上 Python 3.9 需要避免 `str | None` 这类 Python 3.10 类型写法，或安装 `eval_type_backport`。
- 服务器需要可用 ffmpeg。项目可通过 `imageio-ffmpeg` 提供 ffmpeg，但 `.runtime/ffmpeg` 在 Linux 上必须有执行权限。
- PostgreSQL 表里的向量列必须是 `vector(192)`，否则 HNSW 索引会报 `column does not have dimensions`。

## 快速检查

```sql
SELECT table_name, column_name, udt_name
FROM information_schema.columns
WHERE table_schema = 'voiceprint'
  AND table_name IN (
      'voiceprint_templates',
      'voiceprint_enrollments',
      'voiceprint_verifications'
  )
  AND column_name IN ('appid', 'order_id', 'embedding')
ORDER BY table_name, column_name;
```

```sql
SELECT schemaname, tablename, indexname, indexdef
FROM pg_indexes
WHERE schemaname = 'voiceprint'
  AND tablename = 'voiceprint_enrollments'
  AND indexname = 'idx_voiceprint_enrollments_embedding_hnsw';
```
