# 完整挑战验证服务运维说明

本文档只面向完整挑战项目：

```text
app.main:app
Whisper ASR
WeSpeaker 声纹
随机数字 challenge
```

## 1. 服务组成

| 服务 | 说明 | 默认地址 |
| --- | --- | --- |
| 完整挑战后端 | FastAPI，提供 challenge、TTS、注册、验证 | `http://127.0.0.1:8000` |
| Vue 前端 | 选择 `完整挑战` 模式测试 | `http://127.0.0.1:5173` |
| Whisper | 越南语 ASR | 本地模型 |
| WeSpeaker | 声纹 embedding 和比对 | 本地模型 |
| edge-tts | 测试语音生成 | 联网调用 |

## 2. 后端部署

安装依赖：

```powershell
pip install -r requirements-prod.txt
```

启动：

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

开发时可以使用：

```powershell
uvicorn app.main:app --reload --port 8000
```

正式环境不建议使用 `--reload`。

健康检查：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

常见返回字段：

```json
{
  "status": "ok",
  "asr_backend": "whisper",
  "voiceprint_backend": "wespeaker",
  "tts_backend": "edge-tts"
}
```

## 3. 前端测试

启动前端：

```powershell
.\scripts\start-frontend.ps1
```

访问：

```text
http://127.0.0.1:5173/
```

选择：

```text
完整挑战
```

## 4. 接口测试流程

### 创建 challenge

```powershell
$challenge = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/challenges" `
  -ContentType "application/json" `
  -Body '{"length":4}'

$challenge
```

### 生成 TTS 测试音频

```powershell
$ttsBody = @{
  challenge_id = $challenge.challenge_id
  label = "api-test-$($challenge.challenge_id.Substring(0,8))"
} | ConvertTo-Json -Compress

$tts = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/tts" `
  -ContentType "application/json" `
  -Body $ttsBody

$tts
```

### 注册声纹

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/enroll `
  -F user_id=api-test-user `
  -F "audio=@$($tts.audio_path)"
```

### 验证 challenge

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/verify `
  -F user_id=api-test-user `
  -F challenge_id=$($challenge.challenge_id) `
  -F "audio=@$($tts.audio_path)"
```

期望重点字段：

```json
{
  "passed": true,
  "content_match": true,
  "voiceprint_match": true,
  "spoken_digits": [0, 1, 3, 3],
  "voiceprint_score": 1.0
}
```

## 5. 排障顺序

完整挑战链路比纯声纹更长，排障时按下面顺序拆开看。

### 后端是否启动

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

### challenge 是否有效

检查返回：

```text
challenge_id
digits
prompt_vi
expires_at
```

如果过期，需要重新创建 challenge。

### ASR 是否识别正确

看 `/api/verify` 返回：

```text
asr_text
spoken_digits
expected_digits
content_match
```

如果 `content_match=false`，说明识别出的数字和 challenge 不一致。

### 声纹是否通过

看 `/api/verify` 返回：

```text
voiceprint_score
voiceprint_threshold
voiceprint_match
```

如果 `voiceprint_match=false`，说明声纹相似度低于阈值。

### 最终是否通过

完整挑战必须同时满足：

```text
content_match=true
voiceprint_match=true
```

最终才会：

```text
passed=true
```

## 6. 常见故障

### ModuleNotFoundError: No module named 'app'

通常是启动目录或命令错误。

正确方式是在仓库根目录执行：

```powershell
uvicorn app.main:app --port 8000
```

不要使用其他项目的命令，例如：

```powershell
python -m uvicorn main:app --app-dir src
```

### Whisper 模型加载慢

首次加载模型会比较慢，这是正常现象。正式环境建议服务启动后预热一次 `/health` 或测试请求。

### edge-tts 失败

TTS 依赖网络。TTS 只用于测试，不影响真实用户上传音频验证。

### content_match=false

可能原因：

- 用户没有朗读本次 challenge。
- 音频质量差。
- Whisper 识别错。
- 越南语数字发音和预期不一致。
- challenge 已过期或用错 challenge_id。

### voiceprint_match=false

可能原因：

- 用户未注册。
- 注册音频和验证音频不是同一人。
- 音频太短或噪声过大。
- 阈值过高。
- 模型对当前口音适配不足。

## 7. 数据和文件

完整挑战项目当前主要使用本地文件存储。

常见目录：

```text
data/
data/tts/
```

如果接入 PostgreSQL + pgvector，可参考：

```text
docs/postgresql_pgvector.sql
```

注意该脚本是 256 维声纹向量，不适用于 CAM++ ONNX 的 192 维纯声纹项目。

## 8. 生产建议

- 正式环境关闭 `--reload`。
- Whisper、WeSpeaker、TTS 分别记录耗时。
- 验证失败时保存 `reasons`，便于分析失败类型。
- 随机数字 challenge 必须设置过期时间和一次性使用标记。
- 声纹阈值必须使用真实越南语样本评估。
- 音频和声纹向量均属于敏感数据，必须按生物识别数据管理。
