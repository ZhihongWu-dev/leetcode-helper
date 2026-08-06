from __future__ import annotations

import sqlite3
import json
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterator


@dataclass(frozen=True)
class Problem:
    id: int
    title: str
    platform: str
    url: str
    language: str
    statement: str
    statement_images: str
    learner_thoughts: str
    status: str
    hint_level: int
    next_review: str | None


SCHEMA = """
CREATE TABLE IF NOT EXISTS problems (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    platform TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    language TEXT NOT NULL DEFAULT '',
    statement TEXT NOT NULL DEFAULT '',
    statement_images TEXT NOT NULL DEFAULT '[]',
    learner_thoughts TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'learning',
    hint_level INTEGER NOT NULL DEFAULT 0,
    next_review TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    problem_id INTEGER NOT NULL,
    mode TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(problem_id) REFERENCES problems(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    problem_id INTEGER NOT NULL,
    reviewed_at TEXT NOT NULL,
    recall_score INTEGER NOT NULL CHECK(recall_score BETWEEN 0 AND 3),
    hint_used INTEGER NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    next_review TEXT NOT NULL,
    FOREIGN KEY(problem_id) REFERENCES problems(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    problem_id INTEGER NOT NULL,
    code TEXT NOT NULL DEFAULT '',
    language TEXT NOT NULL DEFAULT '',
    submission_status TEXT NOT NULL DEFAULT '',
    captured_at TEXT NOT NULL,
    FOREIGN KEY(problem_id) REFERENCES problems(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS recaps (
    problem_id INTEGER PRIMARY KEY,
    source_snapshot_id INTEGER NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(problem_id) REFERENCES problems(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS coach_outputs (
    problem_id INTEGER NOT NULL,
    module TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY(problem_id, module),
    FOREIGN KEY(problem_id) REFERENCES problems(id) ON DELETE CASCADE
);
"""


