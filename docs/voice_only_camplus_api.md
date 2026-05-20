# 声纹识别服务 API 文档

本文档用于前端对接纯声纹服务。

对应后端：

```text
voice_only.main:app
```

基础地址：

```text
http://127.0.0.1:8000
```

前端 Vite 开发环境已代理：

```text
/api
/health
```

所以前端可以直接请求：

```ts
fetch('/api/enroll')
```

## 1. 通用约定

### 请求格式

音频上传接口统一使用：

```http
Content-Type: multipart/form-data
```

音频字段名固定为：

```text
audio
```

用户字段名固定为：

```text
user_id
```

### 支持音频

支持常见音频格式：

```text
wav, mp3, m4a, webm
```

后端会统一转为：

```text
16kHz
单声道
WAV
```

然后再交给 CAM++ ONNX 提取声纹 embedding。

### 业务结果

验证接口最终以 `passed` 判断是否通过。

```text
passed=true   声纹验证通过
passed=false  声纹验证失败
```

失败原因看 `reasons`。

### 注册查重

注册接口不仅会保存当前 `user_id` 的声纹，还会先做一次全库 TopK 相似声纹查询：

```text
新音频 embedding
  -> 查询全库 active 声纹模板 TopK
  -> 排除当前 user_id
  -> 分数 >= duplicate_threshold 时认为疑似同一真实人
```

默认配置：

```env
VOICE_ONLY_DUPLICATE_THRESHOLD=0.82
VOICE_ONLY_REJECT_DUPLICATE=true
VOICE_ONLY_DUPLICATE_TOP_K=5
```

注意：

```text
user_id 是业务账号标识。
声纹唯一性不是数据库 UNIQUE 约束，而是通过 pgvector TopK 相似搜索和阈值判断实现。
```

## 2. 健康检查

```http
GET /health
```

### 前端示例

```ts
const res = await fetch('/health')
const data = await res.json()
```

### 返回示例

```json
{
  "status": "ok",
  "mode": "voiceprint_only",
  "voiceprint_backend": "campplus_onnx",
  "voiceprint_threshold": 0.7,
  "duplicate_threshold": 0.82,
  "reject_duplicate": true,
  "embedding_dim": 192,
  "storage_backend": "postgres"
}
```

### 字段说明

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `status` | string | 服务状态，正常为 `ok`。 |
| `mode` | string | 服务模式，纯声纹为 `voiceprint_only`。 |
| `voiceprint_backend` | string | 声纹后端，当前为 `campplus_onnx`。 |
| `voiceprint_threshold` | number | 声纹通过阈值。 |
| `duplicate_threshold` | number | 注册时判断“疑似同一真实人”的全库声纹查重阈值。 |
| `reject_duplicate` | boolean | 命中疑似重复声纹时是否拒绝注册。 |
| `embedding_dim` | number | embedding 维度，CAM++ 当前为 `192`。 |
| `storage_backend` | string | 存储后端，正式环境为 `postgres`。 |

### 性能说明

`/health` 不返回连接池大小，但纯声纹后端当前使用 `psycopg_pool` 复用 PostgreSQL 连接，避免注册查重时每次新建数据库连接。

相关环境变量：

```env
VOICE_ONLY_POSTGRES_POOL_MIN_SIZE=1
VOICE_ONLY_POSTGRES_POOL_MAX_SIZE=10
```

## 3. 注册声纹

注册或更新用户声纹模板。

```http
POST /api/enroll
Content-Type: multipart/form-data
```

### 请求字段

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `user_id` | string | 是 | 业务用户唯一 ID。 |
| `audio` | file | 是 | 用户注册音频。 |

### 前端示例

```ts
const form = new FormData()
form.append('user_id', userId)
form.append('audio', audioFile)

const res = await fetch('/api/enroll', {
  method: 'POST',
  body: form,
})

const data = await res.json()
```

### PowerShell 示例

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/enroll `
  -F user_id=user001 `
  -F "audio=@E:\test_audio\user001.wav"
