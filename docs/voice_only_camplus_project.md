# 纯声纹识别服务说明

本文档只描述纯声纹项目，对应代码目录：

```text
voice_only/
```

该项目是当前主线。业务只需要传入 `user_id` 和一段音频文件，后端完成音频规格化、CAM++ ONNX 声纹向量提取、注册前全库相似声纹查重、数据库保存、声纹相似度比对。

## 1. 业务边界

本项目负责：

- 接收用户音频。
- 保存原始音频。
- 转换为模型可用的 16kHz 单声道 WAV。
- 使用 CAM++ ONNX 提取 192 维声纹 embedding。
- 注册前用新 embedding 在全库 active 模板里做 TopK 相似声纹查重，判断不同 `user_id` 是否疑似同一真实人。
- 注册时保存用户当前声纹模板。
- 验证时读取用户当前 active 模板并计算相似度。
- 保存注册审计和验证审计。

本项目不负责：

- ASR 语音识别。
- 随机数字 challenge。
- TTS 生成测试音频。
- 活体检测。
- 反重放检测。
- 业务身份认证。

如果需要 ASR 或活体逻辑，应由外部系统在调用本服务前后完成。

## 2. 技术栈

| 模块 | 技术 |
| --- | --- |
| HTTP 服务 | FastAPI |
| 声纹模型 | CAM++ ONNX |
| 推理引擎 | ONNX Runtime |
| 特征提取 | kaldi-native-fbank |
| 音频规格化 | FFmpeg |
| 数据库 | PostgreSQL + pgvector |
| 前端测试 | Vue 3 + Vite |

## 3. 核心文件

| 文件 | 说明 |
| --- | --- |
| `voice_only/main.py` | FastAPI 入口，提供 `/health`、`/api/enroll`、`/api/verify`。 |
| `voice_only/config.py` | 读取 `.env`，管理模型、阈值、数据库配置。 |
| `voice_only/voiceprint.py` | CAM++ ONNX 推理、embedding 提取、cosine similarity。 |
| `voice_only/storage.py` | SQLite/PostgreSQL 存储实现，包含按 `user_id` 查询和全库 TopK 相似声纹查询。 |
| `app/audio_tools.py` | 复用原项目音频规格化逻辑。 |
| `docs/voice_only_camplus_database.md` | 纯声纹数据库结构说明。 |
| `docs/postgresql_pgvector_voice_only_camplus.sql` | 192 维 pgvector 建表脚本。 |

## 4. 处理流程

### 注册声纹

```text
POST /api/enroll
  -> 校验 user_id 和 audio
  -> 保存原始音频到 data/voice_only/audio/enroll/
  -> FFmpeg 转为 16kHz 单声道 WAV
  -> CAM++ ONNX 提取 192 维 embedding
  -> pgvector 全库 TopK 查询相似声纹
  -> 如果其他 user_id 分数 >= VOICE_ONLY_DUPLICATE_THRESHOLD，默认拒绝注册
  -> 停用该 user_id 的旧 active 模板
  -> 插入新的 voiceprint_templates
  -> 插入 voiceprint_enrollments 审计记录
  -> 返回 enrolled=true
```

### 验证声纹

```text
POST /api/verify
  -> 校验 user_id 和 audio
  -> 保存原始音频到 data/voice_only/audio/verify/
  -> FFmpeg 转为 16kHz 单声道 WAV
  -> CAM++ ONNX 提取 192 维 embedding
  -> 从数据库读取该 user_id 当前 active 模板
  -> 计算 cosine similarity
  -> 分数 >= VOICE_ONLY_VOICEPRINT_THRESHOLD 则通过
  -> 插入 voiceprint_verifications 审计记录
  -> 返回 passed、score、threshold、reasons
```

## 5. 配置

配置文件：

```text
.env
```

推荐配置：

```env
VOICE_ONLY_VOICEPRINT_BACKEND=campplus_onnx
CAMPPLUS_ONNX_MODEL_PATH=models/campplus/campplus_cn_en_common_200k.onnx
CAMPPLUS_ONNX_PROVIDER=CPUExecutionProvider
VOICE_ONLY_EMBEDDING_DIM=192
VOICE_ONLY_VOICEPRINT_THRESHOLD=0.70
VOICE_ONLY_DUPLICATE_THRESHOLD=0.82
VOICE_ONLY_REJECT_DUPLICATE=true
VOICE_ONLY_DUPLICATE_TOP_K=5

VOICE_ONLY_STORAGE_BACKEND=postgres
VOICE_ONLY_POSTGRES_DSN=postgresql://postgres:postgres@192.168.2.102:5435/voiceprint_db
VOICE_ONLY_POSTGRES_SCHEMA=voiceprint
VOICE_ONLY_POSTGRES_POOL_MIN_SIZE=1
VOICE_ONLY_POSTGRES_POOL_MAX_SIZE=10
```

## 6. 数据库

数据库脚本：

```text
docs/postgresql_pgvector_voice_only_camplus.sql
```

数据库结构说明：

```text
docs/voice_only_camplus_database.md
```

核心表：

| 表 | 说明 |
| --- | --- |
| `voiceprint.voiceprint_templates` | 声纹模板表，保存 `embedding vector(192)`。 |
| `voiceprint.voiceprint_enrollments` | 注册审计表。 |
| `voiceprint.voiceprint_verifications` | 验证审计表。 |

查看 embedding：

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

注册前查重查询：

```sql
SELECT
    user_id,
    id AS template_id,
    1 - (embedding <=> $1::vector) AS voiceprint_score
FROM voiceprint.voiceprint_templates
WHERE is_active = true
  AND user_id <> $2
ORDER BY embedding <=> $1::vector
LIMIT 5;
```

TopK 是找最相似的前 K 个候选。当前默认 `K=5`，只要其中任意候选分数大于等于 `VOICE_ONLY_DUPLICATE_THRESHOLD`，就认为疑似同一真实人重复注册。

## 7. 启动

安装依赖：

```powershell
pip install -r requirements-voice-only.txt
```

下载模型：

```powershell
.\scripts\download-campplus-model.ps1
```

启动后端：

```powershell
.\scripts\start-voice-only.ps1
```

健康检查：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

## 8. API

详细接口见：

```text
docs/voice_only_camplus_api.md
```

最小调用：

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/enroll `
  -F user_id=user001 `
  -F "audio=@E:\test_audio\user001.wav"
```

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/verify `
  -F user_id=user001 `
  -F "audio=@E:\test_audio\user001_verify.wav"
```

## 9. 前端测试

启动前端：

```powershell
.\scripts\start-frontend.ps1
```

访问：

```text
http://127.0.0.1:5173/
```

页面顶部选择：

```text
纯声纹
```

## 10. 生产注意事项

- 当前纯声纹项目不做内容校验，无法单独防止录音重放。
- 正式环境建议接入外部活体、设备指纹、ASR challenge 或风控系统。
- 声纹 embedding 和音频属于敏感生物识别数据，需要加密、审计和访问控制。
- 阈值 `VOICE_ONLY_VOICEPRINT_THRESHOLD` 必须用真实业务样本评估后再定。
- 重复声纹阈值 `VOICE_ONLY_DUPLICATE_THRESHOLD` 也必须用真实业务样本评估，不能只用 AI 生成音频决定。
- 更换模型后必须确认 embedding 维度，必要时新建表或重新注册。
