# 纯声纹识别服务运维说明

本文档只面向纯声纹项目：

```text
voice_only.main:app
CAM++ ONNX
PostgreSQL + pgvector vector(192)
```

## 1. 服务组成

| 服务 | 说明 | 默认地址 |
| --- | --- | --- |
| 纯声纹后端 | FastAPI，提供注册和验证接口 | `http://127.0.0.1:8000` |
| Vue 前端 | 选择 `纯声纹` 模式测试 | `http://127.0.0.1:5173` |
| PostgreSQL | pgvector 数据库 | `192.168.2.102:5435` |
| CAM++ ONNX | 本地模型文件 | `models/campplus/campplus_cn_en_common_200k.onnx` |

## 2. 数据库信息

```text
类型：PostgreSQL + pgvector
宿主机：192.168.2.102
端口：5435
容器端口：5432
数据库：voiceprint_db
用户：postgres
密码：postgres
schema：voiceprint
Compose 目录：/home/data/ai_vector_db
```

启动数据库：

```bash
cd /home/data/ai_vector_db
docker compose up -d
```

连接数据库：

```bash
psql -h 192.168.2.102 -p 5435 -U postgres -d voiceprint_db
```

## 3. 建表

建表脚本：

```text
docs/postgresql_pgvector_voice_only_camplus.sql
```

DBeaver 执行建议：

1. 打开脚本。
2. `Ctrl + A` 全选。
3. 使用“执行脚本”，不要只执行当前 SQL。
4. 刷新 `Schemas -> voiceprint -> Tables`。

自检 SQL：

```sql
SELECT table_schema, table_name
FROM information_schema.tables
WHERE table_schema = 'voiceprint'
ORDER BY table_name;
```

应看到：

```text
voiceprint_templates
voiceprint_enrollments
voiceprint_verifications
```

## 4. 后端部署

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

期望看到：

```json
{
  "status": "ok",
  "mode": "voiceprint_only",
  "voiceprint_backend": "campplus_onnx",
  "duplicate_threshold": 0.82,
  "reject_duplicate": true,
  "embedding_dim": 192,
  "storage_backend": "postgres"
}
```

## 5. 前端测试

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
纯声纹
```

## 6. 日常接口测试

注册：

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/enroll `
  -F user_id=user001 `
  -F "audio=@E:\test_audio\user001.wav"
```

重复声纹查重测试，用同一段音频注册另一个 `user_id`：

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/enroll `
  -F user_id=user002 `
  -F "audio=@E:\test_audio\user001.wav"
```

如果查重生效，第二次应返回：

```text
enrolled=false
reasons=["duplicate_voiceprint"]
duplicate_candidates 或 duplicate_top_candidates 中出现 user001
```

验证：

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/verify `
  -F user_id=user001 `
  -F "audio=@E:\test_audio\user001_verify.wav"
```

## 7. 数据查询

查看模板：

```sql
SELECT
    id,
    user_id,
    model_name,
    embedding_dim,
    left(embedding::text, 300) AS embedding_preview,
    is_active,
    created_at
FROM voiceprint.voiceprint_templates
ORDER BY created_at DESC;
```

查看注册记录：

```sql
SELECT
    user_id,
    enrolled,
    voiceprint_backend,
    reasons,
    created_at
FROM voiceprint.voiceprint_enrollments
ORDER BY created_at DESC;
```

查看验证记录：

```sql
SELECT
    user_id,
    passed,
    voiceprint_match,
    voiceprint_score,
    voiceprint_threshold,
    reasons,
    created_at
FROM voiceprint.voiceprint_verifications
ORDER BY created_at DESC;
```

## 8. 10 万用户模拟压测

仓库提供了一个独立模拟脚本，只写入模拟表，不污染真实业务表：

```text
scripts/simulate_pgvector_100k.py
```

本次 10 万用户模拟结果已整理为测试报告：

```text
docs/voice_only_camplus_pgvector_100k_test_report.md
```

