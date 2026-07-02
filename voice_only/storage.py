from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from .config import VoiceOnlySettings


class VoiceOnlyStorageBackend(Protocol):
    def save_voiceprint(
        self,
        user_id: str,
        appid: str,
        order_id: str,
        embedding: list[float],
        voiceprint_backend: str,
        audio_filename: str,
        model_audio_filename: str,
    ) -> str | None:
        ...

    def get_voiceprint(self, user_id: str) -> dict[str, Any] | None:
        ...

    def find_similar_voiceprints(
        self,
        embedding: list[float],
        exclude_user_id: str,
        top_k: int,
    ) -> list[dict[str, Any]]:
        ...

    def find_similar_templates(
        self,
        embedding: list[float],
        exclude_user_id: str,
        top_k: int,
    ) -> list[dict[str, Any]]:
        ...

    def save_enrollment(
        self,
        enrollment_id: str,
        user_id: str,
        appid: str,
        order_id: str,
        embedding: list[float] | None,
        enrolled: bool,
        voiceprint_backend: str,
        audio_filename: str,
        model_audio_filename: str,
        reasons: list[str],
    ) -> None:
        ...

    def save_verification(
        self,
        verification_id: str,
        user_id: str,
        appid: str,
        order_id: str,
        passed: bool,
        voiceprint_match: bool,
        voiceprint_score: float | None,
        voiceprint_threshold: float,
        voiceprint_backend: str,
        audio_filename: str,
        model_audio_filename: str,
        reasons: list[str],
    ) -> None:
        ...