```

### 返回示例

```json
{
  "enrollment_id": "d43f3e590b844aa7b33c9bb7fb85849b",
  "user_id": "user001",
  "enrolled": true,
  "duplicate_lookup_ms": 8.284,
  "duplicate_threshold": 0.82,
  "duplicate_candidates": [],
  "duplicate_top_candidates": [
    {
      "template_id": "7c2f82e2-7f47-4d68-a8d7-c31d15a7c530",
      "user_id": "user000",
      "voiceprint_score": 0.681245
    }
  ],
  "voiceprint_backend": "campplus_onnx",
  "audio_filename": "enroll_user001_7f0f37bfa5e448e4b25fd2a581f4cf90.wav",
  "model_audio_filename": "enroll_user001_7f0f37bfa5e448e4b25fd2a581f4cf90.model.wav",
  "reasons": []
}
```

### 疑似重复声纹返回示例

如果新 `user_id` 的注册音频和已有其他 `user_id` 的声纹高度相似，并且：

```env
VOICE_ONLY_REJECT_DUPLICATE=true
```

则会拒绝注册：

```json
{
  "enrollment_id": "d43f3e590b844aa7b33c9bb7fb85849b",
  "user_id": "user002",
  "enrolled": false,
  "duplicate_lookup_ms": 9.912,
  "duplicate_threshold": 0.82,
  "duplicate_candidates": [
    {
      "template_id": "7c2f82e2-7f47-4d68-a8d7-c31d15a7c530",
      "user_id": "user001",
      "voiceprint_score": 0.913421
    }
  ],
  "duplicate_top_candidates": [
    {
      "template_id": "7c2f82e2-7f47-4d68-a8d7-c31d15a7c530",
      "user_id": "user001",
      "voiceprint_score": 0.913421
    }
  ],
  "voiceprint_backend": "campplus_onnx",
  "audio_filename": "enroll_user002_xxx.wav",
  "model_audio_filename": "enroll_user002_xxx.model.wav",
  "reasons": ["duplicate_voiceprint"]
}
```

### 返回字段说明

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `enrollment_id` | string | 注册审计 ID。 |
| `user_id` | string | 业务用户 ID。 |
| `enrolled` | boolean | 是否注册成功。 |
| `duplicate_lookup_ms` | number/null | 注册时全库相似声纹查询耗时，单位毫秒。 |
| `duplicate_threshold` | number | 判断疑似同一真实人的声纹查重阈值。 |
| `duplicate_candidates` | object[] | 超过阈值的疑似重复声纹候选，只返回 `template_id`、`user_id`、`voiceprint_score`。 |
| `duplicate_top_candidates` | object[] | 全库 TopK 最相似候选，即使没有超过阈值也返回，只返回 `template_id`、`user_id`、`voiceprint_score`，便于调试阈值。 |
| `voiceprint_backend` | string | 声纹后端。 |
| `audio_filename` | string | 原始上传音频保存文件名。 |
| `model_audio_filename` | string | 规格化后模型音频文件名。 |
| `reasons` | string[] | 失败原因，成功时通常为空数组。 |

### 数据库写入

注册成功会写入：

```text
voiceprint.voiceprint_templates
voiceprint.voiceprint_enrollments
```

同一个 `user_id` 重复注册时，会停用旧的 active 模板，插入新的 active 模板。

不同 `user_id` 注册时，后端会先用新音频 embedding 做全库相似声纹查询。如果命中其他用户且分数超过 `VOICE_ONLY_DUPLICATE_THRESHOLD`，默认拒绝注册，避免同一个真实人注册多个账号。

查重 SQL 逻辑：

```sql
SELECT
    id AS template_id,
    user_id,
    1 - (embedding <=> $1::vector) AS voiceprint_score
FROM voiceprint.voiceprint_templates
WHERE is_active = true
  AND user_id <> $2
ORDER BY embedding <=> $1::vector
LIMIT $3;
```

其中：

| 参数 | 说明 |
| --- | --- |
| `$1` | 当前注册音频提取出的 embedding。 |
| `$2` | 当前注册的 `user_id`，用于排除本人模板。 |
| `$3` | `VOICE_ONLY_DUPLICATE_TOP_K`。 |

该查询依赖 HNSW 索引：

```text
idx_voiceprint_templates_embedding_hnsw
```

## 4. 验证声纹

验证当前音频是否属于指定 `user_id`。

```http
POST /api/verify
Content-Type: multipart/form-data
```

### 请求字段

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `user_id` | string | 是 | 业务用户唯一 ID。 |
| `audio` | file | 是 | 用户验证音频。 |

### 前端示例

```ts
const form = new FormData()
form.append('user_id', userId)
form.append('audio', audioFile)

const res = await fetch('/api/verify', {
  method: 'POST',
  body: form,
})

const data = await res.json()
```

### PowerShell 示例

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/verify `
  -F user_id=user001 `
  -F "audio=@E:\test_audio\user001_verify.wav"
```

### 通过返回示例

```json
{
  "verification_id": "aa65e48d4b614cb6867428689bfa545f",
  "user_id": "user001",
  "passed": true,
  "db_lookup_ms": 3.214,
  "voiceprint_match": true,
  "voiceprint_score": 0.83,
  "voiceprint_threshold": 0.7,
  "voiceprint_backend": "campplus_onnx",
  "audio_filename": "verify_user001_65d7b7cf28e7402da5fa3634560112cf.wav",
  "model_audio_filename": "verify_user001_65d7b7cf28e7402da5fa3634560112cf.model.wav",
  "reasons": []
}
```

