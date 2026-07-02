from __future__ import annotations

import argparse
import os
import random
import re
import statistics
import time
from pathlib import Path
from typing import Iterable

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Simulate PostgreSQL + pgvector performance for voiceprint templates."
    )
    parser.add_argument("--users", type=int, default=100_000, help="Number of simulated users.")
    parser.add_argument("--dim", type=int, default=192, help="Embedding dimension.")
    parser.add_argument("--batch-size", type=int, default=1_000, help="Insert batch size.")
    parser.add_argument("--lookup-queries", type=int, default=0, help="Optional 1:1 lookup benchmark count.")
    parser.add_argument("--topk-queries", type=int, default=1_000, help="Vector TopK duplicate-check benchmark count.")
    parser.add_argument(
        "--topk",
        type=int,
        default=int(os.getenv("VOICE_ONLY_DUPLICATE_TOP_K", "5")),
        help="TopK result count for duplicate-check search.",
    )
    parser.add_argument(
        "--duplicate-threshold",
        type=float,
        default=float(os.getenv("VOICE_ONLY_DUPLICATE_THRESHOLD", "0.82")),
        help="Similarity threshold for duplicate identity detection.",
    )
    parser.add_argument(
        "--print-samples",
        type=int,
        default=5,
        help="Print the first N query latency samples for lookup and TopK benchmarks.",
    )
    parser.add_argument("--seed", type=int, default=42, help="Random seed.")
    parser.add_argument("--table", default="voiceprint_templates_simulation", help="Simulation table name.")
    parser.add_argument(
        "--lock-timeout-ms",
        type=int,
        default=10_000,
        help="PostgreSQL lock timeout in milliseconds for DDL operations.",
    )
    parser.add_argument("--reset", action="store_true", help="Drop and recreate simulation table.")
    parser.add_argument("--skip-seed", action="store_true", help="Skip inserting simulated data.")
    parser.add_argument(
        "--skip-btree-index",
        action="store_true",
        help="Skip creating the user_id B-tree simulation index. Useful when appending large data.",
    )
    parser.add_argument(
        "--append-missing",
        action="store_true",
        help="Continue from current row count and insert only missing simulated users up to --users.",
    )
    parser.add_argument(
        "--with-hnsw",
        action="store_true",
        help="Create HNSW index for TopK benchmark. Kept for compatibility; HNSW is enabled by default.",
    )
    parser.add_argument(
        "--skip-hnsw",
        action="store_true",
        help="Skip creating the HNSW index. Only use this when intentionally testing sequential vector scan.",
    )
    parser.add_argument(
        "--rebuild-hnsw",
        action="store_true",
        help="Drop the simulation HNSW index before seeding and recreate it after seeding.",
    )
    args = parser.parse_args()

    dsn = os.getenv(
        "VOICE_ONLY_POSTGRES_DSN",
        "postgresql://postgres:postgres@192.168.2.102:5435/voiceprint_db",
    )
    schema = validate_identifier(os.getenv("VOICE_ONLY_POSTGRES_SCHEMA", "voiceprint"))
    table = validate_identifier(args.table)

    import psycopg

    print(f"dsn={mask_dsn(dsn)}")
    print(f"schema={schema}")
    print(f"table={schema}.{table}")
    print(f"users={args.users}, dim={args.dim}")
    print(
        f"topk={args.topk}, topk_queries={args.topk_queries}, "
        f"duplicate_threshold={args.duplicate_threshold}"
    )

    with psycopg.connect(dsn) as conn:
        print("connect_done=true", flush=True)
        set_lock_timeout(conn, args.lock_timeout_ms)
        print("ensure_table_start=true", flush=True)
        ensure_table(
            conn,
            schema=schema,
            table=table,
            dim=args.dim,
            reset=args.reset,
            skip_btree_index=args.skip_btree_index,
        )
        print("ensure_table_done=true", flush=True)
        if args.rebuild_hnsw:
            drop_hnsw_index(conn, schema=schema, table=table)
        if not args.skip_seed:
            print("count_rows_start=true", flush=True)
            start_index = count_rows(conn, schema=schema, table=table) if args.append_missing else 0
            print(f"count_rows_done current_rows={start_index}", flush=True)
            seed_table(
                conn,
                schema=schema,
                table=table,
                users=args.users,
                start_index=start_index,
                dim=args.dim,
                batch_size=args.batch_size,
                seed=args.seed,
            )
        if args.with_hnsw or not args.skip_hnsw:
            ensure_hnsw_index(conn, schema=schema, table=table)
        row_count = count_rows(conn, schema=schema, table=table)
        print(f"row_count={row_count}")
        benchmark_lookup(
            conn,
            schema=schema,
            table=table,
            users=args.users,
            queries=args.lookup_queries,
            print_samples=args.print_samples,
            seed=args.seed,
        )
        benchmark_topk(
            conn,
            schema=schema,
            table=table,
            dim=args.dim,
            queries=args.topk_queries,
            topk=args.topk,
            duplicate_threshold=args.duplicate_threshold,
            print_samples=args.print_samples,
            seed=args.seed,
        )


