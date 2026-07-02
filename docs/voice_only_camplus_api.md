# 声纹识别服务 API 文档

本文档用于前端对接 demo 版纯声纹识别服务。

后端入口：

```text
voice_only.main:app
```

默认地址：

```text
http://127.0.0.1:8000
```

## 通用约定

上传接口统一使用：

```http
Content-Type: multipart/form-data
```

公共请求字段：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `user_id` | string | 是 | 业务用户 ID。 |
| `appid` | string | 是 | 业务应用 ID。后端也兼容接收 `app_id`。 |
| `audio` | file | 是 | 上传的音频文件。 |

注意：

- 前端不需要传 `order_id` 或 `orderid`。
- demo 代码为了兼容数据库旧字段，会在写库时内部写入空字符串 `order_id=""`。
- 接口响应不返回 `order_id` 或 `orderid`。
- 后端会将音频转换为 16kHz、单声道 WAV，再用 CAM++ ONNX 提取 192 维声纹 embedding。

## 健康检查

```http
GET /health
```

返回示例：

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

## 注册声纹

```http
POST /api/enroll
```

demo 版注册接口会：

1. 保存上传音频。
2. 转换为模型音频。
3. 提取 192 维 embedding。
4. 写入 `voiceprint_enrollments`，包括 `embedding`。

当前 demo 版 `/api/enroll` 不写 `voiceprint_templates`。如需将注册结果作为当前 active 模板，需要确认业务侧是否另行写模板，或改回同时写 `voiceprint_templates` 的逻辑。

前端示例：

```ts
const form = new FormData()
form.append('user_id', userId)
form.append('appid', appid)
form.append('audio', audioFile)

const res = await fetch('/api/enroll', {
  method: 'POST',
  body: form,
})

const data = await res.json()
```

PowerShell 示例：

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/enroll `
  -F user_id=user001 `
  -F appid=test-app `
  -F "audio=@E:\test_audio\user001.wav"
```

返回示例：

```json
{
  "enrollment_id": "d43f3e590b844aa7b33c9bb7fb85849b",
  "user_id": "user001",
  "appid": "test-app",
  "enrolled": true,
  "duplicate_lookup_ms": null,
  "duplicate_threshold": 0.82,
  "duplicate_candidates": [],
  "duplicate_top_candidates": [],
  "voiceprint_backend": "campplus_onnx",
  "audio_filename": "enroll_user001_xxx.wav",
  "model_audio_filename": "enroll_user001_xxx.model.wav",
  "reasons": []
}
```

## TopK 查重

```http
POST /api/topk-check
```

该接口只做查重检查，不写入 enrollment 或 verification。

demo 版逻辑：

- `/api/topk-check` 查询 `voiceprint_templates.embedding`。
- 返回最相似的 active 模板候选。
- 如果命中分数大于等于 `duplicate_threshold` 且配置拒绝重复声纹，则 `passed=false`，`reasons=["duplicate_voiceprint"]`。

前端示例：

```ts
const form = new FormData()
form.append('user_id', userId)
form.append('appid', appid)
form.append('audio', audioFile)

const res = await fetch('/api/topk-check', {
  method: 'POST',
  body: form,
})

const data = await res.json()
```

PowerShell 示例：

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/topk-check `
  -F user_id=user002 `
  -F appid=test-app `
  -F "audio=@E:\test_audio\user002.wav"
```

返回示例：

```json
{
  "check_id": "4b6dfd1a6c6f42cc9019dd058f86eb8c",
  "user_id": "user002",
  "appid": "test-app",
  "passed": false,
  "duplicate_lookup_ms": 9.912,
  "duplicate_threshold": 0.82,
  "duplicate_candidates": [
    {
      "template_id": "7c2f82e2-7f47-4d68-a8d7-c31d15a7c530",
      "enrollment_id": null,
      "user_id": "user001",
      "voiceprint_score": 0.913421
    }
  ],
  "duplicate_top_candidates": [
    {
      "template_id": "7c2f82e2-7f47-4d68-a8d7-c31d15a7c530",
      "enrollment_id": null,
      "user_id": "user001",
      "voiceprint_score": 0.913421
    }
  ],
  "voiceprint_backend": "campplus_onnx",
  "audio_filename": "topk_user002_xxx.wav",
  "model_audio_filename": "topk_user002_xxx.model.wav",
  "reasons": ["duplicate_voiceprint"]
}
```

## 验证声纹

```http
POST /api/verify
```

验证接口会读取 `voiceprint_templates` 中该 `user_id` 的 active 模板，然后与当前上传音频的 embedding 做 1:1 相似度比对。

前端示例：

```ts
const form = new FormData()
form.append('user_id', userId)
form.append('appid', appid)
form.append('audio', audioFile)

const res = await fetch('/api/verify', {
  method: 'POST',
  body: form,
})

const data = await res.json()
```

PowerShell 示例：

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/verify `
  -F user_id=user001 `
  -F appid=test-app `
  -F "audio=@E:\test_audio\user001_verify.wav"
```

通过返回示例：

```json
{
  "verification_id": "aa65e48d4b614cb6867428689bfa545f",
  "user_id": "user001",
  "appid": "test-app",
  "passed": true,
  "db_lookup_ms": 3.214,
  "voiceprint_match": true,
  "voiceprint_score": 0.83,
  "voiceprint_threshold": 0.7,
  "voiceprint_backend": "campplus_onnx",
  "audio_filename": "verify_user001_xxx.wav",
  "model_audio_filename": "verify_user001_xxx.model.wav",
  "reasons": []
}
```

## 错误说明

| 状态码 | 场景 | 说明 |
| --- | --- | --- |
| `400` | 请求参数错误 | `user_id`、`appid` 或 `audio` 缺失，音频为空、过大或声纹提取失败。 |
| `503` | 存储不可用 | 数据库连接失败、表结构不匹配等。 |

常见 `reasons`：

| reason | 说明 |
| --- | --- |
| `voiceprint_mismatch` | 声纹分数低于阈值。 |
| `voiceprint_not_enrolled` | 用户没有 active 声纹模板。 |
| `duplicate_voiceprint` | TopK 查重命中疑似重复声纹。 |
| `storage_unavailable` | 数据库存储不可用。 |
| `voiceprint_extract_failed` | 声纹提取失败，通常需要检查 ffmpeg、模型文件、音频内容或依赖。 |

## 最小前端流程

```text
1. GET /health
2. 用户输入 user_id、appid
3. 用户上传或录制注册音频
4. POST /api/enroll
5. 如需检查是否疑似重复，POST /api/topk-check
6. 用户上传或录制验证音频，继续携带 user_id、appid
7. POST /api/verify
8. 根据 passed 展示成功或失败
9. 展示 voiceprint_score、duplicate_top_candidates 和 reasons 便于排障
```
