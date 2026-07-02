# 纯声纹 CAM++ 数据库文档

本文档对应 demo 版 `voice_only` 服务和 `docs/postgresql_pgvector_voice_only_camplus.sql`。

## 数据库类型

```text
PostgreSQL + pgvector
```

CAM++ ONNX 输出 192 维 speaker embedding，因此向量字段使用：

```sql
vector(192)
```

## 表结构

### voiceprint.voiceprint_templates

active 声纹模板表。

用途：

- 保存当前可用于验证的声纹模板。
- `/api/topk-check` 查询该表做 active 模板 TopK 查重。
- `/api/verify` 查询该表做 1:1 声纹验证。

关键字段：

| 字段 | 说明 |
| --- | --- |
| `id` | 模板 ID。 |
| `user_id` | 业务用户 ID。 |
| `appid` | 业务应用 ID。 |
| `order_id` | 兼容旧字段，demo 写入空字符串。 |
| `embedding` | `vector(192)`，当前 active 声纹模板。 |
| `model_name` | 默认 `campplus_onnx`。 |
| `embedding_dim` | 默认 192，并由 check 约束限制。 |
| `is_active` | 是否当前生效。 |

关键索引：

```sql
CREATE UNIQUE INDEX IF NOT EXISTS uq_voiceprint_templates_active_user
    ON voiceprint.voiceprint_templates (user_id)
    WHERE is_active;

CREATE INDEX IF NOT EXISTS idx_voiceprint_templates_embedding_hnsw
    ON voiceprint.voiceprint_templates
    USING hnsw (embedding vector_cosine_ops);
```

### voiceprint.voiceprint_enrollments

注册审计表。

demo 版 `/api/enroll` 会写入该表，并保存本次注册音频提取出的 embedding。

关键字段：

| 字段 | 说明 |
| --- | --- |
| `id` | 注册流水 ID。 |
| `user_id` | 业务用户 ID。 |
| `appid` | 业务应用 ID。 |
| `order_id` | 兼容旧字段，demo 写入空字符串。 |
| `embedding` | `vector(192)`，本次注册音频的声纹向量。 |
| `template_id` | 可关联 active 模板 ID。 |
| `enrolled` | 本次注册是否成功。 |
| `voiceprint_backend` | 声纹模型后端。 |
| `source_audio_uri` | 原始音频文件名或路径。 |
| `model_audio_uri` | 转换后的模型音频文件名或路径。 |
| `reasons` | 失败原因数组。 |

关键索引：

```sql
CREATE INDEX IF NOT EXISTS idx_voiceprint_enrollments_embedding_hnsw
    ON voiceprint.voiceprint_enrollments
    USING hnsw (embedding vector_cosine_ops)
    WHERE embedding IS NOT NULL;
```

注意：该索引要求 `embedding` 必须是固定维度 `vector(192)`。如果列是无维度 `vector`，建索引会报：

```text
ERROR: column does not have dimensions
```

修复：

```sql
ALTER TABLE voiceprint.voiceprint_enrollments
  ALTER COLUMN embedding TYPE vector(192)
  USING embedding::vector(192);
```

### voiceprint.voiceprint_verifications

验证审计表。

用途：

- 保存每次 `/api/verify` 的验证结果。
- 记录是否通过、声纹分数、阈值、失败原因。

关键字段：

| 字段 | 说明 |
| --- | --- |
| `id` | 验证流水 ID。 |
| `user_id` | 业务用户 ID。 |
| `appid` | 业务应用 ID。 |
| `order_id` | 兼容旧字段，demo 写入空字符串。 |
| `template_id` | 验证时使用的 active 模板 ID。 |
| `passed` | 是否通过验证。 |
| `voiceprint_match` | 声纹是否匹配。 |
| `voiceprint_score` | 声纹相似度。 |
| `voiceprint_threshold` | 当前通过阈值。 |
| `reasons` | 失败原因数组。 |

## 当前 demo 代码与表的关系

| 接口 | 读取 | 写入 |
| --- | --- | --- |
| `POST /api/enroll` | 无模板读取 | `voiceprint_enrollments`，包含 `embedding` |
| `POST /api/topk-check` | `voiceprint_templates.embedding` | 不写入 |
| `POST /api/verify` | `voiceprint_templates.embedding` | `voiceprint_verifications` |

当前 demo 版 `/api/enroll` 不写 `voiceprint_templates`。如果希望注册后立刻可验证，需要额外写入 active 模板，或调整代码调用 `save_voiceprint()`。

## 老库迁移

```sql
ALTER TABLE voiceprint.voiceprint_templates
  ADD COLUMN IF NOT EXISTS appid TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS order_id TEXT NOT NULL DEFAULT '';

ALTER TABLE voiceprint.voiceprint_enrollments
  ADD COLUMN IF NOT EXISTS appid TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS order_id TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS embedding vector(192);

ALTER TABLE voiceprint.voiceprint_enrollments
  ALTER COLUMN embedding TYPE vector(192)
  USING embedding::vector(192);

ALTER TABLE voiceprint.voiceprint_verifications
  ADD COLUMN IF NOT EXISTS appid TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS order_id TEXT NOT NULL DEFAULT '';

CREATE INDEX IF NOT EXISTS idx_voiceprint_enrollments_embedding_hnsw
ON voiceprint.voiceprint_enrollments
USING hnsw (embedding vector_cosine_ops)
WHERE embedding IS NOT NULL;
```

## 自检 SQL

确认字段：

```sql
SELECT table_name, column_name, udt_name, is_nullable, column_default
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

确认注册流水 embedding 索引：

```sql
SELECT schemaname, tablename, indexname, indexdef
FROM pg_indexes
WHERE schemaname = 'voiceprint'
  AND tablename = 'voiceprint_enrollments'
  AND indexname = 'idx_voiceprint_enrollments_embedding_hnsw';
```

确认 embedding 维度是否固定：

```sql
SELECT atttypmod
FROM pg_attribute
WHERE attrelid = 'voiceprint.voiceprint_enrollments'::regclass
  AND attname = 'embedding';
```

`atttypmod` 不应为 `-1`。