### 失败返回示例

```json
{
  "verification_id": "4f683ea9f38f45ecabf40a0c0de8d78d",
  "user_id": "user001",
  "passed": false,
  "db_lookup_ms": 2.981,
  "voiceprint_match": false,
  "voiceprint_score": 0.42,
  "voiceprint_threshold": 0.7,
  "voiceprint_backend": "campplus_onnx",
  "audio_filename": "verify_user001_17c041d921aa438e852aac72c317a0238.wav",
  "model_audio_filename": "verify_user001_17c041d921aa438e852aac72c317a0238.model.wav",
  "reasons": ["voiceprint_mismatch"]
}
```

### 返回字段说明

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `verification_id` | string | 验证审计 ID。 |
| `user_id` | string | 业务用户 ID。 |
| `passed` | boolean | 是否最终通过。 |
| `db_lookup_ms` | number/null | 从数据库按 `user_id` 查询 active 声纹模板的耗时，单位毫秒。 |
| `voiceprint_match` | boolean | 声纹是否匹配。 |
| `voiceprint_score` | number/null | 声纹相似度，越高越像。 |
| `voiceprint_threshold` | number | 当前通过阈值。 |
| `voiceprint_backend` | string | 声纹后端。 |
| `audio_filename` | string | 原始上传音频保存文件名。 |
| `model_audio_filename` | string | 规格化后模型音频文件名。 |
| `reasons` | string[] | 失败原因。 |

### 数据库写入

验证成功或失败都会写入：

```text
voiceprint.voiceprint_verifications
```

## 5. 错误码和原因

### HTTP 错误

| 状态码 | 场景 | 说明 |
| --- | --- | --- |
| `400` | 请求参数错误 | `user_id` 或 `audio` 缺失、音频过大等。 |
| `404` | 未注册 | 当前 `user_id` 没有 active 声纹模板。 |
| `503` | 存储不可用 | 数据库连接失败、密码错误、表不存在等。 |
| `500` | 服务内部错误 | 模型推理、音频处理等异常。 |

### reasons

| reason | 说明 |
| --- | --- |
| `voiceprint_mismatch` | 声纹分数低于阈值。 |
| `voiceprint_not_enrolled` | 用户没有注册声纹模板。 |
| `duplicate_voiceprint` | 注册时命中其他 `user_id` 的高相似声纹，疑似同一真实人重复注册。 |
| `storage_unavailable` | 数据库存储不可用。 |
| `voiceprint_extract_failed` | 声纹提取失败。 |

## 6. 查重调试流程

如果你用两段音频、不同 `user_id` 测试重复注册，但仍然注册成功，按下面顺序排查。

### 6.1 确认后端是新版本

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

应看到：

```json
{
  "duplicate_threshold": 0.82,
  "reject_duplicate": true
}
```

如果没有这两个字段，说明后端未重启或不是纯声纹后端。

### 6.2 用同一个音频文件测试

先用完全同一个音频文件，两个不同 `user_id` 测试：

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/enroll `
  -F user_id=dup-a `
  -F "audio=@E:\test_audio\same.wav"
```

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/enroll `
  -F user_id=dup-b `
  -F "audio=@E:\test_audio\same.wav"
```

第二次应返回：

```json
{
  "enrolled": false,
  "reasons": ["duplicate_voiceprint"]
}
```

### 6.3 看 TopK 分数

如果没有被拦截，看返回中的：

```text
duplicate_top_candidates
```

判断：

```text
最高分 >= duplicate_threshold：应该拦截
最高分 < duplicate_threshold：模型认为不够像，需要调阈值或换真实样本
没有 duplicate_top_candidates：后端仍是旧版本
```

### 6.4 查重耗时偏高

如果 `duplicate_lookup_ms` 明显高于模拟脚本，例如超过 100ms，优先检查：

- 是否已重启后端，让连接池代码生效。
- 是否已安装 `psycopg_pool`：`pip install -r requirements-voice-only.txt`。
- HNSW 索引是否存在：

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

## 7. 前端对接建议

前端最小流程：

```text
1. GET /health
2. 用户输入 user_id
3. 用户上传或录制注册音频
4. POST /api/enroll
5. 如果 enrolled=false 且 reasons 包含 duplicate_voiceprint，展示疑似重复账号信息
6. 用户上传或录制验证音频
7. POST /api/verify
8. 根据 passed 展示成功或失败
9. 展示 voiceprint_score、duplicate_top_candidates 和 reasons 便于排障
```

不需要传：

```text
challenge_id
digits
prompt_vi
asr_text
```

这些是完整挑战项目的字段。
