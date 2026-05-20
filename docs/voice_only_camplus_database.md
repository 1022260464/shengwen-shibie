# 纯声纹服务数据库说明

本文档面向后续接手、运维、后端开发和数据排障人员，帮助快速理解纯声纹项目的数据库结构。

对应项目：

```text
voice_only_camplus
```

对应后端：

```text
voice_only.main:app
```

建表脚本：

```text
docs/postgresql_pgvector_voice_only_camplus.sql
```

## 1. 数据库基本信息

当前使用：

```text
PostgreSQL + pgvector
```

业务 schema：

```text
voiceprint
```

当前 CAM++ ONNX 声纹模型输出：

```text
192 维 speaker embedding
```

因此数据库字段使用：

```sql
embedding vector(192)
```

如果后续更换模型，比如换成 WeSpeaker 256 维模型，不能直接复用 `vector(192)` 表结构，必须重新设计模型版本或新表。

## 2. 为什么使用 schema

PostgreSQL 的 schema 可以理解为数据库里的命名空间。

当前表都放在：

```text
voiceprint
```

完整表名是：

```text
voiceprint.voiceprint_templates
voiceprint.voiceprint_enrollments
voiceprint.voiceprint_verifications
```

这样做的目的：

- 避免和 `public` schema 下的其他业务表混在一起。
- 方便权限隔离。
- 方便 DBeaver、运维脚本和业务代码统一定位。

在 DBeaver 中查看路径：

```text
voiceprint_db
  -> Schemas
    -> voiceprint
      -> Tables
```

## 3. 扩展

建表前需要启用两个扩展：

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
```

用途：

| 扩展 | 用途 |
| --- | --- |
| `vector` | pgvector 扩展，提供 `vector(192)` 类型和向量距离计算。 |
| `pgcrypto` | 提供 `gen_random_uuid()`，用于生成 UUID 主键。 |

检查扩展：

```sql
SELECT extname
FROM pg_extension
WHERE extname IN ('vector', 'pgcrypto');
```

## 4. 表结构总览

| 表 | 类型 | 用途 | 是否参与在线验证 |
| --- | --- | --- | --- |
| `voiceprint_templates` | 主表 | 保存用户声纹模板和 embedding | 是 |
| `voiceprint_enrollments` | 审计表 | 保存每次注册请求结果 | 否 |
| `voiceprint_verifications` | 审计表 | 保存每次验证请求结果 | 否 |

在线验证真正读取的是：

```text
voiceprint.voiceprint_templates
```

注册查重也读取这张表。新用户注册时，系统会用新音频的 embedding 在全库 active 模板里查找相似声纹，用于判断不同 `user_id` 是否可能对应同一个真实人。

另外两张表用于：

- 审计。
- 排障。
- 统计。
- 阈值调优。
- 运营追踪。

## 5. voiceprint_templates

完整表名：

```text
voiceprint.voiceprint_templates
```

用途：

```text
保存用户声纹模板。
每个 user_id 当前只允许一个 active 模板。
重复注册时旧模板 is_active=false，新模板 is_active=true。
```

字段说明：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | UUID | 模板主键。 |
| `user_id` | TEXT | 业务用户 ID。 |
| `embedding` | vector(192) | CAM++ ONNX 提取的 192 维声纹向量。 |
| `model_name` | TEXT | 模型名，当前默认 `campplus_onnx`。 |
| `embedding_dim` | INTEGER | embedding 维度，当前固定为 `192`。 |
| `source_audio_uri` | TEXT | 原始上传音频文件名或路径。 |
| `model_audio_uri` | TEXT | 规格化后模型音频文件名或路径。 |
| `is_active` | BOOLEAN | 是否当前生效模板。 |
| `created_at` | TIMESTAMPTZ | 创建时间。 |
| `updated_at` | TIMESTAMPTZ | 更新时间。 |

关键约束：

```sql
CONSTRAINT voiceprint_templates_embedding_dim_check CHECK (embedding_dim = 192)
```

含义：

```text
防止非 192 维模型数据误写入当前表。
```

## 6. voiceprint_enrollments

完整表名：

```text
voiceprint.voiceprint_enrollments
```

用途：

```text
记录每次注册请求，不直接参与在线比对。
```

字段说明：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | UUID | 注册流水 ID。 |
| `user_id` | TEXT | 业务用户 ID。 |
| `template_id` | UUID | 对应的声纹模板 ID。 |
| `enrolled` | BOOLEAN | 是否注册成功。 |
| `voiceprint_backend` | TEXT | 声纹后端，当前为 `campplus_onnx`。 |
| `source_audio_uri` | TEXT | 原始上传音频文件名或路径。 |
| `model_audio_uri` | TEXT | 规格化后模型音频文件名或路径。 |
| `reasons` | TEXT[] | 注册失败原因。 |
| `created_at` | TIMESTAMPTZ | 创建时间。 |

常见失败原因：

| reason | 说明 |
| --- | --- |
| `voiceprint_extract_failed` | 声纹提取失败。 |
| `storage_unavailable` | 数据库存储不可用。 |

## 7. voiceprint_verifications

完整表名：

```text
voiceprint.voiceprint_verifications
```

用途：

```text
记录每次验证结果，成功失败都会写入。
```

字段说明：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | UUID | 验证流水 ID。 |
| `user_id` | TEXT | 业务用户 ID。 |
| `template_id` | UUID | 本次验证使用的声纹模板 ID。 |
| `passed` | BOOLEAN | 最终是否通过。 |
| `voiceprint_match` | BOOLEAN | 声纹是否匹配。 |
| `voiceprint_score` | DOUBLE PRECISION | 声纹相似度分数。 |
| `voiceprint_threshold` | DOUBLE PRECISION | 当时使用的通过阈值。 |
| `voiceprint_backend` | TEXT | 声纹后端。 |
| `source_audio_uri` | TEXT | 原始上传音频文件名或路径。 |
| `model_audio_uri` | TEXT | 规格化后模型音频文件名或路径。 |
| `reasons` | TEXT[] | 验证失败原因。 |
| `created_at` | TIMESTAMPTZ | 创建时间。 |

常见失败原因：

| reason | 说明 |
| --- | --- |
| `voiceprint_not_enrolled` | 用户没有 active 声纹模板。 |
| `voiceprint_mismatch` | 声纹分数低于阈值。 |
| `voiceprint_extract_failed` | 声纹提取失败。 |
| `storage_unavailable` | 数据库存储不可用。 |

## 8. 表关系

逻辑关系：

```text
voiceprint_templates.id
  -> voiceprint_enrollments.template_id
  -> voiceprint_verifications.template_id