def ensure_table(
    conn,
    *,
    schema: str,
    table: str,
    dim: int,
    reset: bool,
    skip_btree_index: bool,
) -> None:
    with conn.cursor() as cur:
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
        cur.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
        cur.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
        if reset:
            cur.execute(f"DROP TABLE IF EXISTS {schema}.{table}")
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {schema}.{table} (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                user_id TEXT NOT NULL UNIQUE,
                embedding vector({dim}) NOT NULL,
                is_active BOOLEAN NOT NULL DEFAULT true,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        if skip_btree_index:
            print("btree_index_skipped=true", flush=True)
        else:
            print("btree_index_ensure_start=true", flush=True)
            cur.execute(
                f"""
                CREATE INDEX IF NOT EXISTS idx_{table}_active_user
                    ON {schema}.{table} (user_id)
                    WHERE is_active
                """
            )
            print("btree_index_ensure_done=true", flush=True)
    conn.commit()


def set_lock_timeout(conn, lock_timeout_ms: int) -> None:
    if lock_timeout_ms < 0:
        raise ValueError("--lock-timeout-ms must be >= 0")
    with conn.cursor() as cur:
        cur.execute(f"SET lock_timeout = '{int(lock_timeout_ms)}ms'")
    conn.commit()
    print(f"lock_timeout_ms={lock_timeout_ms}", flush=True)


def seed_table(
    conn,
    *,
    schema: str,
    table: str,
    users: int,
    start_index: int,
    dim: int,
    batch_size: int,
    seed: int,
) -> None:
    if start_index >= users:
        print(f"seed_skipped current_rows={start_index}, target_users={users}")
        return

    started = time.perf_counter()
    inserted = 0
    target_insert = users - start_index
    print(
        f"seed_start current_rows={start_index}, target_users={users}, "
        f"need_insert={target_insert}, batch_size={batch_size}"
    )
    with conn.cursor() as cur:
        for start in range(start_index, users, batch_size):
            batch = []
            end = min(start + batch_size, users)
            for i, vector in zip(range(start, end), random_unit_vectors(seed + start, end - start, dim)):
                user_id = f"sim-user-{i:06d}"
                batch.append((user_id, to_pgvector(vector)))
            cur.executemany(
                f"""
                INSERT INTO {schema}.{table} (user_id, embedding, is_active)
                VALUES (%s, %s::vector, true)
                ON CONFLICT (user_id) DO UPDATE SET
                    embedding = EXCLUDED.embedding,
                    is_active = true,
                    updated_at = now()
                """,
                batch,
            )
            inserted += len(batch)
            if inserted % max(batch_size * 10, batch_size) == 0 or start_index + inserted == users:
                elapsed = time.perf_counter() - started
                rows_per_sec = inserted / elapsed if elapsed > 0 else 0.0
                remaining = max(0, target_insert - inserted)
                eta_seconds = remaining / rows_per_sec if rows_per_sec > 0 else 0.0
                percent = (inserted / target_insert * 100) if target_insert > 0 else 100.0
                print(
                    f"seeded={start_index + inserted}/{users}, "
                    f"inserted={inserted}/{target_insert}, "
                    f"progress={percent:.2f}%, "
                    f"speed={rows_per_sec:.1f} rows/s, "
                    f"elapsed={format_duration(elapsed)}, "
                    f"eta={format_duration(eta_seconds)}"
                )
    conn.commit()
    elapsed = time.perf_counter() - started
    rows_per_sec = inserted / elapsed if elapsed > 0 else 0.0
    print(
        f"seed_done rows={inserted}, total_rows={start_index + inserted}, "
        f"elapsed={format_duration(elapsed)}, speed={rows_per_sec:.1f} rows/s"
    )


def drop_hnsw_index(conn, *, schema: str, table: str) -> None:
    index_name = validate_identifier(f"idx_{table}_embedding_hnsw")
    started = time.perf_counter()
    print("dropping_hnsw_index=true")
    with conn.cursor() as cur:
        cur.execute(f"DROP INDEX IF EXISTS {schema}.{index_name}")
    conn.commit()
    elapsed = time.perf_counter() - started
    print(f"hnsw_index_drop_done elapsed={elapsed:.2f}s")


def ensure_hnsw_index(conn, *, schema: str, table: str) -> None:
    started = time.perf_counter()
    print("creating_hnsw_index=true")
    with conn.cursor() as cur:
        cur.execute(
            f"""
            CREATE INDEX IF NOT EXISTS idx_{table}_embedding_hnsw
                ON {schema}.{table}
                USING hnsw (embedding vector_cosine_ops)
            """
        )
    conn.commit()
    elapsed = time.perf_counter() - started
    print(f"hnsw_index_done elapsed={elapsed:.2f}s")


def count_rows(conn, *, schema: str, table: str) -> int:
    with conn.cursor() as cur:
        cur.execute(f"SELECT count(*) FROM {schema}.{table}")
        return int(cur.fetchone()[0])


def benchmark_lookup(
    conn,
    *,
    schema: str,
    table: str,
    users: int,
    queries: int,
    print_samples: int,
    seed: int,
) -> None:
    if queries <= 0:
        print("lookup_by_user_id_ms: skipped")
        return

    rng = random.Random(seed + 1000)
    latencies: list[float] = []
    with conn.cursor() as cur:
        for index in range(queries):
            user_id = f"sim-user-{rng.randrange(users):06d}"
            started = time.perf_counter()
            cur.execute(
                f"""
                SELECT embedding::text
                FROM {schema}.{table}
                WHERE user_id = %s AND is_active = true
                """,
                (user_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise RuntimeError(f"missing simulated user: {user_id}")
            latency_ms = (time.perf_counter() - started) * 1000
            latencies.append(latency_ms)
            if index < print_samples:
                print(
                    f"lookup_query index={index + 1} "
                    f"user_id={user_id} "
                    f"db_lookup_ms={latency_ms:.3f}"
                )
    print_stats("lookup_by_user_id_ms", latencies)


def benchmark_topk(
    conn,
    *,
    schema: str,
    table: str,
    dim: int,
    queries: int,
    topk: int,
    duplicate_threshold: float,
    print_samples: int,
    seed: int,
) -> None:
    if queries <= 0:
        print("topk_vector_search_ms: skipped")
        return
    if topk <= 0:
        raise ValueError("--topk must be > 0 when --topk-queries is enabled")

    rng = random.Random(seed + 2000)
    latencies: list[float] = []
    duplicate_hits = 0
    with conn.cursor() as cur:
        for index in range(queries):
            query_vector = to_pgvector(random_unit_vector(rng, dim))
            started = time.perf_counter()
            cur.execute(
                f"""
                SELECT user_id, 1 - (embedding <=> %s::vector) AS score
                FROM {schema}.{table}
                WHERE is_active = true
                ORDER BY embedding <=> %s::vector
                LIMIT %s
                """,
                (query_vector, query_vector, topk),
            )
            rows = cur.fetchall()
            latency_ms = (time.perf_counter() - started) * 1000
            latencies.append(latency_ms)
            top_score = float(rows[0][1]) if rows else 0.0
            duplicate_hit = top_score >= duplicate_threshold
            if duplicate_hit:
                duplicate_hits += 1
            if index < print_samples:
                candidates = ",".join(
                    f"{user_id}:{float(score):.6f}"
                    for user_id, score in rows
                )
                print(
                    f"topk_query index={index + 1} "
                    f"topk={topk} "
                    f"vector_search_ms={latency_ms:.3f} "
                    f"top_score={top_score:.6f} "
                    f"duplicate_threshold={duplicate_threshold:.6f} "
                    f"duplicate_hit={str(duplicate_hit).lower()} "
                    f"candidates=[{candidates}]"
                )
    print_stats("topk_vector_search_ms", latencies)
    hit_rate = duplicate_hits / len(latencies) if latencies else 0.0
    print(
        f"topk_duplicate_hits: threshold={duplicate_threshold:.6f}, "
        f"hit_count={duplicate_hits}, query_count={len(latencies)}, hit_rate={hit_rate:.4f}"
    )


def random_unit_vector(rng: random.Random, dim: int) -> list[float]:
    values = [rng.gauss(0.0, 1.0) for _ in range(dim)]
    norm = sum(value * value for value in values) ** 0.5
    return [value / norm for value in values]


def random_unit_vectors(seed: int, rows: int, dim: int) -> list[list[float]]:
    import numpy as np

    rng = np.random.default_rng(seed)
    values = rng.normal(size=(rows, dim))
    norms = np.linalg.norm(values, axis=1, keepdims=True)
    values = values / norms
    return values.tolist()


def to_pgvector(values: Iterable[float]) -> str:
    return "[" + ",".join(f"{float(value):.8f}" for value in values) + "]"


def print_stats(name: str, values: list[float]) -> None:
    values_sorted = sorted(values)
    p95_index = max(0, min(len(values_sorted) - 1, int(len(values_sorted) * 0.95) - 1))
    p99_index = max(0, min(len(values_sorted) - 1, int(len(values_sorted) * 0.99) - 1))
    print(
        f"{name}: count={len(values_sorted)}, "
        f"avg={statistics.mean(values_sorted):.3f}, "
        f"p50={statistics.median(values_sorted):.3f}, "
        f"p95={values_sorted[p95_index]:.3f}, "
        f"p99={values_sorted[p99_index]:.3f}, "
        f"max={max(values_sorted):.3f}"
    )


def format_duration(seconds: float) -> str:
    seconds = max(0, int(seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}h{minutes:02d}m{secs:02d}s"
    if minutes:
        return f"{minutes}m{secs:02d}s"
    return f"{secs}s"


def validate_identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise ValueError(f"Invalid PostgreSQL identifier: {value}")
    return value


def mask_dsn(dsn: str) -> str:
    return re.sub(r":([^:@/]+)@", ":***@", dsn)


if __name__ == "__main__":
    main()
