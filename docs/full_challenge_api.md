# 完整挑战验证服务 API 文档

本文档用于前端对接完整挑战验证服务。

对应后端：

```text
app.main:app
```

基础地址：

```text
http://127.0.0.1:8000
```

前端 Vite 开发环境已代理：

```text
/api
/health
/media
```

所以前端可以直接请求：

```ts
fetch('/api/challenges')
```

## 1. 通用约定

### 音频上传

上传音频接口使用：

```http
Content-Type: multipart/form-data
```

音频字段名固定为：

```text
audio
```

支持：

```text
wav, mp3, m4a, webm
```

后端会统一转为：

```text
16kHz
单声道
WAV
```

### 完整验证通过条件

完整挑战项目最终通过必须同时满足：

```text
content_match=true
voiceprint_match=true
```

最终：

```text
passed=true
```

## 2. 健康检查

```http
GET /health
```

### 返回示例

```json
{
  "status": "ok",
  "asr_backend": "whisper",
  "voiceprint_backend": "wespeaker",
  "tts_backend": "edge-tts"
}
```

### 字段说明

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `status` | string | 服务状态。 |
| `asr_backend` | string | ASR 后端。 |
| `voiceprint_backend` | string | 声纹后端。 |
| `tts_backend` | string | TTS 后端。 |

## 3. 创建随机数字挑战

生成一次越南语数字挑战。

```http
POST /api/challenges
Content-Type: application/json
```

### 请求字段

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `length` | number | 否 | 数字长度，范围 `3` 到 `8`，默认通常为 `4`。 |

### 请求示例

```json
{
  "length": 4
}
```

### 前端示例

```ts
const res = await fetch('/api/challenges', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ length: 4 }),
})

const challenge = await res.json()
```

### 返回示例

```json
{
  "challenge_id": "6d5c6f70d8564124ba0e1977d753f793",
  "digits": [0, 1, 3, 3],
  "prompt_vi": "không một ba ba",
  "expires_at": "2026-05-20T10:20:21.000000"
}
```

### 字段说明

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `challenge_id` | string | 本次挑战 ID，验证时必传。 |
| `digits` | number[] | 后端生成的随机数字。 |
| `prompt_vi` | string | 越南语朗读文本。 |
| `expires_at` | string | 过期时间。 |

## 4. 生成 TTS 测试语音

根据 challenge 生成测试音频。该接口主要用于开发测试。

```http
POST /api/tts
Content-Type: application/json
```

### 请求字段

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `challenge_id` | string | 是 | 挑战 ID。 |
| `label` | string | 否 | 文件标签，用于生成音频文件名。 |

### 请求示例

```json
{
  "challenge_id": "6d5c6f70d8564124ba0e1977d753f793",
  "label": "api-test"
}
```

### 返回示例

```json
{
  "text": "không, một, ba, ba",
  "label": "api-test",
  "filename": "tts_api-test_2ad4b94144d246cc8d9b8cf5f6001b95.mp3",
  "audio_url": "/media/tts/tts_api-test_2ad4b94144d246cc8d9b8cf5f6001b95.mp3",
  "audio_path": "data\\tts\\tts_api-test_2ad4b94144d246cc8d9b8cf5f6001b95.mp3",
  "tts_backend": "edge-tts",
  "voice": "vi-VN-HoaiMyNeural"
}
```

## 5. 注册声纹

保存用户声纹模板。

```http
POST /api/enroll
Content-Type: multipart/form-data
```

### 请求字段

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `user_id` | string | 是 | 业务用户唯一 ID。 |
| `audio` | file | 是 | 注册音频。 |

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
  -F user_id=api-test-user `
  -F "audio=@E:\test_audio\register.wav"
```

### 返回示例

