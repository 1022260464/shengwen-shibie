# 纯声纹 pgvector 100 万用户 1:1 查询测试报告

测试日期：2026-05-21

测试目标：

- 验证 PostgreSQL + pgvector 在 100 万声纹用户规模下的数据写入和按 `user_id` 查询表现。
- 观察验证阶段 1:1 声纹模板查询的平均耗时、分位耗时和最大耗时。
- 明确本次未测试全库向量 TopK 查重能力。
- 说明 `--skip-btree-index` 参数的实际含义，避免误解为完全无索引测试。

## 重要修正：主业务应测试 TopK 查重

本报告里的已完成测试只覆盖了 `user_id` 精确查询，不能代表当前主业务。

当前纯声纹注册主业务是：

```text
新音频 -> CAM++ 提取 192 维声纹向量
-> 使用该声纹向量在全库 active 模板里做 TopK 相似搜索
-> 返回相似 user_id 和 voiceprint_score
-> 如果最高分 >= VOICE_ONLY_DUPLICATE_THRESHOLD，认为疑似同一真实人重复注册
```

因此 100 万用户规模下应重新执行 TopK 查重测试。

当前脚本已经调整为默认执行 TopK 查重：

```powershell
python scripts\simulate_pgvector_100k.py `
  --users 1000000 `
  --skip-seed `
  --lookup-queries 0 `
  --topk-queries 5000 `
  --topk 5 `
  --duplicate-threshold 0.82 `
  --print-samples 10 `
  --lock-timeout-ms 10000
```

说明：

- `--skip-seed`：复用已经写入的 100 万行数据，不重新插入。
- `--lookup-queries 0`：不再测试 1:1 `user_id` 查询。
- `--topk-queries 5000`：执行 5000 次全库向量 TopK 查询。
- `--topk 5`：返回最相似的 5 个候选，对应 `VOICE_ONLY_DUPLICATE_TOP_K=5`。
- `--duplicate-threshold 0.82`：对应 `VOICE_ONLY_DUPLICATE_THRESHOLD=0.82`。
- 默认会确保 HNSW 索引存在；如果故意测试无 HNSW 的全库扫描，才加 `--skip-hnsw`。

样例输出会包含：

```text
topk_query index=1 topk=5 vector_search_ms=... top_score=... duplicate_threshold=0.820000 duplicate_hit=false candidates=[sim-user-xxxxxx:0.xxxxxx,...]
topk_vector_search_ms: count=5000, avg=..., p50=..., p95=..., p99=..., max=...
topk_duplicate_hits: threshold=0.820000, hit_count=..., query_count=5000, hit_rate=...
```

其中 `candidates` 就是本次声纹向量查到的相似用户 id 和相似度分数。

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
用户数：1000000
embedding 维度：192
查询方式：验证阶段按 user_id 查询 active 模板
TopK 向量检索：本次跳过
```

执行命令：

```powershell
python scripts\simulate_pgvector_100k.py `
  --users 1000000 `
  --reset `
  --skip-btree-index `
  --batch-size 5000 `
  --lookup-queries 5000 `
  --topk-queries 0 `
  --print-samples 10 `
  --lock-timeout-ms 10000
```

## 2. 参数说明

本次参数含义：

| 参数 | 含义 |
| --- | --- |
| `--users 1000000` | 生成 100 万个模拟用户。 |
| `--reset` | 删除并重建模拟表。 |
| `--skip-btree-index` | 跳过脚本额外创建的 `idx_*_active_user` partial index。 |
| `--batch-size 5000` | 每批写入 5000 行。 |
| `--lookup-queries 5000` | 执行 5000 次按 `user_id` 查询。 |
| `--topk-queries 0` | 不执行向量 TopK 查询。 |
| `--print-samples 10` | 打印前 10 条查询样例。 |
| `--lock-timeout-ms 10000` | DDL 锁等待超时时间为 10000ms。 |

注意：

`--skip-btree-index` 不等于完全无索引。

脚本建表时包含：

```sql
user_id TEXT NOT NULL UNIQUE
```

PostgreSQL 会为 `UNIQUE` 约束自动创建唯一 B-tree 索引。因此本次查询仍然可以通过 `user_id` 的唯一索引定位记录，只是没有额外创建下面这种 partial index：

```sql
CREATE INDEX IF NOT EXISTS idx_voiceprint_templates_simulation_active_user
    ON voiceprint.voiceprint_templates_simulation (user_id)
    WHERE is_active;