class VoiceOnlyStorage:
    # 只保存声纹注册模板和验证流水，不保存 challenge / ASR / TTS 数据。
    def __init__(self, sqlite_path: Path) -> None:
        self.sqlite_path = sqlite_path
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def save_voiceprint(
        self,
        user_id: str,
        appid: str,
        order_id: str,
        embedding: list[float],
        voiceprint_backend: str,
        audio_filename: str,
        model_audio_filename: str,
    ) -> str | None:
        # 同一 user_id 再次注册会覆盖当前模板，适合“一个用户一个最新声纹”的业务。
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO voiceprints (
                    user_id, appid, order_id, embedding_json, voiceprint_backend,
                    audio_filename, model_audio_filename, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    appid = excluded.appid,
                    order_id = excluded.order_id,
                    embedding_json = excluded.embedding_json,
                    voiceprint_backend = excluded.voiceprint_backend,
                    audio_filename = excluded.audio_filename,
                    model_audio_filename = excluded.model_audio_filename,
                    updated_at = excluded.updated_at
                """,
                (
                    user_id,
                    appid,
                    order_id,
                    json.dumps(embedding),
                    voiceprint_backend,
                    audio_filename,
                    model_audio_filename,
                    _format_dt(_now()),
                    _format_dt(_now()),
                ),
            )
        return None

    def get_voiceprint(self, user_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM voiceprints WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        if row is None:
            return None
        data = dict(row)
        data["embedding"] = list(json.loads(data.pop("embedding_json")))
        return data

    def find_similar_voiceprints(
        self,
        embedding: list[float],
        exclude_user_id: str,
        top_k: int,
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM enrollments WHERE user_id <> ? AND embedding_json IS NOT NULL",
                (exclude_user_id,),
            ).fetchall()

        candidates: list[dict[str, Any]] = []
        for row in rows:
            data = dict(row)
            registered_embedding = list(json.loads(data.pop("embedding_json")))
            candidates.append(
                {
                    "template_id": None,
                    "enrollment_id": data["id"],
                    "user_id": data["user_id"],
                    "voiceprint_score": _cosine_similarity(registered_embedding, embedding),
                }
            )

        candidates.sort(key=lambda item: item["voiceprint_score"], reverse=True)
        return candidates[:top_k]

    def find_similar_templates(
        self,
        embedding: list[float],
        exclude_user_id: str,
        top_k: int,
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM voiceprints WHERE user_id <> ?",
                (exclude_user_id,),
            ).fetchall()

        candidates: list[dict[str, Any]] = []
        for row in rows:
            data = dict(row)
            registered_embedding = list(json.loads(data.pop("embedding_json")))
            candidates.append(
                {
                    "template_id": None,
                    "enrollment_id": None,
                    "user_id": data["user_id"],
                    "voiceprint_score": _cosine_similarity(registered_embedding, embedding),
                }
            )

        candidates.sort(key=lambda item: item["voiceprint_score"], reverse=True)
        return candidates[:top_k]

    def save_enrollment(
        self,
        enrollment_id: str,
        user_id: str,
        appid: str,
        order_id: str,
        embedding: list[float] | None,
        enrolled: bool,
        voiceprint_backend: str,
        audio_filename: str,
        model_audio_filename: str,
        reasons: list[str],
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO enrollments (
                    id, user_id, appid, order_id, embedding_json, enrolled, voiceprint_backend,
                    audio_filename, model_audio_filename, reasons_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    enrollment_id,
                    user_id,
                    appid,
                    order_id,
                    json.dumps(embedding) if embedding is not None else None,
                    int(enrolled),
                    voiceprint_backend,
                    audio_filename,
                    model_audio_filename,
                    json.dumps(reasons),
                    _format_dt(_now()),
                ),
            )

    def save_verification(
        self,
        verification_id: str,
        user_id: str,
        appid: str,
        order_id: str,
        passed: bool,
        voiceprint_match: bool,
        voiceprint_score: float | None,
        voiceprint_threshold: float,
        voiceprint_backend: str,
        audio_filename: str,
        model_audio_filename: str,
        reasons: list[str],
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO verifications (
                    id, user_id, appid, order_id, passed, voiceprint_match, voiceprint_score, voiceprint_threshold,
                    voiceprint_backend, audio_filename, model_audio_filename,
                    reasons_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    verification_id,
                    user_id,
                    appid,
                    order_id,
                    int(passed),
                    int(voiceprint_match),
                    voiceprint_score,
                    voiceprint_threshold,
                    voiceprint_backend,
                    audio_filename,
                    model_audio_filename,
                    json.dumps(reasons),
                    _format_dt(_now()),
                ),
            )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.sqlite_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS voiceprints (
                    user_id TEXT PRIMARY KEY,
                    appid TEXT NOT NULL DEFAULT '',
                    order_id TEXT NOT NULL DEFAULT '',
                    embedding_json TEXT NOT NULL,
                    voiceprint_backend TEXT NOT NULL,
                    audio_filename TEXT NOT NULL,
                    model_audio_filename TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS enrollments (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    appid TEXT NOT NULL DEFAULT '',
                    order_id TEXT NOT NULL DEFAULT '',
                    embedding_json TEXT,
                    enrolled INTEGER NOT NULL,
                    voiceprint_backend TEXT NOT NULL,
                    audio_filename TEXT NOT NULL,
                    model_audio_filename TEXT NOT NULL,
                    reasons_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS verifications (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    appid TEXT NOT NULL DEFAULT '',
                    order_id TEXT NOT NULL DEFAULT '',
                    passed INTEGER NOT NULL,
                    voiceprint_match INTEGER NOT NULL DEFAULT 0,
                    voiceprint_score REAL,
                    voiceprint_threshold REAL NOT NULL,
                    voiceprint_backend TEXT NOT NULL,
                    audio_filename TEXT NOT NULL,
                    model_audio_filename TEXT NOT NULL,
                    reasons_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            _ensure_sqlite_column(conn, "voiceprints", "appid", "TEXT NOT NULL DEFAULT ''")
            _ensure_sqlite_column(conn, "voiceprints", "order_id", "TEXT NOT NULL DEFAULT ''")
            _ensure_sqlite_column(conn, "enrollments", "appid", "TEXT NOT NULL DEFAULT ''")
            _ensure_sqlite_column(conn, "enrollments", "order_id", "TEXT NOT NULL DEFAULT ''")
            _ensure_sqlite_column(conn, "enrollments", "embedding_json", "TEXT")
            _ensure_sqlite_column(conn, "verifications", "appid", "TEXT NOT NULL DEFAULT ''")
            _ensure_sqlite_column(conn, "verifications", "order_id", "TEXT NOT NULL DEFAULT ''")


class PostgresVoiceOnlyStorage:
    # PostgreSQL + pgvector 实现。表结构见 docs/postgresql_pgvector_voice_only_camplus.sql。
    def __init__(self, dsn: str, schema: str, pool_min_size: int, pool_max_size: int) -> None:
        from psycopg_pool import ConnectionPool

        self.dsn = dsn
        self.schema = _validate_identifier(schema)
        self.pool = ConnectionPool(
            conninfo=dsn,
            min_size=pool_min_size,
            max_size=pool_max_size,
            open=True,
        )

    def save_voiceprint(
        self,
        user_id: str,
        appid: str,
        order_id: str,
        embedding: list[float],
        voiceprint_backend: str,
        audio_filename: str,
        model_audio_filename: str,
    ) -> str:
        embedding_value = _to_pgvector(embedding)
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    UPDATE {self.schema}.voiceprint_templates
                    SET is_active = false, updated_at = now()
                    WHERE user_id = %s AND is_active = true
                    """,
                    (user_id,),
                )
                cur.execute(
                    f"""
                    INSERT INTO {self.schema}.voiceprint_templates (
                        user_id, appid, order_id, embedding, model_name, embedding_dim,
                        source_audio_uri, model_audio_uri, is_active
                    )
                    VALUES (%s, %s, %s, %s::vector, %s, %s, %s, %s, true)
                    RETURNING id
                    """,
                    (
                        user_id,
                        appid,
                        order_id,
                        embedding_value,
                        voiceprint_backend,
                        len(embedding),
                        audio_filename,
                        model_audio_filename,
                    ),
                )
                template_id = str(cur.fetchone()[0])
            conn.commit()
        return template_id

    def get_voiceprint(self, user_id: str) -> dict[str, Any] | None:
        from psycopg.rows import dict_row

        with self.pool.connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    f"""
                    SELECT
                        id,
                        user_id,
                        appid,
                        order_id,
                        embedding::text AS embedding_text,
                        model_name,
                        embedding_dim,
                        source_audio_uri,
                        model_audio_uri,
                        created_at,
                        updated_at
                    FROM {self.schema}.voiceprint_templates
                    WHERE user_id = %s AND is_active = true
                    """,
                    (user_id,),
                )
                row = cur.fetchone()

        if row is None:
            return None

        row["embedding"] = _from_pgvector_text(row.pop("embedding_text"))
        return dict(row)

    def find_similar_voiceprints(
        self,
        embedding: list[float],
        exclude_user_id: str,
        top_k: int,
    ) -> list[dict[str, Any]]:
        from psycopg.rows import dict_row

        embedding_value = _to_pgvector(embedding)
        with self.pool.connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    f"""
                    SELECT
                        NULL AS template_id,
                        id AS enrollment_id,
                        user_id,
                        1 - (embedding <=> %s::vector) AS voiceprint_score
                    FROM {self.schema}.voiceprint_enrollments
                    WHERE embedding IS NOT NULL
                      AND user_id <> %s
                    ORDER BY embedding <=> %s::vector
                    LIMIT %s
                    """,
                    (embedding_value, exclude_user_id, embedding_value, top_k),
                )
                rows = cur.fetchall()

        return [dict(row) for row in rows]

    def find_similar_templates(
        self,
        embedding: list[float],
        exclude_user_id: str,
        top_k: int,
    ) -> list[dict[str, Any]]:
        from psycopg.rows import dict_row

        embedding_value = _to_pgvector(embedding)
        with self.pool.connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    f"""
                    SELECT
                        id AS template_id,
                        NULL AS enrollment_id,
                        user_id,
                        1 - (embedding <=> %s::vector) AS voiceprint_score
                    FROM {self.schema}.voiceprint_templates
                    WHERE is_active = true
                      AND user_id <> %s
                    ORDER BY embedding <=> %s::vector
                    LIMIT %s
                    """,
                    (embedding_value, exclude_user_id, embedding_value, top_k),
                )
                rows = cur.fetchall()

        return [dict(row) for row in rows]

    def save_enrollment(
        self,
        enrollment_id: str,
        user_id: str,
        appid: str,
        order_id: str,
        embedding: list[float] | None,
        enrolled: bool,
        voiceprint_backend: str,
        audio_filename: str,
        model_audio_filename: str,
        reasons: list[str],
    ) -> None:
        embedding_value = _to_pgvector(embedding) if embedding is not None else None
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    INSERT INTO {self.schema}.voiceprint_enrollments (
                        id, user_id, appid, order_id, embedding, template_id, enrolled, voiceprint_backend,
                        source_audio_uri, model_audio_uri, reasons
                    )
                    VALUES (%s, %s, %s, %s, %s::vector, (
                        SELECT id
                        FROM {self.schema}.voiceprint_templates
                        WHERE user_id = %s AND is_active = true
                    ), %s, %s, %s, %s, %s::text[])
                    """,
                    (
                        enrollment_id,
                        user_id,
                        appid,
                        order_id,
                        embedding_value,
                        user_id,
                        enrolled,
                        voiceprint_backend,
                        audio_filename,
                        model_audio_filename,
                        reasons,
                    ),
                )
            conn.commit()

    def save_verification(
        self,
        verification_id: str,
        user_id: str,
        appid: str,
        order_id: str,
        passed: bool,
        voiceprint_match: bool,
        voiceprint_score: float | None,
        voiceprint_threshold: float,
        voiceprint_backend: str,
        audio_filename: str,
        model_audio_filename: str,
        reasons: list[str],
    ) -> None:
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    INSERT INTO {self.schema}.voiceprint_verifications (
                        id, user_id, appid, order_id, template_id, passed, voiceprint_match,
                        voiceprint_score, voiceprint_threshold, voiceprint_backend,
                        source_audio_uri, model_audio_uri, reasons
                    )
                    VALUES (%s, %s, %s, %s, (
                        SELECT id
                        FROM {self.schema}.voiceprint_templates
                        WHERE user_id = %s AND is_active = true
                    ), %s, %s, %s, %s, %s, %s, %s, %s::text[])
                    """,
                    (
                        verification_id,
                        user_id,
                        appid,
                        order_id,
                        user_id,
                        passed,
                        voiceprint_match,
                        voiceprint_score,
                        voiceprint_threshold,
                        voiceprint_backend,
                        audio_filename,
                        model_audio_filename,
                        reasons,
                    ),
                )
            conn.commit()


