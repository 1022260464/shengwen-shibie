# 纯声纹 pgvector 10 万用户模拟测试报告

测试日期：2026-05-20

测试目标：

- 验证 PostgreSQL + pgvector 在 10 万声纹用户规模下的查询表现。
- 区分验证阶段的 1:1 声纹验证查询和注册阶段的全库向量 TopK 查重查询。
- 解释为什么大型数据库不是逐行遍历查询。
- 对比 MySQL、SQL Server 在类似场景下的可行性。

## 1. 测试环境

数据库：

```text
PostgreSQL + pgvector
地址：192.168.2.102:5435
数据库：voiceprint_db
schema：voiceprint
```

测试脚本：

```text
scripts/simulate_pgvector_100k.py
```

模拟表：

```text
voiceprint.voiceprint_templates_simulation
```

模拟数据：

```text
用户数：100000
embedding 维度：192
查询方式一：验证阶段按 user_id 查询 active 模板
查询方式二：注册阶段 pgvector 全库 TopK 相似声纹查重
```

执行命令：

```powershell
python scripts\simulate_pgvector_100k.py --skip-seed --users 100000 --with-hnsw --print-samples 20
```

## 2. 测试结果

### 2.1 数据准备和索引

输出：

```text
dsn=postgresql://postgres:***@192.168.2.102:5435/voiceprint_db
schema=voiceprint
table=voiceprint.voiceprint_templates_simulation
users=100000, dim=192
creating_hnsw_index=true
hnsw_index_done elapsed=0.01s
row_count=100000
```

说明：

- 模拟表已有 10 万条数据。
- HNSW 索引已经存在，所以本次确认索引耗时只有 `0.01s`。
- 如果首次创建 HNSW 索引，耗时会明显更长。

### 2.2 验证阶段查询：按 user_id 查询声纹模板

单条样例：

```text
lookup_query index=1 user_id=sim-user-032703 db_lookup_ms=3.734
lookup_query index=2 user_id=sim-user-019157 db_lookup_ms=3.350
lookup_query index=3 user_id=sim-user-046551 db_lookup_ms=11.172
lookup_query index=4 user_id=sim-user-007201 db_lookup_ms=1.785
lookup_query index=5 user_id=sim-user-043348 db_lookup_ms=2.824
```

1000 次统计：

```text
lookup_by_user_id_ms: count=1000, avg=3.483, p50=2.400, p95=7.839, p99=15.056, max=54.704
```

结论：

```text
平均耗时：3.483ms
中位数：2.400ms
95% 请求小于：7.839ms
99% 请求小于：15.056ms
最大值：54.704ms
```

这对纯声纹在线验证业务是可以接受的。

验证阶段不是从 10 万用户里找最像的人，而是：

```text
按 user_id 找到该用户的 active 声纹模板
再和本次音频 embedding 做 1:1 cosine similarity
```

所以数据库侧主要依赖 `user_id` 索引，查询成本很低。

### 2.3 注册阶段查询：全库向量 TopK 查重

单条样例：

```text
topk_query index=1 topk=10 vector_search_ms=12.906
topk_query index=2 topk=10 vector_search_ms=5.489
topk_query index=3 topk=10 vector_search_ms=4.759
topk_query index=4 topk=10 vector_search_ms=6.823
topk_query index=5 topk=10 vector_search_ms=19.709
```

20 次统计：

```text
topk_vector_search_ms: count=20, avg=7.397, p50=5.124, p95=17.267, p99=17.267, max=19.709
```

结论：

```text
平均耗时：7.397ms
中位数：5.124ms
95% 请求小于：17.267ms
最大值：19.709ms
```

这个结果用于评估注册前的声纹唯一性查重：

- 新 `user_id` 是否疑似使用了其他用户的同一真实人声纹。
- 黑名单声纹搜索。
- 多账号声纹碰撞排查。

它不是每次验证都必须执行的逻辑，但现在是注册接口的一部分。

## 3. 为什么大型数据库不是一个一个遍历查询

数据库在处理普通条件查询时，核心依赖索引。