默认模拟表：

```text
voiceprint.voiceprint_templates_simulation
```

初始化 10 万条 192 维模拟声纹，并测试按 `user_id` 查询和全库 TopK：

```powershell
python scripts/simulate_pgvector_100k.py --reset --users 100000 --with-hnsw
```

扩容到 100 万数据，并在终端打印进度：

```powershell
python scripts\simulate_pgvector_100k.py `
  --users 1000000 `
  --append-missing `
  --skip-btree-index `
  --batch-size 5000 `
  --lookup-queries 5000 `
  --topk-queries 50 `
  --with-hnsw `
  --print-samples 10
```

扩容到 1000 万数据会非常耗时，建议单独长时间运行，并先确认磁盘和数据库资源：

```powershell
python scripts\simulate_pgvector_100k.py `
  --users 10000000 `
  --append-missing `
  --skip-btree-index `
  --batch-size 10000 `
  --lookup-queries 10000 `
  --topk-queries 100 `
  --with-hnsw `
  --print-samples 10
```

插入进度会打印：

```text
seed_start current_rows=123456, target_users=1000000, need_insert=876544, batch_size=5000
seeded=173456/1000000, inserted=50000/876544, progress=5.70%, speed=1234.5 rows/s, elapsed=40s, eta=11m09s
```

如果卡在 `ensure_table_start` 或 DBeaver 里看到 `CREATE INDEX ... idx_voiceprint_templates_simulation_active_user` 等 relation lock，通常是已有插入事务和建索引互相等待。扩容已有模拟表时可以加：

```powershell
--skip-btree-index
```

因为这张模拟表的 `user_id` 唯一约束已经会生成索引，扩容时不必反复确认额外的 partial index。

如果数据已经插入过，只想重复测试查询：

```powershell
python scripts/simulate_pgvector_100k.py --skip-seed --users 100000 --with-hnsw
```

脚本默认会打印前 5 次查询明细，例如：

```text
lookup_query index=1 user_id=sim-user-083214 db_lookup_ms=2.731
topk_query index=1 topk=10 vector_search_ms=8.924
```

如果想打印前 20 次查询明细：

```powershell
python scripts/simulate_pgvector_100k.py --skip-seed --users 100000 --with-hnsw --print-samples 20
```

如果不想打印单条明细，只看统计结果：

```powershell
python scripts/simulate_pgvector_100k.py --skip-seed --users 100000 --with-hnsw --print-samples 0
```

只测当前业务最核心的 1:1 查询，可以减少 TopK 次数：

```powershell
python scripts/simulate_pgvector_100k.py --skip-seed --users 100000 --topk-queries 0
```

输出示例字段：

```text
lookup_by_user_id_ms: 按 user_id 查询 active 模板耗时
topk_vector_search_ms: pgvector 全库相似声纹 TopK 耗时
```

注意：

- `lookup_by_user_id_ms` 更接近当前线上验证业务。
- `topk_vector_search_ms` 更接近注册前声纹查重、黑名单、重复注册、全库找相似声纹业务。
- `--with-hnsw` 会创建 HNSW 索引，首次创建可能耗时较长。

模拟脚本复用同一个数据库连接；真实接口如果不使用连接池，`duplicate_lookup_ms` 会包含建连成本，可能明显高于脚本结果。当前后端已使用 `psycopg_pool` 连接池，配置如下：

```env
VOICE_ONLY_POSTGRES_POOL_MIN_SIZE=1
VOICE_ONLY_POSTGRES_POOL_MAX_SIZE=10
```

修改连接池配置或依赖后需要重启后端。

## 9. 常见故障

### campplus_model_not_found

原因：模型文件不存在。

处理：

```powershell
.\scripts\download-campplus-model.ps1
```

或修改 `.env`：

```env
CAMPPLUS_ONNX_MODEL_PATH=实际模型路径
```

### campplus_dependencies_missing

原因：缺少 `onnxruntime` 或 `kaldi-native-fbank`。

