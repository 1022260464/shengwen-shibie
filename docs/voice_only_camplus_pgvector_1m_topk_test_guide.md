# 纯声纹 pgvector 100 万用户 TopK 查重测试说明

测试目标：

- 使用 100 万条模拟声纹模板测试 pgvector TopK 相似声纹查询。
- 验证主业务“根据新声纹向量查相似 user_id 做身份查重”的数据库耗时。
- 观察 HNSW 索引创建过程、查询耗时分布和候选用户返回结果。

## 1. 主业务查询逻辑

纯声纹注册查重不是只按 `user_id` 查询一条记录。

主业务流程是：

```text
新用户注册音频
-> CAM++ 提取 192 维声纹向量
-> 使用该向量在全库 active 声纹模板里做 TopK 相似搜索
-> 返回最相似的 user_id 和 voiceprint_score
-> 如果最高分 >= duplicate_threshold，认为疑似同一真实人重复注册
```

核心 SQL：

```sql
SELECT
    user_id,
    1 - (embedding <=> $1::vector) AS voiceprint_score
FROM voiceprint.voiceprint_templates_simulation
WHERE is_active = true
ORDER BY embedding <=> $1::vector
LIMIT 5;
```

说明：

- `$1::vector` 是当前音频提取出来的新声纹向量。
- `<=>` 是 pgvector 的 cosine distance，值越小越像。
- `1 - (embedding <=> vector)` 转成相似度分数，值越接近 `1` 越像。
- `LIMIT 5` 对应 `VOICE_ONLY_DUPLICATE_TOP_K=5`。
- `duplicate_threshold=0.82` 对应 `VOICE_ONLY_DUPLICATE_THRESHOLD=0.82`。

真实业务表还会排除当前用户：

```sql
SELECT
    id AS template_id,
    user_id,
    1 - (embedding <=> $1::vector) AS voiceprint_score
FROM voiceprint.voiceprint_templates
WHERE is_active = true
  AND user_id <> $2
ORDER BY embedding <=> $1::vector
LIMIT $3;
```

## 2. 测试表和数据

测试脚本：

```text
scripts/simulate_pgvector_100k.py
```

测试表：

```text
voiceprint.voiceprint_templates_simulation
```

测试规模：

```text
用户数：1000000
embedding 维度：192
TopK：5
重复声纹阈值：0.82
TopK 查询次数：5000
```

## 3. 执行命令

在已经写入 100 万条模拟数据后，执行：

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

参数说明：

| 参数 | 含义 |
| --- | --- |
| `--users 1000000` | 按 100 万用户规模生成随机查询范围。 |
| `--skip-seed` | 跳过写入数据，复用已有 100 万行。 |
| `--lookup-queries 0` | 不测试 `user_id` 1:1 查询。 |
| `--topk-queries 5000` | 执行 5000 次向量 TopK 查询。 |
| `--topk 5` | 每次返回最相似的 5 个用户。 |
| `--duplicate-threshold 0.82` | 相似度大于等于 0.82 时认为疑似重复身份。 |
| `--print-samples 10` | 打印前 10 次查询的候选用户详情。 |
| `--lock-timeout-ms 10000` | DDL 等锁最多等待 10000ms。 |

脚本默认会确保 HNSW 索引存在。如果索引不存在，会先创建索引。

## 4. HNSW 索引创建

脚本会执行：

```sql
CREATE INDEX IF NOT EXISTS idx_voiceprint_templates_simulation_embedding_hnsw
ON voiceprint.voiceprint_templates_simulation
USING hnsw (embedding vector_cosine_ops);
```

如果输出停在：

```text
creating_hnsw_index=true
```

通常表示 PostgreSQL 正在创建 HNSW 索引。100 万条 192 维向量首次建 HNSW 可能需要几分钟或更久。

这不一定是遇到锁。`--lock-timeout-ms 10000` 只限制等锁时间，不限制建索引耗时。

## 5. 查看建索引进度

查询 PostgreSQL 当前建索引进度：

```sql
SELECT
    pid,
    datname,
    relid::regclass AS table_name,
    index_relid::regclass AS index_name,
    phase,
    lockers_total,
    lockers_done,
    current_locker_pid,
    blocks_total,
    blocks_done,
    tuples_total,
    tuples_done,
    partitions_total,
    partitions_done
FROM pg_stat_progress_create_index;
```

重点看：

```text
phase
blocks_total
blocks_done
tuples_done
```

进度可以粗略按下面计算：

```text
blocks_done / blocks_total
```

例如：

```text
blocks_total = 111112
blocks_done  = 54010
```

表示大约：

```text
54010 / 111112 = 48.6%
```

注意：