```

含义：

- `voiceprint_templates` 是模板主表。
- `voiceprint_enrollments` 记录注册动作，关联注册后当前 active 模板。
- `voiceprint_verifications` 记录验证动作，关联验证时使用的 active 模板。

注意：

```text
template_id 使用 ON DELETE SET NULL。
```

也就是说，如果模板被删除，审计记录不会被一起删除，只是 `template_id` 置空。生产环境一般不建议物理删除模板，更推荐通过 `is_active=false` 停用。

## 9. 索引说明

### 9.1 当前 active 模板唯一索引

索引名：

```text
uq_voiceprint_templates_active_user
```

SQL：

```sql
CREATE UNIQUE INDEX IF NOT EXISTS uq_voiceprint_templates_active_user
    ON voiceprint.voiceprint_templates (user_id)
    WHERE is_active;
```

作用：

- 保证每个 `user_id` 最多只有一个当前 active 模板。
- 支撑在线验证时按 `user_id` 快速查询。

当前核心查询：

```sql
SELECT id, embedding
FROM voiceprint.voiceprint_templates
WHERE user_id = $1
  AND is_active = true;
```

这个查询不是逐行遍历，而是走 B-tree/partial index。

### 9.2 用户注册历史索引

索引名：

```text
idx_voiceprint_templates_user_created
```

用途：

```text
按用户查看历史注册模板。
```

常用查询：

```sql
SELECT *
FROM voiceprint.voiceprint_templates
WHERE user_id = 'user001'
ORDER BY created_at DESC;
```

### 9.3 HNSW 向量索引

索引名：

```text
idx_voiceprint_templates_embedding_hnsw
```

SQL：

```sql
CREATE INDEX IF NOT EXISTS idx_voiceprint_templates_embedding_hnsw
    ON voiceprint.voiceprint_templates
    USING hnsw (embedding vector_cosine_ops);