处理：

```powershell
pip install -r requirements-voice-only.txt
```

### storage_unavailable

原因：数据库连接、密码、schema、表或权限异常。

检查：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

然后确认 `.env`：

```env
VOICE_ONLY_POSTGRES_DSN=postgresql://postgres:正确密码@192.168.2.102:5435/voiceprint_db
VOICE_ONLY_POSTGRES_SCHEMA=voiceprint
VOICE_ONLY_POSTGRES_POOL_MIN_SIZE=1
VOICE_ONLY_POSTGRES_POOL_MAX_SIZE=10
VOICE_ONLY_DUPLICATE_THRESHOLD=0.82
VOICE_ONLY_REJECT_DUPLICATE=true
VOICE_ONLY_DUPLICATE_TOP_K=5
```

注册前重复声纹查重配置：

| 配置 | 说明 |
| --- | --- |
| `VOICE_ONLY_DUPLICATE_THRESHOLD` | 注册时判断“不同 user_id 是否疑似同一真实人”的相似度阈值。 |
| `VOICE_ONLY_REJECT_DUPLICATE` | 命中重复声纹时是否拒绝注册。 |
| `VOICE_ONLY_DUPLICATE_TOP_K` | 注册时全库查最相似的前 K 个 active 声纹。 |

如果注册查重耗时偏高，优先检查：

- 后端是否已重启并加载连接池代码。
- 是否已执行 `pip install -r requirements-voice-only.txt` 安装 `psycopg_pool`。
- HNSW 索引 `idx_voiceprint_templates_embedding_hnsw` 是否存在。
- 返回的 `duplicate_top_candidates` 分数是否低于阈值。

### password authentication failed

原因：数据库密码错误。

处理：

1. 用 DBeaver 或 psql 确认真实密码。
2. 更新 `.env` 的 `VOICE_ONLY_POSTGRES_DSN`。
3. 重启后端。

### 验证表没有数据

确认查询的是：

```sql
SELECT *
FROM voiceprint.voiceprint_verifications
ORDER BY created_at DESC;
```

同时确认后端连接的是 PostgreSQL：

```json
"storage_backend": "postgres"
```

### voiceprint_not_enrolled

原因：当前 `user_id` 没有 active 模板。

检查：

```sql
SELECT user_id, is_active, created_at
FROM voiceprint.voiceprint_templates
WHERE user_id = 'user001'
ORDER BY created_at DESC;
```

### 不同 user_id 用同一段音频仍注册成功

排查顺序：

1. 确认后端已经重启：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

应看到：

```json
"duplicate_threshold": 0.82,
"reject_duplicate": true
```

2. 用完全同一个音频文件测试两个不同用户。

3. 查看第二次返回：

```text
duplicate_top_candidates
duplicate_candidates
reasons
```

如果 `duplicate_top_candidates` 最高分低于 `VOICE_ONLY_DUPLICATE_THRESHOLD`，说明模型认为相似度不足，需要结合真实样本重新调阈值。

如果返回里没有 `duplicate_top_candidates`，说明后端仍是旧版本。

## 10. 数据留存

数据库保存：

```text
user_id
192 维 embedding
模型名
音频文件名
注册记录
验证记录
失败原因
时间
```

音频文件保存：

```text
data/voice_only/audio/enroll/
data/voice_only/audio/verify/
```

生产建议：

- 原始音频迁移到对象存储。
- embedding 和音频访问做权限隔离。
- 开启数据库审计。
- 制定数据删除和脱敏策略。
- 遵守当地生物识别数据合规要求。

## 11. 升级流程

模型升级前确认：

1. 新模型 embedding 维度。
2. pgvector 表维度是否匹配。
3. 旧模板是否需要重新注册。
4. 新阈值是否经过真实样本评估。
5. 是否需要新建模型版本字段或新表。

当前 CAM++ ONNX 是 192 维。如果换为其他模型，不要直接复用旧表和旧阈值。