- `tuples_done` 不是最终索引总条数。
- `tuples_total = 0` 不表示表里没有数据。
- 最终索引目标仍然是为表里的 100 万条 embedding 建相似搜索结构。

## 6. 查看是否被锁阻塞

查询是否存在锁等待：

```sql
SELECT
    blocked.pid AS blocked_pid,
    blocked.wait_event_type AS blocked_wait_type,
    blocked.wait_event AS blocked_wait_event,
    now() - blocked.query_start AS blocked_for,
    blocked.query AS blocked_query,
    blocker.pid AS blocker_pid,
    blocker.state AS blocker_state,
    now() - blocker.query_start AS blocker_for,
    blocker.query AS blocker_query
FROM pg_stat_activity blocked
JOIN pg_locks blocked_locks
    ON blocked_locks.pid = blocked.pid
   AND NOT blocked_locks.granted
JOIN pg_locks blocker_locks
    ON blocker_locks.locktype = blocked_locks.locktype
   AND blocker_locks.database IS NOT DISTINCT FROM blocked_locks.database
   AND blocker_locks.relation IS NOT DISTINCT FROM blocked_locks.relation
   AND blocker_locks.page IS NOT DISTINCT FROM blocked_locks.page
   AND blocker_locks.tuple IS NOT DISTINCT FROM blocked_locks.tuple
   AND blocker_locks.virtualxid IS NOT DISTINCT FROM blocked_locks.virtualxid
   AND blocker_locks.transactionid IS NOT DISTINCT FROM blocked_locks.transactionid
   AND blocker_locks.classid IS NOT DISTINCT FROM blocked_locks.classid
   AND blocker_locks.objid IS NOT DISTINCT FROM blocked_locks.objid
   AND blocker_locks.objsubid IS NOT DISTINCT FROM blocked_locks.objsubid
   AND blocker_locks.pid <> blocked_locks.pid
JOIN pg_stat_activity blocker
    ON blocker.pid = blocker_locks.pid
WHERE blocker_locks.granted;
```

如果没有返回行，通常说明当前没有被其他 SQL 阻塞。

## 7. 查看数据库正在执行什么

查询当前数据库活动：

```sql
SELECT
    pid,
    state,
    wait_event_type,
    wait_event,
    now() - query_start AS running_for,
    query
FROM pg_stat_activity
WHERE datname = 'voiceprint_db'
ORDER BY query_start;
```

如果看到：

```text
CREATE INDEX IF NOT EXISTS idx_voiceprint_templates_simulation_embedding_hnsw
```

并且 `state=active`，通常说明索引仍在创建。

## 8. 输出结果怎么看

前 10 次查询会打印候选用户：

```text
topk_query index=1 topk=5 vector_search_ms=8.123 top_score=0.734521 duplicate_threshold=0.820000 duplicate_hit=false candidates=[sim-user-123456:0.734521,sim-user-654321:0.721105]
```

字段含义：

| 字段 | 含义 |
| --- | --- |
| `vector_search_ms` | 本次 TopK 查询耗时，单位毫秒。 |
| `top_score` | Top1 候选相似度。 |
| `duplicate_threshold` | 重复身份判断阈值。 |
| `duplicate_hit` | Top1 是否达到重复身份阈值。 |
| `candidates` | TopK 相似用户 id 和相似度分数。 |

最终统计：

```text
topk_vector_search_ms: count=5000, avg=..., p50=..., p95=..., p99=..., max=...
topk_duplicate_hits: threshold=0.820000, hit_count=..., query_count=5000, hit_rate=...
```

重点看：

- `avg`：平均查询耗时。
- `p50`：一半查询低于这个耗时。
- `p95`：95% 查询低于这个耗时。
- `p99`：99% 查询低于这个耗时。
- `max`：最慢一次查询。
- `hit_count`：随机测试向量中命中重复阈值的次数。

## 9. 结果记录模板

执行完成后，把终端输出补到这里。

```text
hnsw_index_done elapsed=
row_count=

topk_query index=1 ...
topk_query index=2 ...
topk_query index=3 ...
topk_query index=4 ...
topk_query index=5 ...
topk_query index=6 ...
topk_query index=7 ...
topk_query index=8 ...
topk_query index=9 ...
topk_query index=10 ...

topk_vector_search_ms: count=5000, avg=, p50=, p95=, p99=, max=
topk_duplicate_hits: threshold=0.820000, hit_count=, query_count=5000, hit_rate=
```

## 10. 结论填写模板

```text
100 万用户规模下，pgvector HNSW TopK=5 声纹查重：

平均耗时：
p50：
p95：
p99：
最大耗时：

是否满足注册前查重业务：
需要继续观察的问题：
```