```

用途：

- 全库相似声纹搜索。
- 黑名单声纹命中。
- 重复注册排查。
- 多账号声纹碰撞分析。

注意：

```text
当前 1:1 验证主要不依赖 HNSW。
```

在线验证按 `user_id` 查 1 条模板后，只做一次 cosine similarity。

HNSW 主要用于这种查询：

```sql
SELECT
    user_id,
    id AS template_id,
    1 - (embedding <=> $1::vector) AS voiceprint_score
FROM voiceprint.voiceprint_templates
WHERE is_active = true
ORDER BY embedding <=> $1::vector
LIMIT 10;
```

在当前业务里，它会用于“注册前查重”：

```text
新 user_id 的 embedding
  -> 全库 active 声纹 TopK
  -> 如果其他 user_id 的相似度 >= VOICE_ONLY_DUPLICATE_THRESHOLD
  -> 判定为疑似同一真实人
```

### 9.4 验证记录索引

索引：

```text
idx_voiceprint_verifications_user_created
idx_voiceprint_verifications_passed_created
idx_voiceprint_verifications_reasons_gin
```

用途：

- 按用户查验证历史。
- 查成功/失败记录。
- 按失败原因统计。

## 10. embedding 存储和读取

代码里 CAM++ ONNX 输出的是：

```python
list[float]
```

写入数据库前转成 pgvector 文本格式：

```text
[0.123,-0.456,0.789,...]
```

然后 SQL 使用：

```sql
%s::vector
```

写入：

```text
embedding vector(192)
```

查看 embedding 前 300 个字符：

```sql
SELECT
    id,
    user_id,
    embedding_dim,
    left(embedding::text, 300) AS embedding_preview,
    is_active,
    created_at
FROM voiceprint.voiceprint_templates
ORDER BY created_at DESC;
```

不要手动修改 `embedding` 字段，除非确认向量维度和模型版本完全一致。

## 11. 常用查询

### 11.1 查看三张表是否存在

```sql
SELECT table_schema, table_name
FROM information_schema.tables
WHERE table_schema = 'voiceprint'
ORDER BY table_name;
```

### 11.2 查看用户当前 active 模板

```sql
SELECT
    id,
    user_id,
    model_name,
    embedding_dim,
    source_audio_uri,
    model_audio_uri,
    is_active,
    created_at,
    updated_at
FROM voiceprint.voiceprint_templates
WHERE user_id = 'user001'
  AND is_active = true;
```

### 11.3 查看用户注册历史

```sql
SELECT
    id,
    user_id,
    model_name,
    embedding_dim,
    is_active,
    created_at,
    updated_at
FROM voiceprint.voiceprint_templates
WHERE user_id = 'user001'
ORDER BY created_at DESC;
```

### 11.4 查看注册流水

```sql
SELECT
    id,
    user_id,
    template_id,
    enrolled,
    voiceprint_backend,
    reasons,
    created_at
FROM voiceprint.voiceprint_enrollments
ORDER BY created_at DESC
LIMIT 50;
```

### 11.5 查看验证流水

```sql
SELECT
    id,
    user_id,
    template_id,
    passed,
    voiceprint_match,
    voiceprint_score,
    voiceprint_threshold,
    reasons,
    created_at
FROM voiceprint.voiceprint_verifications
ORDER BY created_at DESC
LIMIT 50;
```

### 11.6 统计验证通过率

```sql
SELECT
    passed,
    count(*) AS total
FROM voiceprint.voiceprint_verifications
GROUP BY passed
ORDER BY passed DESC;
```

### 11.7 统计失败原因

```sql
SELECT
    reason,
    count(*) AS total
FROM voiceprint.voiceprint_verifications,
     unnest(reasons) AS reason
GROUP BY reason
ORDER BY total DESC;
```

### 11.8 查询 HNSW 索引

```sql
SELECT
    schemaname,
    tablename,
    indexname,
    indexdef
