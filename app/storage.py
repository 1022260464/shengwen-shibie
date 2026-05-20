from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class Storage:
    # MVP 使用 SQLite 文件数据库；生产替换 MySQL/Postgres 时优先替换这个类。
    def __init__(self, sqlite_path: Path) -> None:
        self.sqlite_path = sqlite_path
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def create_challenge(
        self,
        challenge_id: str,
        digits: list[int],
        prompt: str,
        expires_at: datetime,
    ) -> None:
        # 保存一次性数字挑战。digits_json 是后续 /api/verify 的可信对比来源。
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO challenges
                    (id, digits_json, prompt, expires_at, created_at, used)
                VALUES (?, ?, ?, ?, ?, 0)
                """,
                (
                    challenge_id,
                    json.dumps(digits),
                    prompt,
                    _format_dt(expires_at),
                    _format_dt(_now()),
                ),
            )

    def get_challenge(self, challenge_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM challenges WHERE id = ?",
                (challenge_id,),
            ).fetchone()
        return dict(row) if row else None

    def mark_challenge_used(self, challenge_id: str) -> None:
        # 验证成功后标记已使用，防止同一 challenge 被重放。
        with self._connect() as conn:
            conn.execute(
                "UPDATE challenges SET used = 1 WHERE id = ?",
                (challenge_id,),
            )

    def save_voiceprint(self, user_id: str, embedding: list[float]) -> None:
        # 同一 user_id 重复注册会覆盖旧声纹。要改成多模板注册，可从这里扩表。
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO voiceprints (user_id, embedding_json, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    embedding_json = excluded.embedding_json,
                    created_at = excluded.created_at
                """,
                (user_id, json.dumps(embedding), _format_dt(_now())),
            )

    def get_voiceprint(self, user_id: str) -> list[float] | None:
        # 返回的是声纹 embedding，不是音频文件。
        with self._connect() as conn:
            row = conn.execute(
                "SELECT embedding_json FROM voiceprints WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        if row is None:
            return None
        return list(json.loads(row["embedding_json"]))

    def save_verification(
        self,
        verification_id: str,
        user_id: str,
        challenge_id: str,
        asr_text: str,
        spoken_digits: list[int],
        passed: bool,
        voiceprint_score: float | None,
        reasons: list[str],
    ) -> None:
        # 保存验证审计记录；失败原因 reasons_json 用于前端展示和后续排查。
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO verifications
                    (
                        id, user_id, challenge_id, asr_text, spoken_digits_json,
                        passed, voiceprint_score, reasons_json, created_at
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    verification_id,
                    user_id,
                    challenge_id,
                    asr_text,
                    json.dumps(spoken_digits),
                    int(passed),
                    voiceprint_score,
                    json.dumps(reasons),
                    _format_dt(_now()),
                ),
            )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.sqlite_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        # 表结构集中在这里。MVP 不做迁移管理，生产建议接 Alembic 等迁移工具。
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS challenges (
                    id TEXT PRIMARY KEY,
                    digits_json TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    used INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS voiceprints (
                    user_id TEXT PRIMARY KEY,
                    embedding_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS verifications (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    challenge_id TEXT NOT NULL,
                    asr_text TEXT NOT NULL,
                    spoken_digits_json TEXT NOT NULL,
                    passed INTEGER NOT NULL,
                    voiceprint_score REAL,
                    reasons_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _format_dt(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()
