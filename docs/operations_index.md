# 运营文档入口

本仓库包含两套项目，请按项目分别运维。

## 纯声纹识别服务

当前主线项目。

- 后端：`voice_only.main:app`
- 模型：CAM++ ONNX
- 数据库：PostgreSQL + pgvector，`vector(192)`
- 运维文档：[纯声纹运维说明](voice_only_camplus_operations.md)

## 完整挑战验证服务

早期完整 MVP，保留用于随机数字防重放方案。

- 后端：`app.main:app`
- ASR：Whisper 越南语
- 声纹：WeSpeaker
- 数据库参考：PostgreSQL + pgvector，`vector(256)`
- 运维文档：[完整挑战运维说明](full_challenge_operations.md)

## 不要混用

- 纯声纹接口不需要 `challenge_id`。
- 完整挑战验证接口需要 `challenge_id`。
- 纯声纹 embedding 是 192 维。
- 完整挑战声纹参考表是 256 维。
- 两套项目可以共用 Vue 测试前端，但前端页面必须选择对应模式。
