"""SQLite-backed audit log and content storage."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).parent / "provenance_guard.db"


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS content (
                content_id TEXT PRIMARY KEY,
                creator_id TEXT NOT NULL,
                text TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                attribution TEXT NOT NULL,
                confidence REAL NOT NULL,
                llm_score REAL NOT NULL,
                stylometric_score REAL NOT NULL,
                label TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'classified',
                appeal_reasoning TEXT
            );

            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content_id TEXT NOT NULL,
                creator_id TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                event_type TEXT NOT NULL,
                attribution TEXT,
                confidence REAL,
                llm_score REAL,
                stylometric_score REAL,
                status TEXT NOT NULL,
                appeal_reasoning TEXT
            );
            """
        )


@contextmanager
def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def save_submission(
    content_id: str,
    creator_id: str,
    text: str,
    attribution: str,
    confidence: float,
    llm_score: float,
    stylometric_score: float,
    label: str,
) -> None:
    timestamp = utc_now()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO content (
                content_id, creator_id, text, timestamp, attribution,
                confidence, llm_score, stylometric_score, label, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'classified')
            """,
            (
                content_id,
                creator_id,
                text,
                timestamp,
                attribution,
                confidence,
                llm_score,
                stylometric_score,
                label,
            ),
        )
        conn.execute(
            """
            INSERT INTO audit_log (
                content_id, creator_id, timestamp, event_type, attribution,
                confidence, llm_score, stylometric_score, status, appeal_reasoning
            ) VALUES (?, ?, ?, 'classification', ?, ?, ?, ?, 'classified', NULL)
            """,
            (
                content_id,
                creator_id,
                timestamp,
                attribution,
                confidence,
                llm_score,
                stylometric_score,
            ),
        )


def save_appeal(content_id: str, creator_reasoning: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM content WHERE content_id = ?", (content_id,)
        ).fetchone()
        if row is None:
            return None

        timestamp = utc_now()
        conn.execute(
            """
            UPDATE content
            SET status = 'under_review', appeal_reasoning = ?
            WHERE content_id = ?
            """,
            (creator_reasoning, content_id),
        )
        conn.execute(
            """
            INSERT INTO audit_log (
                content_id, creator_id, timestamp, event_type, attribution,
                confidence, llm_score, stylometric_score, status, appeal_reasoning
            ) VALUES (?, ?, ?, 'appeal', ?, ?, ?, ?, 'under_review', ?)
            """,
            (
                content_id,
                row["creator_id"],
                timestamp,
                row["attribution"],
                row["confidence"],
                row["llm_score"],
                row["stylometric_score"],
                creator_reasoning,
            ),
        )

        return {
            "content_id": content_id,
            "status": "under_review",
            "message": "Appeal received. Your content is now under review.",
            "original_attribution": row["attribution"],
            "original_confidence": row["confidence"],
        }


def get_log(limit: int = 50) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT content_id, creator_id, timestamp, event_type, attribution,
                   confidence, llm_score, stylometric_score, status, appeal_reasoning
            FROM audit_log
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]