FROM pg_indexes
WHERE schemaname = 'voiceprint'
  AND indexname LIKE '%hnsw%';
```

### 11.9 全库查相似声纹 Top10

将 `$1::vector` 替换为待查询 embedding：

```sql
SELECT
    user_id,
    id AS template_id,
    1 - (embedding <=> $1::vector) AS voiceprint_score
FROM voiceprint.voiceprint_templates
WHERE is_active = true
ORDER BY embedding <=> $1::vector
LIMIT 10;
```

## 12. 业务写入逻辑

注册成功时：

```text
1. UPDATE voiceprint_templates
   SET is_active=false
   WHERE user_id = ? AND is_active = true

2. INSERT voiceprint_templates
   写入新的 active 模板

3. INSERT voiceprint_enrollments
   写入注册流水
```

现在注册前增加了声纹唯一性查重：

```text
1. 提取新音频 embedding
2. 使用 HNSW / pgvector 查询全库 active 声纹 TopK
3. 排除同一个 user_id
4. 如果其他 user_id 分数 >= VOICE_ONLY_DUPLICATE_THRESHOLD
5. 默认拒绝注册，并在返回中给出 duplicate_candidates
6. 如果没有命中重复声纹，再写入新的 active 模板
```

重要说明：

```text
声纹无法像身份证号一样做数据库 UNIQUE 约束。
它只能通过“相似度阈值 + 向量检索”做近似唯一判断。
```

验证时：

```text
1. SELECT voiceprint_templates
   WHERE user_id = ? AND is_active = true

2. 代码侧提取当前音频 embedding

3. 代码侧计算 cosine similarity

4. INSERT voiceprint_verifications
   写入验证流水
```

对应代码：

```text
voice_only/storage.py
```

## 13. 维护注意事项

### 不要混用模型维度

当前表是：

```text
vector(192)
```

只适合当前 CAM++ ONNX 192 维模型。

如果换模型：

- 先确认 embedding 维度。
- 重新评估阈值。
- 不要直接把不同模型的 embedding 混在同一批模板里比较。
- 推荐增加 `model_name`、`embedding_dim` 版本隔离策略，或新建表。

### 不要随意删除模板

重复注册时，系统通过：

```text
is_active=false
```

停用旧模板。

这比直接删除更适合审计和回溯。

### 音频文件不是存在数据库里

数据库里保存的是文件名或路径：

```text
source_audio_uri
model_audio_uri
```

真实音频文件在本地目录：

```text
data/voice_only/audio/enroll/
data/voice_only/audio/verify/
```

生产环境建议迁移到对象存储。

### 验证流水会持续增长

`voiceprint_verifications` 会随调用量快速增长，需要后续制定：

- 分区策略。
- 归档策略。
- 删除策略。
- 报表统计策略。

### embedding 是敏感生物识别数据

声纹向量和音频都属于敏感数据。生产环境必须考虑：

- 权限隔离。
- 访问审计。
- 加密存储。
- 留存周期。
- 用户授权和删除机制。

## 14. 接手检查清单

接手人员可以按下面顺序检查：

1. 确认 `.env` 数据库连接：

```env
VOICE_ONLY_POSTGRES_DSN=postgresql://postgres:postgres@192.168.2.102:5435/voiceprint_db
VOICE_ONLY_POSTGRES_SCHEMA=voiceprint
```

2. 确认扩展：

```sql
SELECT extname
FROM pg_extension
WHERE extname IN ('vector', 'pgcrypto');
```

3. 确认表：

```sql
SELECT table_schema, table_name
FROM information_schema.tables
WHERE table_schema = 'voiceprint'
ORDER BY table_name;
```

4. 确认索引：

```sql
SELECT indexname, indexdef
FROM pg_indexes
WHERE schemaname = 'voiceprint'
ORDER BY indexname;
```

5. 确认业务是否写入：

```sql
SELECT *
FROM voiceprint.voiceprint_templates
ORDER BY created_at DESC
LIMIT 10;
```

6. 确认验证流水：

```sql
SELECT *
FROM voiceprint.voiceprint_verifications
ORDER BY created_at DESC
LIMIT 10;
```