当前表有类似索引：

```sql
CREATE UNIQUE INDEX IF NOT EXISTS uq_voiceprint_templates_active_user
    ON voiceprint.voiceprint_templates (user_id)
    WHERE is_active;
```

测试表也有：

```sql
CREATE INDEX IF NOT EXISTS idx_voiceprint_templates_simulation_active_user
    ON voiceprint.voiceprint_templates_simulation (user_id)
    WHERE is_active;
```

这类索引本质上类似书的目录。

查询：

```sql
SELECT embedding
FROM voiceprint.voiceprint_templates
WHERE user_id = $1
  AND is_active = true;
```

数据库不会从第 1 行扫到第 100000 行，而是走索引定位。

可以粗略理解为：

```text
没有索引：逐行扫，复杂度接近 O(N)
有 B-tree 索引：树查找，复杂度接近 O(log N)
```

10 万行时，`log N` 很小，所以按 `user_id` 查询通常是毫秒级。

## 4. 高维向量不是也要计算余弦值吗

要分两种场景。

### 4.1 验证阶段 1:1 比对

验证流程：

```text
user_id -> 查到 1 条注册 embedding -> 与当前 embedding 计算 cosine similarity
```

这时只计算一次余弦相似度。

CAM++ 当前是 192 维，所以一次计算大概就是：

```text
192 维向量点积
192 维向量范数
```

计算量很小。真正耗时通常不是这一步，而是：

- 音频上传。
- FFmpeg 转码。
- CAM++ ONNX 推理。
- 网络往返。

### 4.2 注册阶段 TopK 查重

注册查重流程：

```text
给一段新声音，从 10 万个用户里找最像的 Top10
```

朴素做法确实要计算：

```text
100000 * 192 维 cosine distance
```

这就是全表向量扫描，CPU 压力会随数据量线性增长。

pgvector 的 HNSW 索引不是简单逐行算完再排序，而是建立近似最近邻图结构。查询时沿图搜索候选点，只计算一部分更可能接近的向量，从而减少全库遍历。

代价是：

- HNSW 是近似搜索，不是严格 100% 穷举。
- 索引占用更多内存和磁盘。
- 构建索引比普通 B-tree 慢。
- 参数越追求召回率，查询越慢。

## 5. PostgreSQL + pgvector 的适用性

pgvector 支持：

- `vector` 类型。
- cosine distance。
- HNSW 索引。
- IVFFlat 索引。

当前 192 维 CAM++ embedding 在 pgvector 的 `vector` 类型能力范围内。

当前业务推荐：

```text
在线验证：按 user_id 查模板，走 B-tree/partial index
注册查重：全库 TopK，走 HNSW
风控检索：全库 TopK，走 HNSW
```

这也是为什么 PostgreSQL + pgvector 在本项目里比较合适：

- 业务数据和向量数据放在一个数据库。
- 1:1 查询非常快。
- 后续全库相似检索也能扩展。
- 不需要一开始就单独引入 Milvus、Faiss 服务。

## 6. 如果换成 MySQL

### 6.1 只做当前 1:1 验证

如果只按 `user_id` 查用户声纹模板，MySQL 也可以很快。

MySQL 可以用普通索引：

```sql
CREATE INDEX idx_voiceprint_templates_user_active
ON voiceprint_templates (user_id, is_active);
```

查询：

```sql
SELECT embedding
FROM voiceprint_templates
WHERE user_id = ?
  AND is_active = true;
```

10 万用户规模下，只要索引设计正确，MySQL 查询速度也通常是毫秒级。

但是 MySQL 普通表里如果把 embedding 存成 JSON/TEXT/BLOB，数据库本身不一定能高效做向量 TopK 检索。

### 6.2 做全库向量 TopK

MySQL 新版本文档中有 `VECTOR` 和 `DISTANCE()` / `VECTOR_DISTANCE()` 相关能力，但官方文档说明 `DISTANCE()` 目前仅适用于 MySQL HeatWave on OCI 和 MySQL AI，不包含在 MySQL Commercial 或 Community 发行版中。

