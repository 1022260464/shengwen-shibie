# 纯声纹模型选型参考

本文档用于纯声纹后端 `voice_only.main:app` 的模型选型。

当前业务只接收：

```text
user_id + audio
```

ASR 已在外部服务器由 CAM++ 相关能力处理，本后端只关注：

```text
音频规格化 -> 声纹 embedding -> 注册/比对
```

注意：CAM++ 是说话人验证/声纹模型，不是文本 ASR 模型。

## 选型原则

研究阶段目标：

```text
优先跑通链路
优先低硬件要求
优先易部署
先接受精度一般，后续逐步提升
```

推荐路线：

```text
阶段 1：MockVoiceprint
阶段 2：CAM++ ONNX 192 维
阶段 3：WeSpeaker english 256 维
阶段 4：3D-Speaker ERes2NetV2 / ERes2Net-large / 多模板融合
```

## 阶段 1：最小研究模型

### 模型

```text
MockVoiceprint
```

当前代码已有：

```text
app/voiceprint.py -> MockVoiceprint
```

配置：

```env
VOICEPRINT_BACKEND=mock
VOICEPRINT_THRESHOLD=0.72
```

### 用途

只用于：

```text
前后端接口联调
文件上传测试
音频规格化测试
数据库链路测试
返回字段稳定性测试
```

### 硬件

```text
2 vCPU
4GB RAM
无 GPU
```

### 风险

它不是声纹模型，只是用音频文件 hash 伪造向量。不能用于真实效果评估。

## 阶段 2：推荐研究期真实模型

### 模型

```text
CAM++ ONNX
```

推荐候选：

```text
campplus-3dspeaker-200k-onnx
```

参考信息：

```text
架构：CAM++
输入：16kHz mono audio -> 80-dim fbank
输出：192 维 L2-normalized speaker embedding
推理：ONNX Runtime CPU
模型大小：约 27MB
```

### 用途

适合：

```text
研究期真实声纹验证
CPU-only 服务器
低成本试点
快速评估阈值
```

### 建议配置

```text
CPU: 2-4 vCPU
RAM: 4-8GB
GPU: 不需要
Disk: 50GB SSD
```

### pgvector 影响

如果使用 192 维 CAM++，PostgreSQL 表要从：

```sql
embedding vector(256)
```

改成：

```sql
embedding vector(192)
```

同时修改：

```sql
embedding_dim INTEGER NOT NULL DEFAULT 192
CONSTRAINT voiceprint_templates_embedding_dim_check CHECK (embedding_dim = 192)
```

### 建议配置项

后续代码接入时可以使用：

```env
VOICEPRINT_BACKEND=campplus_onnx
CAMPPLUS_MODEL_PATH=models/campplus/campplus_cn_en_common_200k.onnx
VOICEPRINT_EMBEDDING_DIM=192
VOICEPRINT_THRESHOLD=0.70
```

阈值 `0.70` 只是初始参考，必须用真实业务样本重新调。

## 阶段 3：当前项目稳定模型

### 模型

```text
WeSpeaker english
```

当前代码已有：

```text
VOICEPRINT_BACKEND=wespeaker
WESPEAKER_MODEL=english
```

当前输出：

```text
256 维 embedding
```

### 用途

适合：

```text
MVP 正式联调
小规模试点
需要较稳定跨语言泛化
```

### 建议配置

```text
CPU: 4-8 vCPU
RAM: 8-16GB
GPU: 不强制
Disk: 100GB SSD
```

### pgvector

继续使用当前 SQL：

```sql
embedding vector(256)
```

## 阶段 4：更高效果模型

### 候选模型

```text
3D-Speaker ERes2NetV2
3D-Speaker ERes2Net-large
3D-Speaker CAM++ 200k
多模板注册融合
```

### 用途

适合：

```text
真实越南用户数据评估后
需要降低误拒率/误受率
需要做黑名单声纹检索
需要跨设备、跨噪声环境稳定
```

### 建议配置

```text
CPU: 8 vCPU+
RAM: 16-32GB
GPU: 可选
Disk: 200GB+ SSD
```

## 推荐落地路线

### 第 1 周：链路打通

```env
VOICEPRINT_BACKEND=mock
```

目标：

```text
前端上传
后端保存音频
16kHz mono WAV 转换
注册/验证接口
数据库落表
```

### 第 2 周：真实 CPU 声纹

接入：

```text
CAM++ ONNX 192 维
```

目标：

```text
同人多条音频相似度分布
不同人音频相似度分布
初始阈值评估
```

### 第 3-4 周：试点模型

二选一：

```text
CAM++ ONNX 继续试点
WeSpeaker english 对照试点
```

目标：

```text
比较误拒率 FRR
比较误受率 FAR
确认阈值
确认是否需要保留多模板
```

### 生产前

必须完成：

```text
越南真实口音样本评估
设备差异评估
背景噪声评估
音频时长下限
活体/重放风险策略
阈值灰度发布
```

## 模型对比表

| 阶段 | 模型 | 维度 | GPU | 推荐用途 | pgvector |
| --- | --- | ---: | --- | --- | --- |
| 研究最小 | MockVoiceprint | 192 | 否 | 接口联调 | `vector(192)` 或 SQLite |
| 研究真实 | CAM++ ONNX | 192 | 否 | CPU-only 声纹验证 | `vector(192)` |
| 当前稳定 | WeSpeaker english | 256 | 否 | MVP/试点 | `vector(256)` |
| 高效果 | ERes2NetV2/large | 视模型而定 | 可选 | 生产优化 | 按实际维度 |

## 参考来源

- 3D-Speaker 官方仓库说明其是 speaker verification、speaker recognition、speaker diarization 工具，并列出 CAM++、ECAPA-TDNN、ERes2Net 等模型基准。
  https://github.com/modelscope/3D-Speaker

- 3D-Speaker benchmark 中 CAM++ 参数量约 7.2M，VoxCeleb1-O EER 为 0.65%，适合作为轻量高效声纹模型候选。
  https://github.com/modelscope/3D-Speaker

- `campplus-3dspeaker-200k-onnx` 模型卡标注输出 192 维 L2-normalized speaker embedding，采样率 16kHz，ONNX 文件约 27MB。
  https://huggingface.co/welcomyou/campplus-3dspeaker-200k-onnx

- SpeechBrain `spkrec-ecapa-voxceleb` 是 ECAPA-TDNN speaker verification/identification 模型，文件约 89MB，可作为备选对照模型。
  https://huggingface.co/speechbrain/spkrec-ecapa-voxceleb
