# 完整挑战验证服务说明

本文档只描述完整挑战项目，对应代码目录：

```text
app/
```

该项目是早期完整 MVP，包含随机数字 challenge、越南语 ASR、TTS 测试音频生成和声纹比对。它适合用于验证“随机内容 + 声纹”的完整防重放方案。

## 1. 业务边界

本项目负责：

- 生成随机数字 challenge。
- 将数字转换成越南语提示文本。
- 可选生成越南语 TTS 测试音频。
- 接收注册音频并保存声纹模板。
- 接收验证音频。
- 使用 Whisper 识别用户朗读的越南语数字。
- 校验朗读数字是否等于本次 challenge。
- 使用 WeSpeaker 提取声纹并做 1:1 比对。
- 返回内容校验、声纹校验和最终验证结果。

本项目适合后续恢复完整防欺诈链路时继续迭代。

## 2. 技术栈

| 模块 | 技术 |
| --- | --- |
| HTTP 服务 | FastAPI |
| 随机挑战 | Python 业务逻辑 |
| ASR | Whisper，指定越南语 `language="vi"` |
| TTS | edge-tts |
| 声纹模型 | WeSpeaker english/VoxCeleb |
| 音频规格化 | FFmpeg |
| 前端测试 | Vue 3 + Vite 的 `完整挑战` 模式 |

## 3. 核心文件

| 文件 | 说明 |
| --- | --- |
| `app/main.py` | FastAPI 入口，完整挑战项目 API。 |
| `app/challenge.py` | 随机数字 challenge 和越南语数字解析。 |
| `app/asr.py` | Whisper ASR 和 Mock ASR。 |
| `app/tts.py` | TTS 测试音频生成。 |
| `app/voiceprint.py` | WeSpeaker 声纹提取和比对。 |
| `app/audio_tools.py` | 音频转码为 16kHz 单声道 WAV。 |
| `app/storage.py` | 本地存储逻辑。 |
| `docs/full_challenge_api.md` | 完整挑战 API 文档。 |
| `docs/postgresql_pgvector.sql` | 256 维 pgvector 参考建表脚本。 |

## 4. 处理流程

### 创建挑战

```text
POST /api/challenges
  -> 生成随机数字数组
  -> 生成越南语 prompt_vi
  -> 保存 challenge
  -> 返回 challenge_id、digits、prompt_vi、expires_at
```

### 生成测试语音

```text
POST /api/tts
  -> 根据 challenge_id 找到数字
  -> 用 edge-tts 生成越南语音频
  -> 保存到 data/tts/
  -> 返回 audio_url 和 audio_path
```

### 注册声纹

```text
POST /api/enroll
  -> 接收 user_id 和 audio
  -> 保存原始音频
  -> 转 16kHz 单声道 WAV
  -> WeSpeaker 提取 embedding
  -> 保存该 user_id 的声纹模板
  -> 返回 enrolled=true
```

### 验证挑战

```text
POST /api/verify
  -> 接收 user_id、challenge_id、audio
  -> 保存原始音频
  -> 转 16kHz 单声道 WAV
  -> Whisper 识别越南语文本
  -> 从 ASR 文本提取数字
  -> 比对 spoken_digits 是否等于 expected_digits
  -> WeSpeaker 提取当前音频 embedding
  -> 与注册模板计算声纹相似度
  -> content_match 和 voiceprint_match 都通过才 passed=true
  -> 返回详细结果
```

## 5. 模型说明

### Whisper ASR

代码位置：

```text
app/asr.py
```

关键逻辑：

```python
result = self._model.transcribe(
    str(audio_path),
    language="vi",
    task="transcribe",
    fp16=False,
)
```

用途：

- 识别用户是否真的朗读了系统下发的随机越南语数字。
- 防止用户上传不相关音频。
- 对录音重放有一定防护作用，但不能替代完整活体检测。

### WeSpeaker 声纹

代码位置：

```text
app/voiceprint.py
```

用途：

- 提取注册音频的声纹 embedding。
- 提取验证音频的声纹 embedding。
- 做同一 `user_id` 的 1:1 声纹比对。

当前建议使用 `english` 模型，通常基于 VoxCeleb，跨语言泛化比纯中文模型更适合越南语业务。

## 6. 启动

安装完整依赖：

```powershell
pip install -r requirements-prod.txt
```

启动后端：

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

健康检查：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

启动前端：

```powershell
.\scripts\start-frontend.ps1
```

页面顶部选择：

```text
完整挑战
```

## 7. API

详细接口见：

```text
docs/full_challenge_api.md
```

典型测试流程：

```powershell
$challenge = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/challenges" `
  -ContentType "application/json" `
  -Body '{"length":4}'
```

```powershell
$ttsBody = @{
  challenge_id = $challenge.challenge_id
  label = "api-test-$($challenge.challenge_id.Substring(0,8))"
} | ConvertTo-Json -Compress

$tts = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/tts" `
  -ContentType "application/json" `
  -Body $ttsBody
```

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/enroll `
  -F user_id=api-test-user `
  -F "audio=@$($tts.audio_path)"
```

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/verify `
  -F user_id=api-test-user `
  -F challenge_id=$($challenge.challenge_id) `
  -F "audio=@$($tts.audio_path)"
```

## 8. 生产注意事项

- Whisper 和 WeSpeaker 都会占用较多 CPU/内存，正式部署需要压测。
- `--reload` 只用于开发环境，正式环境不要开启。
- 完整挑战项目比纯声纹项目链路更长，排障时要分开看 ASR、content_match、voiceprint_match。
- TTS 只用于测试，不建议作为正式验证链路的一部分。
- 生物识别数据必须按敏感个人数据管理。
