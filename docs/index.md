# 文档总入口

本目录按“两套项目”组织文档。文件命名规则：

```text
项目名_文档类型.md
总入口_统一使用_index.md
```

## 纯声纹识别服务

项目名：

```text
voice_only_camplus
```

文档：

- [项目说明](voice_only_camplus_project.md)
- [API 文档](voice_only_camplus_api.md)
- [运维说明](voice_only_camplus_operations.md)
- [数据库说明](voice_only_camplus_database.md)
- [10 万用户 pgvector 测试报告](voice_only_camplus_pgvector_100k_test_report.md)
- [建表脚本](postgresql_pgvector_voice_only_camplus.sql)

## 完整挑战验证服务

项目名：

```text
full_challenge
```

文档：

- [项目说明](full_challenge_project.md)
- [API 文档](full_challenge_api.md)
- [运维说明](full_challenge_operations.md)
- [建表脚本](postgresql_pgvector.sql)

## 专题入口

- [API 文档入口](api_index.md)
- [运维文档入口](operations_index.md)
- [声纹模型选型参考](voiceprint_model_reference.md)

## 命名对照

| 类型 | 纯声纹 | 完整挑战 |
| --- | --- | --- |
| 项目说明 | `voice_only_camplus_project.md` | `full_challenge_project.md` |
| API 文档 | `voice_only_camplus_api.md` | `full_challenge_api.md` |
| 运维说明 | `voice_only_camplus_operations.md` | `full_challenge_operations.md` |
