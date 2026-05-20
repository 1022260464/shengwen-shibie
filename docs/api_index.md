# API 文档入口

本仓库包含两套不同的后端项目，API 不能混用。

## 纯声纹识别服务 API

适用于当前主线：

```text
voice_only.main:app
```

业务入参只有：

```text
user_id + audio
```

接口文档：

- [纯声纹识别服务 API](voice_only_camplus_api.md)

## 完整挑战验证服务 API

适用于随机数字防重放 MVP：

```text
app.main:app
```

业务流程包含：

```text
challenge -> TTS 可选 -> enroll -> verify
```

接口文档：

- [完整挑战验证服务 API](full_challenge_api.md)

## 快速区别

| 项目 | 注册接口 | 验证接口 | 验证必填字段 | 是否 ASR | 是否 challenge |
| --- | --- | --- | --- | --- | --- |
| 纯声纹 | `POST /api/enroll` | `POST /api/verify` | `user_id`, `audio` | 否 | 否 |
| 完整挑战 | `POST /api/enroll` | `POST /api/verify` | `user_id`, `challenge_id`, `audio` | 是 | 是 |

如果前端只接纯声纹项目，请只看：

```text
docs/voice_only_camplus_api.md
```
