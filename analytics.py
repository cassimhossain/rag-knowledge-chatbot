"""
analytics.py — A tiny question log for the admin usage report.

Answers the questions a client actually asks after launch: how much is the bot
used, how often does it fail, and what are people asking that the documents
don't cover yet (the to-do list for their next document update).

Visitor IPs are never stored; only a salted hash is kept for the daily limit.
"""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

_SALT = secrets.token_hex(8)  # new per process: hashes cannot be linked across restarts


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def hash_visitor(ip: str) -> str:
    return hashlib.sha256(f"{_SALT}:{ip}".encode()).hexdigest()[:16]


def _fill_days(rows: list, days: int) -> list[dict]:
    """One entry per calendar day, oldest first, zeros where nothing was asked."""
    by_day = {d: (int(n), int(a or 0)) for d, n, a in rows}
    today = datetime.now(timezone.utc).date()
    out = []
    for offset in range(days - 1, -1, -1):
        day = (today - timedelta(days=offset)).isoformat()
        n, a = by_day.get(day, (0, 0))
        out.append({"day": day, "questions": n, "answered": a})
    return out


class Analytics:
    def __init__(self, path: Path | str) -> None:
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.execute(
            """CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY,
                asked_at TEXT NOT NULL,
                day TEXT NOT NULL,
                visitor TEXT NOT NULL,
                question TEXT NOT NULL,
                answered INTEGER NOT NULL,
                top_source TEXT
            )"""
        )
        self._db.execute("CREATE INDEX IF NOT EXISTS idx_day ON questions(day, visitor)")
        self._db.commit()

    def log(self, visitor: str, question: str, answered: bool, top_source: str | None) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO questions (asked_at, day, visitor, question, answered, top_source)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),  # SQLite datetime format
                    _today(),
                    visitor,
                    question[:500],
                    int(answered),
                    top_source,
                ),
            )
            self._db.commit()

    def count_today(self, visitor: str | None = None) -> int:
        with self._lock:
            if visitor is None:
                row = self._db.execute(
                    "SELECT COUNT(*) FROM questions WHERE day = ?", (_today(),)
                ).fetchone()
            else:
                row = self._db.execute(
                    "SELECT COUNT(*) FROM questions WHERE day = ? AND visitor = ?",
                    (_today(), visitor),
                ).fetchone()
        return int(row[0])

    def summary(self, days: int = 30) -> dict:
        with self._lock:
            total, answered = self._db.execute(
                "SELECT COUNT(*), COALESCE(SUM(answered), 0) FROM questions"
                " WHERE asked_at >= datetime('now', ?)",
                (f"-{days} days",),
            ).fetchone()
            per_day = self._db.execute(
                "SELECT day, COUNT(*), SUM(answered) FROM questions"
                " WHERE asked_at >= datetime('now', ?) GROUP BY day ORDER BY day",
                (f"-{days} days",),
            ).fetchall()
            unanswered = self._db.execute(
                "SELECT question, COUNT(*) AS n, MAX(asked_at) FROM questions"
                " WHERE answered = 0 AND asked_at >= datetime('now', ?)"
                " GROUP BY lower(question) ORDER BY n DESC, MAX(asked_at) DESC LIMIT 20",
                (f"-{days} days",),
            ).fetchall()
            sources = self._db.execute(
                "SELECT top_source, COUNT(*) FROM questions WHERE top_source IS NOT NULL"
                " AND asked_at >= datetime('now', ?) GROUP BY top_source"
                " ORDER BY COUNT(*) DESC LIMIT 10",
                (f"-{days} days",),
            ).fetchall()
            visitors = self._db.execute(
                "SELECT COUNT(DISTINCT day || visitor) FROM questions"
                " WHERE asked_at >= datetime('now', ?)",
                (f"-{days} days",),
            ).fetchone()[0]
        return {
            "days": days,
            "total_questions": int(total),
            "answered": int(answered),
            "answer_rate": round(answered / total, 3) if total else None,
            "visitor_days": int(visitors),
            "per_day": _fill_days(per_day, days),
            "unanswered_questions": [
                {"question": q, "times": int(n), "last_asked": last} for q, n, last in unanswered
            ],
            "top_sources": [{"source": s, "questions": int(n)} for s, n in sources],
        }