```json
{
  "user_id": "api-test-user",
  "enrolled": true,
  "voiceprint_backend": "wespeaker",
  "audio_filename": "enroll_api-test-user_ddc43e59a4cf4dadb72f6270ec7ef67f.mp3",
  "model_audio_filename": "enroll_api-test-user_ddc43e59a4cf4dadb72f6270ec7ef67f.model.wav"
}
```

## 6. 验证挑战

验证用户是否朗读了本次 challenge，并校验声纹是否匹配。

```http
POST /api/verify
Content-Type: multipart/form-data
```

### 请求字段

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `user_id` | string | 是 | 业务用户唯一 ID。 |
| `challenge_id` | string | 是 | 本次挑战 ID。 |
| `audio` | file | 是 | 用户验证音频。 |

### 前端示例

```ts
const form = new FormData()
form.append('user_id', userId)
form.append('challenge_id', challengeId)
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
  -F user_id=api-test-user `
  -F challenge_id=6d5c6f70d8564124ba0e1977d753f793 `
  -F "audio=@E:\test_audio\verify.wav"
```

### 返回示例

```json
{
  "verification_id": "9138470447cb463ea1ea675817beb92c",
  "passed": true,
  "expected_digits": [0, 1, 3, 3],
  "spoken_digits": [0, 1, 3, 3],
  "asr_text": "0133",
  "content_match": true,
  "voiceprint_match": true,
  "voiceprint_score": 1.0,
  "voiceprint_threshold": 0.72,
  "asr_backend": "whisper",
  "voiceprint_backend": "wespeaker",
  "audio_filename": "verify_api-test-user_6d5c6f70d856_c4477d2a251a461bb53cbf427d6c4f27.mp3",
  "model_audio_filename": "verify_api-test-user_6d5c6f70d856_c4477d2a251a461bb53cbf427d6c4f27.model.wav",
  "reasons": []
}
```

### 返回字段说明

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `verification_id` | string | 验证 ID。 |
| `passed` | boolean | 是否最终通过。 |
| `expected_digits` | number[] | challenge 期望数字。 |
| `spoken_digits` | number[] | ASR 文本解析出的数字。 |
| `asr_text` | string | Whisper 识别文本。 |
| `content_match` | boolean | 朗读内容是否匹配 challenge。 |
| `voiceprint_match` | boolean | 声纹是否匹配。 |
| `voiceprint_score` | number/null | 声纹相似度。 |
| `voiceprint_threshold` | number | 声纹阈值。 |
| `asr_backend` | string | ASR 后端。 |
| `voiceprint_backend` | string | 声纹后端。 |
| `audio_filename` | string | 原始上传音频保存文件名。 |
| `model_audio_filename` | string | 规格化后模型音频文件名。 |
| `reasons` | string[] | 失败原因。 |

## 7. 媒体文件访问

TTS 生成的音频可以通过 `audio_url` 访问：

```http
GET /media/tts/{filename}
```

示例：

```text
http://127.0.0.1:8000/media/tts/tts_api-test_xxx.mp3
```

## 8. 失败原因

| reason | 说明 |
| --- | --- |
| `challenge_not_found` | challenge 不存在。 |
| `challenge_expired` | challenge 已过期。 |
| `challenge_used` | challenge 已使用。 |
| `content_mismatch` | 朗读数字和 challenge 不一致。 |
| `voiceprint_not_enrolled` | 当前用户未注册声纹。 |
| `voiceprint_mismatch` | 声纹不匹配。 |
| `asr_failed` | ASR 识别失败。 |

## 9. 前端对接流程

```text
1. GET /health
2. POST /api/challenges 创建随机数字
3. 前端展示 prompt_vi，让用户朗读
4. POST /api/enroll 注册声纹
5. POST /api/verify 上传验证音频和 challenge_id
6. 根据 passed 展示最终结果
7. 如果失败，展示 content_match、voiceprint_match、reasons 辅助排查
```

如果前端只做纯声纹，不要使用本文件，请使用：

```text
docs/voice_only_camplus_api.md
```
