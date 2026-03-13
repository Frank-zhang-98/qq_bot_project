"""SQLite storage for chat history."""
from __future__ import annotations

import sqlite3
from typing import List, Tuple


def init_db(db_path: str) -> None:
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_key TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS summaries (
            session_key TEXT PRIMARY KEY,
            content TEXT NOT NULL,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.commit()
    conn.close()


def add_message(db_path: str, session_key: str, role: str, content: str) -> None:
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO messages (session_key, role, content) VALUES (?, ?, ?)",
        (session_key, role, content),
    )
    conn.commit()
    conn.close()


def get_recent_history(db_path: str, session_key: str, limit: int = 12) -> List[Tuple[str, str]]:
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        "SELECT role, content FROM messages WHERE session_key = ? ORDER BY id DESC LIMIT ?",
        (session_key, limit),
    )
    rows = cur.fetchall()
    conn.close()
    rows.reverse()
    return rows


def get_message_count(db_path: str, session_key: str) -> int:
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        "SELECT COUNT(1) FROM messages WHERE session_key = ?",
        (session_key,),
    )
    count = cur.fetchone()[0]
    conn.close()
    return int(count)


def delete_session(db_path: str, session_key: str) -> None:
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("DELETE FROM messages WHERE session_key = ?", (session_key,))
    cur.execute("DELETE FROM summaries WHERE session_key = ?", (session_key,))
    conn.commit()
    conn.close()


def get_summary(db_path: str, session_key: str) -> str:
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        "SELECT content FROM summaries WHERE session_key = ?",
        (session_key,),
    )
    row = cur.fetchone()
    conn.close()
    return row[0] if row else ""


def upsert_summary(db_path: str, session_key: str, content: str) -> None:
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO summaries (session_key, content) VALUES (?, ?)
        ON CONFLICT(session_key) DO UPDATE SET content = excluded.content, updated_at = CURRENT_TIMESTAMP
        """,
        (session_key, content),
    )
    conn.commit()
    conn.close()