因此如果使用普通 MySQL Community：

- 1:1 查询可以。
- 全库向量 TopK 不建议直接靠 MySQL 自己做。
- 如果必须做 TopK，通常要接外部向量库或搜索服务。

适合 MySQL 的方案：

```text
MySQL 保存用户、模板元数据、音频路径
Milvus/Faiss/OpenSearch/专用向量服务保存和检索 embedding
```

## 7. 如果换成 SQL Server

### 7.1 只做当前 1:1 验证

SQL Server 按 `user_id` 查询也没有问题，可以用普通索引或 filtered index：

```sql
CREATE INDEX idx_voiceprint_templates_active_user
ON voiceprint_templates (user_id)
WHERE is_active = 1;
```

当前这种 1:1 验证场景，SQL Server、PostgreSQL、MySQL 的普通索引查询性能都可以接受。

差异主要不在 `user_id` 查询，而在向量检索能力。

### 7.2 做全库向量 TopK

SQL Server 2025 / Azure SQL 已经提供 vector 数据类型和向量搜索能力。Microsoft 官方文档说明 SQL Server 支持 vector 数据类型，向量以优化的二进制格式存储，并提供 `VECTOR_DISTANCE` 等函数。

不过 Microsoft 文档也提示：

- 精确搜索适合较少向量，官方给的通用建议是 50000 个向量以内。
- 近似向量索引和向量搜索目前属于 preview 能力，适用于 SQL Server 2025、Azure SQL Database 等。

因此如果使用 SQL Server：

```text
1:1 验证：可以
10 万以上全库 TopK：建议使用 SQL Server 2025/Azure SQL 的向量索引能力，或外接向量库
```

如果是老版本 SQL Server，没有原生 vector 能力，则不建议直接在 SQL Server 里做高维向量 TopK。

## 8. 数据库选择建议

| 场景 | PostgreSQL + pgvector | MySQL | SQL Server |
| --- | --- | --- | --- |
| 按 user_id 做 1:1 声纹验证 | 适合 | 适合 | 适合 |
| 保存 192 维 embedding | 适合，原生 vector | 可存，但取决于版本和发行版能力 | SQL Server 2025 / Azure SQL 适合 |
| 全库 TopK 向量搜索 | 适合，HNSW/IVFFlat | 普通 Community 不优先推荐 | 新版本可用，部分能力仍需关注 preview 状态 |
| 10 万用户规模 | 当前测试表现良好 | 普通查询没问题 | 普通查询没问题 |
| 后续黑名单/重复注册检索 | 可直接扩展 | 建议外接向量库 | 新版本可评估，旧版本建议外接 |

## 9. 本项目结论

本次 10 万用户模拟结果说明：

```text
当前 1:1 声纹验证查询 avg=3.483ms，p95=7.839ms，p99=15.056ms。
```

这个性能对于 MVP 和早期生产规模是可以接受的。

当前系统需要分别关注：

```text
验证接口：user_id 查询 + 1:1 cosine
注册接口：TopK 查重 + 阈值判断
```

整体链路里更容易成为瓶颈的是：

- CAM++ ONNX 推理耗时。
- FFmpeg 音频转码耗时。
- 上传音频大小。
- 并发请求数。
- 音频文件存储容量。

如果业务只做验证：

```text
user_id + audio -> 1:1 声纹验证
```

PostgreSQL + pgvector 完全够用。

如果业务需要：

```text
全库查重
黑名单声纹
多账号声纹碰撞
```

当前保留的 HNSW 索引可以继续支撑 10 万级别检索；更大规模再根据压测结果评估是否迁移到专用向量数据库。

## 10. 参考资料

- pgvector 官方 README：HNSW / IVFFlat / cosine index / dimension limits  
  https://github.com/pgvector/pgvector
- MySQL 官方文档：Vector Functions  
  https://dev.mysql.com/doc/refman/9.7/en/vector-functions.html
- Microsoft Learn：SQL Server Vector Search & Vector Index  
  https://learn.microsoft.com/en-us/sql/sql-server/ai/vectors