def build_storage(settings: VoiceOnlySettings) -> VoiceOnlyStorageBackend:
    requested = settings.storage_backend.lower()
    if requested == "sqlite":
        return VoiceOnlyStorage(settings.sqlite_path)
    if requested in {"postgres", "postgresql", "pgsql"}:
        return PostgresVoiceOnlyStorage(
            dsn=settings.postgres_dsn,
            schema=settings.postgres_schema,
            pool_min_size=settings.postgres_pool_min_size,
            pool_max_size=settings.postgres_pool_max_size,
        )
    raise ValueError(f"Unsupported VOICE_ONLY_STORAGE_BACKEND: {settings.storage_backend}")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _format_dt(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def _to_pgvector(values: list[float]) -> str:
    return "[" + ",".join(str(float(value)) for value in values) + "]"


def _from_pgvector_text(value: str) -> list[float]:
    return [float(item) for item in value.strip("[]").split(",") if item]


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or not left:
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = sum(a * a for a in left) ** 0.5
    right_norm = sum(b * b for b in right) ** 0.5
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / (left_norm * right_norm)


def _ensure_sqlite_column(conn: sqlite3.Connection, table_name: str, column_name: str, definition: str) -> None:
    columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table_name})")}
    if column_name not in columns:
        conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}")


def _validate_identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise ValueError(f"Invalid PostgreSQL identifier: {value}")
    return value