```

所以本次结果可以理解为：

```text
100 万行数据规模下，依赖 user_id 唯一索引进行 1:1 模板查询的表现。
```

它不是：

```text
100 万行完全无索引全表扫描查询的表现。
```

## 3. 数据写入结果

关键输出：

```text
connect_done=true
lock_timeout_ms=10000
ensure_table_start=true
btree_index_skipped=true
ensure_table_done=true
count_rows_done current_rows=0
seed_start current_rows=0, target_users=1000000, need_insert=1000000, batch_size=5000
seeded=1000000/1000000, inserted=1000000/1000000, progress=100.00%, speed=4577.8 rows/s, elapsed=3m38s, eta=0s
seed_done rows=1000000, total_rows=1000000, elapsed=3m38s, speed=4577.7 rows/s
row_count=1000000
```

写入结论：

```text
写入行数：1000000
总耗时：3m38s
平均写入速度：4577.7 rows/s
最终表行数：1000000
```

本次使用 `--reset` 重建模拟表，并从 0 写入到 100 万行。

## 4. 1:1 查询测试结果

前 10 条查询样例：

```text
lookup_query index=1 user_id=sim-user-261630 db_lookup_ms=3.803
lookup_query index=2 user_id=sim-user-153262 db_lookup_ms=3.217
lookup_query index=3 user_id=sim-user-372413 db_lookup_ms=3.951
lookup_query index=4 user_id=sim-user-057608 db_lookup_ms=2.676
lookup_query index=5 user_id=sim-user-980540 db_lookup_ms=3.510
lookup_query index=6 user_id=sim-user-346784 db_lookup_ms=9.802
lookup_query index=7 user_id=sim-user-927628 db_lookup_ms=4.053
lookup_query index=8 user_id=sim-user-314088 db_lookup_ms=11.067
lookup_query index=9 user_id=sim-user-513066 db_lookup_ms=9.741
lookup_query index=10 user_id=sim-user-411574 db_lookup_ms=5.380
```

5000 次查询统计：

```text
lookup_by_user_id_ms: count=5000, avg=3.180, p50=2.464, p95=6.517, p99=12.407, max=41.404
```

统计结论：

| 指标 | 耗时 |
| --- | ---: |
| 查询次数 | 5000 |
| 平均耗时 | 3.180ms |
| 中位数 p50 | 2.464ms |
| p95 | 6.517ms |
| p99 | 12.407ms |
| 最大值 | 41.404ms |

这说明在 100 万用户规模下，验证阶段按 `user_id` 查询单个用户声纹模板仍然保持毫秒级。

## 5. TopK 向量检索结果

本次命令设置：

```text
--topk-queries 0
```

输出：

```text
topk_vector_search_ms: skipped
```

因此本报告不能用于评估：

- 注册前全库相似声纹查重。
- 黑名单声纹搜索。
- 多账号声纹碰撞排查。
- 100 万向量规模下 HNSW TopK 查询耗时。

如果要评估 100 万用户规模下的注册查重，需要重新执行带 HNSW 的 TopK 测试，例如：

```powershell
python scripts\simulate_pgvector_100k.py `
  --users 1000000 `
  --skip-seed `
  --with-hnsw `
  --lookup-queries 1000 `
  --topk-queries 100 `
  --print-samples 10 `
  --lock-timeout-ms 10000
```

如果 HNSW 索引不存在，首次创建索引可能明显耗时，需要单独记录索引构建时间。

## 6. 和 10 万用户测试对比

已有 10 万用户测试结果：

```text
lookup_by_user_id_ms: count=1000, avg=3.483, p50=2.400, p95=7.839, p99=15.056, max=54.704
topk_vector_search_ms: count=20, avg=7.397, p50=5.124, p95=17.267, p99=17.267, max=19.709
```

本次 100 万用户测试结果：

```text
lookup_by_user_id_ms: count=5000, avg=3.180, p50=2.464, p95=6.517, p99=12.407, max=41.404
topk_vector_search_ms: skipped
```

对比说明：

- 100 万用户下，按 `user_id` 查询仍为毫秒级。
- 本次 100 万测试的 lookup 查询次数更多，统计结果更稳定。
- 由于测试时间、数据库缓存、机器负载、索引状态不同，不能只按单次结果判断 10 万和 100 万谁更快。
- 两次结果共同说明：验证阶段的数据库查询不是当前链路的主要瓶颈。
- 100 万规模下的 TopK 查重还需要单独测试，不能沿用 10 万 TopK 数据外推。

## 7. 对业务链路的含义

纯声纹验证阶段的核心流程是：

```text
user_id + audio
-> 按 user_id 查询该用户 active 声纹模板
-> 提取本次音频 embedding
-> 做 1:1 cosine similarity
-> 返回是否同一人
```

数据库查询部分是：

```sql
SELECT embedding::text
FROM voiceprint.voiceprint_templates_simulation
WHERE user_id = $1
  AND is_active = true;
```

在 `user_id` 有索引的情况下，数据库不会逐行扫描 100 万条记录，而是通过索引快速定位目标用户。

因此在线验证的主要耗时通常更可能来自：

- 音频上传。
- FFmpeg 转码。
- CAM++ ONNX 推理。
- 网络往返。
- 并发压力下的数据库连接池排队。

## 8. 本项目结论

本次 100 万用户模拟结果说明：

```text
100 万行声纹模板数据下，按 user_id 做 1:1 模板查询：
avg=3.180ms，p50=2.464ms，p95=6.517ms，p99=12.407ms，max=41.404ms。
```

对于当前纯声纹在线验证场景，这个数据库查询性能是可以接受的。

需要注意的是，本报告只证明了 `user_id` 精确查询的表现，不证明 100 万向量全库 TopK 查重的表现。注册查重、黑名单搜索和多账号碰撞排查应继续做 HNSW TopK 压测。