class Database:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript(SCHEMA)
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(problems)")}
            if "statement_images" not in columns:
                connection.execute("ALTER TABLE problems ADD COLUMN statement_images TEXT NOT NULL DEFAULT '[]'")
            connection.execute(
                """INSERT OR IGNORE INTO coach_outputs (problem_id, module, content, created_at)
                SELECT m.problem_id, substr(m.mode, 10), m.content, m.created_at
                FROM messages m
                WHERE m.role = 'assistant' AND m.mode LIKE 'coach-v2-%'
                  AND m.id = (SELECT MAX(m2.id) FROM messages m2
                    WHERE m2.problem_id = m.problem_id AND m2.mode = m.mode AND m2.role = 'assistant')"""
            )

    def add_problem(
        self,
        title: str,
        platform: str = "",
        url: str = "",
        language: str = "",
        statement: str = "",
        learner_thoughts: str = "",
    ) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        with self.connect() as connection:
            cursor = connection.execute(
                """INSERT INTO problems
                (title, platform, url, language, statement, learner_thoughts, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (title, platform, url, language, statement, learner_thoughts, now, now),
            )
            return int(cursor.lastrowid)

    def save_browser_capture(
        self,
        *,
        title: str,
        platform: str,
        url: str,
        language: str,
        statement: str,
        code: str,
        statement_images: list[dict[str, str]] | None = None,
        submission_status: str = "",
    ) -> tuple[int, int]:
        now = datetime.now().isoformat(timespec="seconds")
        images_json = json.dumps(statement_images or [], ensure_ascii=False)
        with self.connect() as connection:
            row = connection.execute(
                "SELECT id FROM problems WHERE url = ? AND url <> '' ORDER BY id LIMIT 1", (url,)
            ).fetchone()
            if row:
                problem_id = int(row["id"])
                connection.execute(
                    """UPDATE problems SET title = ?, platform = ?, language = ?, statement = ?,
                    statement_images = CASE WHEN ? = '[]' THEN statement_images ELSE ? END,
                    updated_at = ? WHERE id = ?""",
                    (title, platform, language, statement, images_json, images_json, now, problem_id),
                )
            else:
                cursor = connection.execute(
                    """INSERT INTO problems
                    (title, platform, url, language, statement, statement_images, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (title, platform, url, language, statement, images_json, now, now),
                )
                problem_id = int(cursor.lastrowid)
            cursor = connection.execute(
                """INSERT INTO snapshots
                (problem_id, code, language, submission_status, captured_at)
                VALUES (?, ?, ?, ?, ?)""",
                (problem_id, code, language, submission_status, now),
            )
            return problem_id, int(cursor.lastrowid)

    def latest_snapshot(self, problem_id: int) -> dict[str, str | int] | None:
        with self.connect() as connection:
            row = connection.execute(
                """SELECT id, code, language, submission_status, captured_at FROM snapshots
                WHERE problem_id = ? ORDER BY id DESC LIMIT 1""",
                (problem_id,),
            ).fetchone()
        return dict(row) if row else None

    def library_problems(self) -> list[dict]:
        with self.connect() as connection:
            rows = connection.execute(
                """SELECT p.*,
                    COUNT(s.id) AS snapshot_count,
                    MAX(s.captured_at) AS last_captured,
                    COALESCE((SELECT length(s2.code) FROM snapshots s2
                        WHERE s2.problem_id = p.id ORDER BY s2.id DESC LIMIT 1), 0) AS code_length
                FROM problems p
                LEFT JOIN snapshots s ON s.problem_id = p.id
                GROUP BY p.id
                ORDER BY COALESCE(MAX(s.captured_at), p.updated_at) DESC"""
            ).fetchall()
        return [dict(row) for row in rows]

    def problem_detail(self, problem_id: int) -> dict | None:
        with self.connect() as connection:
            problem = connection.execute("SELECT * FROM problems WHERE id = ?", (problem_id,)).fetchone()
            if not problem:
                return None
            snapshots = connection.execute(
                """SELECT id, code, language, submission_status, captured_at FROM snapshots
                WHERE problem_id = ? ORDER BY id DESC""",
                (problem_id,),
            ).fetchall()
            messages = connection.execute(
                """SELECT id, mode, role, content, created_at FROM messages
                WHERE problem_id = ? ORDER BY id DESC LIMIT 60""",
                (problem_id,),
            ).fetchall()
            reviews = connection.execute(
                """SELECT id, reviewed_at, recall_score, hint_used, notes, next_review FROM reviews
                WHERE problem_id = ? ORDER BY id DESC""",
                (problem_id,),
            ).fetchall()
        return {
            "problem": dict(problem),
            "snapshots": [dict(row) for row in snapshots],
            "messages": [dict(row) for row in messages],
            "reviews": [dict(row) for row in reviews],
        }

    def activity_metrics(self, problem_id: int) -> dict:
        with self.connect() as connection:
            row = connection.execute(
                """SELECT COUNT(*) AS record_count, MIN(captured_at) AS first_captured,
                    MAX(captured_at) AS last_captured,
                    SUM(CASE WHEN trim(submission_status) <> '' THEN 1 ELSE 0 END) AS submission_count,
                    MAX(id) AS latest_snapshot_id
                FROM snapshots WHERE problem_id = ?""",
                (problem_id,),
            ).fetchone()
            statuses = connection.execute(
                """SELECT submission_status, captured_at FROM snapshots
                WHERE problem_id = ? AND trim(submission_status) <> '' ORDER BY id""",
                (problem_id,),
            ).fetchall()
        result = dict(row)
        result["statuses"] = [dict(item) for item in statuses]
        first = result.get("first_captured")
        last = result.get("last_captured")
        if first and last:
            elapsed = datetime.fromisoformat(last) - datetime.fromisoformat(first)
            result["elapsed_minutes"] = max(1, round(elapsed.total_seconds() / 60))
        else:
            result["elapsed_minutes"] = 0
        return result

    def get_cached_recap(self, problem_id: int, source_snapshot_id: int) -> str | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT content FROM recaps WHERE problem_id = ? AND source_snapshot_id = ?",
                (problem_id, source_snapshot_id),
            ).fetchone()
        return str(row["content"]) if row else None

    def save_recap(self, problem_id: int, source_snapshot_id: int, content: str) -> None:
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO recaps (problem_id, source_snapshot_id, content, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(problem_id) DO UPDATE SET source_snapshot_id = excluded.source_snapshot_id,
                    content = excluded.content, created_at = excluded.created_at""",
                (problem_id, source_snapshot_id, content, datetime.now().isoformat(timespec="seconds")),
            )

    def get_coach_output(self, problem_id: int, module: str) -> str | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT content FROM coach_outputs WHERE problem_id = ? AND module = ?",
                (problem_id, module),
            ).fetchone()
        return str(row["content"]) if row else None

    def save_coach_output(self, problem_id: int, module: str, content: str) -> None:
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO coach_outputs (problem_id, module, content, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(problem_id, module) DO UPDATE SET
                    content = excluded.content, created_at = excluded.created_at""",
                (problem_id, module, content, datetime.now().isoformat(timespec="seconds")),
            )

    def get_problem(self, problem_id: int) -> Problem | None:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM problems WHERE id = ?", (problem_id,)).fetchone()
        return self._to_problem(row) if row else None

    def list_problems(self, limit: int = 100) -> list[Problem]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM problems ORDER BY updated_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._to_problem(row) for row in rows]

    def due_problems(self, on_date: date | None = None) -> list[Problem]:
        target = (on_date or date.today()).isoformat()
        with self.connect() as connection:
            rows = connection.execute(
                """SELECT * FROM problems
                WHERE next_review IS NOT NULL AND next_review <= ?
                ORDER BY next_review, updated_at""",
                (target,),
            ).fetchall()
        return [self._to_problem(row) for row in rows]

    def add_message(self, problem_id: int, mode: str, role: str, content: str) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        with self.connect() as connection:
            connection.execute(
                "INSERT INTO messages (problem_id, mode, role, content, created_at) VALUES (?, ?, ?, ?, ?)",
                (problem_id, mode, role, content, now),
            )
            connection.execute("UPDATE problems SET updated_at = ? WHERE id = ?", (now, problem_id))

    def conversation(self, problem_id: int, mode: str, limit: int = 20) -> list[dict[str, str]]:
        with self.connect() as connection:
            rows = connection.execute(
                """SELECT role, content FROM (
                    SELECT id, role, content FROM messages
                    WHERE problem_id = ? AND mode = ? ORDER BY id DESC LIMIT ?
                ) ORDER BY id""",
                (problem_id, mode, limit),
            ).fetchall()
        return [{"role": row["role"], "content": row["content"]} for row in rows]

    def set_hint_level(self, problem_id: int, level: int) -> None:
        level = max(0, min(4, level))
        with self.connect() as connection:
            connection.execute(
                "UPDATE problems SET hint_level = ?, updated_at = ? WHERE id = ?",
                (level, datetime.now().isoformat(timespec="seconds"), problem_id),
            )

    def record_review(self, problem_id: int, score: int, hint_used: int, notes: str = "") -> str:
        if score not in (0, 1, 2, 3):
            raise ValueError("recall score must be between 0 and 3")
        intervals = {0: 1, 1: 2, 2: 4, 3: 7}
        next_review = (date.today() + timedelta(days=intervals[score])).isoformat()
        now = datetime.now().isoformat(timespec="seconds")
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO reviews
                (problem_id, reviewed_at, recall_score, hint_used, notes, next_review)
                VALUES (?, ?, ?, ?, ?, ?)""",
                (problem_id, now, score, hint_used, notes, next_review),
            )
            connection.execute(
                """UPDATE problems SET next_review = ?, hint_level = 0,
                status = 'reviewing', updated_at = ? WHERE id = ?""",
                (next_review, now, problem_id),
            )
        return next_review

    def schedule_first_review(self, problem_id: int, days: int = 1) -> str:
        next_review = (date.today() + timedelta(days=days)).isoformat()
        with self.connect() as connection:
            connection.execute(
                "UPDATE problems SET next_review = ?, updated_at = ? WHERE id = ?",
                (next_review, datetime.now().isoformat(timespec="seconds"), problem_id),
            )
        return next_review

    @staticmethod
    def _to_problem(row: sqlite3.Row) -> Problem:
        return Problem(
            id=row["id"], title=row["title"], platform=row["platform"], url=row["url"],
            language=row["language"], statement=row["statement"], statement_images=row["statement_images"],
            learner_thoughts=row["learner_thoughts"], status=row["status"],
            hint_level=row["hint_level"], next_review=row["next_review"],
        )
