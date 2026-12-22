"""SQLite persistence layer for SmartMate AI Agent."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterator

from src.config import get_db_path


class DatabaseManager:
    """Manages SQLite schema and CRUD operations for all SmartMate modules."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else get_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), detect_types=sqlite3.PARSE_DECLTYPES)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self) -> None:
        """Create required tables if they do not exist."""
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    category TEXT DEFAULT 'General',
                    priority TEXT NOT NULL DEFAULT 'Medium'
                        CHECK (priority IN ('High', 'Medium', 'Low')),
                    deadline TEXT,
                    status TEXT NOT NULL DEFAULT 'Pending'
                        CHECK (status IN ('Pending', 'In Progress', 'Completed')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT
                );

                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL DEFAULT 'default',
                    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS study_plans (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    subjects_json TEXT NOT NULL,
                    daily_hours REAL NOT NULL,
                    target_deadline TEXT NOT NULL,
                    plan_summary TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS study_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    plan_id INTEGER NOT NULL,
                    day_number INTEGER NOT NULL,
                    session_date TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    duration_hours REAL NOT NULL DEFAULT 1.0,
                    status TEXT NOT NULL DEFAULT 'Pending'
                        CHECK (status IN ('Pending', 'Completed', 'Delayed')),
                    notes TEXT DEFAULT '',
                    completed_at TEXT,
                    FOREIGN KEY (plan_id) REFERENCES study_plans(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS note_summaries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    filename TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    source_preview TEXT DEFAULT '',
                    summary TEXT NOT NULL,
                    key_points_json TEXT NOT NULL,
                    study_tips_json TEXT DEFAULT '[]',
                    word_count INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS quiz_attempts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL,
                    source_type TEXT NOT NULL DEFAULT 'topic',
                    difficulty TEXT NOT NULL DEFAULT 'Medium',
                    total_questions INTEGER NOT NULL,
                    score INTEGER NOT NULL,
                    questions_json TEXT NOT NULL,
                    user_answers_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )

    @staticmethod
    def _now_iso() -> str:
        return datetime.now().isoformat(timespec="seconds")

    # ------------------------------------------------------------------
    # App Settings
    # ------------------------------------------------------------------
    def get_setting(self, key: str, default: str = "") -> str:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?", (key,)
            ).fetchone()
            return str(row["value"]) if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, str(value)),
            )

    # ------------------------------------------------------------------
    # Tasks CRUD
    # ------------------------------------------------------------------
    def add_task(
        self,
        title: str,
        description: str = "",
        category: str = "General",
        priority: str = "Medium",
        deadline: str | None = None,
        status: str = "Pending",
    ) -> int:
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Task title cannot be empty.")
        if priority not in ("High", "Medium", "Low"):
            priority = "Medium"
        if status not in ("Pending", "In Progress", "Completed"):
            status = "Pending"

        now = self._now_iso()
        completed_at = now if status == "Completed" else None
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO tasks
                    (title, description, category, priority, deadline, status,
                     created_at, updated_at, completed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    clean_title,
                    description.strip(),
                    category.strip() or "General",
                    priority,
                    deadline,
                    status,
                    now,
                    now,
                    completed_at,
                ),
            )
            return int(cur.lastrowid)

    def get_tasks(
        self,
        status_filter: str | None = None,
        priority_filter: str | None = None,
        search: str | None = None,
    ) -> list[dict[str, Any]]:
        query = "SELECT * FROM tasks WHERE 1=1"
        params: list[Any] = []

        if status_filter and status_filter != "All":
            query += " AND status = ?"
            params.append(status_filter)
        if priority_filter and priority_filter != "All":
            query += " AND priority = ?"
            params.append(priority_filter)
        if search and search.strip():
            like = f"%{search.strip()}%"
            query += " AND (title LIKE ? OR description LIKE ? OR category LIKE ?)"
            params.extend([like, like, like])

        query += """
            ORDER BY
                CASE status WHEN 'Completed' THEN 1 ELSE 0 END ASC,
                CASE WHEN deadline IS NULL OR deadline = '' THEN 1 ELSE 0 END ASC,
                deadline ASC,
                CASE priority WHEN 'High' THEN 0 WHEN 'Medium' THEN 1 ELSE 2 END ASC,
                id DESC
        """
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def get_task(self, task_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            return dict(row) if row else None

    def update_task(
        self,
        task_id: int,
        *,
        title: str | None = None,
        description: str | None = None,
        category: str | None = None,
        priority: str | None = None,
        deadline: str | None = None,
        status: str | None = None,
    ) -> bool:
        existing = self.get_task(task_id)
        if not existing:
            return False

        new_title = title.strip() if title is not None else existing["title"]
        if not new_title:
            raise ValueError("Task title cannot be empty.")

        new_desc = description.strip() if description is not None else existing["description"]
        new_cat = (category.strip() or "General") if category is not None else existing["category"]
        new_priority = priority if priority in ("High", "Medium", "Low") else existing["priority"]
        new_deadline = deadline if deadline is not None else existing["deadline"]
        new_status = (
            status if status in ("Pending", "In Progress", "Completed") else existing["status"]
        )

        now = self._now_iso()
        completed_at = existing["completed_at"]
        if new_status == "Completed" and existing["status"] != "Completed":
            completed_at = now
        elif new_status != "Completed":
            completed_at = None

        with self._connect() as conn:
            conn.execute(
                """
                UPDATE tasks
                SET title = ?, description = ?, category = ?, priority = ?,
                    deadline = ?, status = ?, updated_at = ?, completed_at = ?
                WHERE id = ?
                """,
                (
                    new_title,
                    new_desc,
                    new_cat,
                    new_priority,
                    new_deadline,
                    new_status,
                    now,
                    completed_at,
                    task_id,
                ),
            )
            return True

    def toggle_task_status(self, task_id: int) -> str | None:
        task = self.get_task(task_id)
        if not task:
            return None
        next_status = "Pending" if task["status"] == "Completed" else "Completed"
        self.update_task(task_id, status=next_status)
        return next_status

    def delete_task(self, task_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Chat History
    # ------------------------------------------------------------------
    def add_chat_message(
        self, role: str, content: str, session_id: str = "default"
    ) -> int:
        if role not in ("user", "assistant"):
            raise ValueError("Chat role must be 'user' or 'assistant'.")
        now = self._now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO chat_messages (session_id, role, content, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (session_id, role, content, now),
            )
            return int(cur.lastrowid)

    def get_chat_history(
        self, session_id: str = "default", limit: int = 100
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM (
                    SELECT * FROM chat_messages
                    WHERE session_id = ?
                    ORDER BY id DESC
                    LIMIT ?
                ) sub
                ORDER BY id ASC
                """,
                (session_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def clear_chat_history(self, session_id: str = "default") -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM chat_messages WHERE session_id = ?", (session_id,))

    # ------------------------------------------------------------------
    # Study Plans & Sessions
    # ------------------------------------------------------------------
    def create_study_plan(
        self,
        title: str,
        subjects: list[str],
        daily_hours: float,
        target_deadline: str,
        plan_summary: str,
        sessions: list[dict[str, Any]],
    ) -> int:
        now = self._now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO study_plans
                    (title, subjects_json, daily_hours, target_deadline,
                     plan_summary, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    title.strip() or "Personalized Study Plan",
                    json.dumps(subjects),
                    float(daily_hours),
                    target_deadline,
                    plan_summary.strip(),
                    now,
                    now,
                ),
            )
            plan_id = int(cur.lastrowid)
            self._insert_sessions(conn, plan_id, sessions)
            return plan_id

    @staticmethod
    def _insert_sessions(
        conn: sqlite3.Connection, plan_id: int, sessions: list[dict[str, Any]]
    ) -> None:
        for idx, item in enumerate(sessions, start=1):
            status = item.get("status", "Pending")
            if status not in ("Pending", "Completed", "Delayed"):
                status = "Pending"
            completed_at = item.get("completed_at")
            conn.execute(
                """
                INSERT INTO study_sessions
                    (plan_id, day_number, session_date, subject, topic,
                     duration_hours, status, notes, completed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    plan_id,
                    int(item.get("day_number", idx)),
                    str(item.get("session_date", date.today().isoformat())),
                    str(item.get("subject", "General")).strip() or "General",
                    str(item.get("topic", "Focused Study")).strip() or "Focused Study",
                    max(0.25, float(item.get("duration_hours", 1.0))),
                    status,
                    str(item.get("notes", "")).strip(),
                    completed_at,
                ),
            )

    def get_study_plans(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM study_plans ORDER BY updated_at DESC, id DESC"
            ).fetchall()
            plans: list[dict[str, Any]] = []
            for row in rows:
                d = dict(row)
                d["subjects"] = json.loads(d["subjects_json"])
                plans.append(d)
            return plans

    def get_study_plan(self, plan_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM study_plans WHERE id = ?", (plan_id,)
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            d["subjects"] = json.loads(d["subjects_json"])
            return d

    def get_study_sessions(self, plan_id: int) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM study_sessions
                WHERE plan_id = ?
                ORDER BY session_date ASC, day_number ASC, id ASC
                """,
                (plan_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def update_study_session_status(self, session_id: int, status: str) -> bool:
        if status not in ("Pending", "Completed", "Delayed"):
            raise ValueError("Invalid study session status.")
        now = self._now_iso()
        completed_at = now if status == "Completed" else None
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE study_sessions
                SET status = ?, completed_at = ?
                WHERE id = ?
                """,
                (status, completed_at, session_id),
            )
            if cur.rowcount > 0:
                conn.execute(
                    """
                    UPDATE study_plans SET updated_at = ?
                    WHERE id = (SELECT plan_id FROM study_sessions WHERE id = ?)
                    """,
                    (now, session_id),
                )
                return True
            return False

    def replace_uncompleted_sessions(
        self,
        plan_id: int,
        new_sessions: list[dict[str, Any]],
        new_summary: str | None = None,
    ) -> None:
        """Keep completed sessions intact and replace pending/delayed ones with adjusted schedule."""
        now = self._now_iso()
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM study_sessions WHERE plan_id = ? AND status != 'Completed'",
                (plan_id,),
            )
            self._insert_sessions(conn, plan_id, new_sessions)
            if new_summary is not None:
                conn.execute(
                    "UPDATE study_plans SET plan_summary = ?, updated_at = ? WHERE id = ?",
                    (new_summary.strip(), now, plan_id),
                )
            else:
                conn.execute(
                    "UPDATE study_plans SET updated_at = ? WHERE id = ?",
                    (now, plan_id),
                )

    def delete_study_plan(self, plan_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM study_plans WHERE id = ?", (plan_id,))
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Note Summaries
    # ------------------------------------------------------------------
    def save_note_summary(
        self,
        filename: str,
        file_type: str,
        source_preview: str,
        summary: str,
        key_points: list[str],
        study_tips: list[str] | None = None,
        word_count: int = 0,
    ) -> int:
        now = self._now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO note_summaries
                    (filename, file_type, source_preview, summary,
                     key_points_json, study_tips_json, word_count, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    filename,
                    file_type,
                    source_preview[:1000],
                    summary,
                    json.dumps(key_points),
                    json.dumps(study_tips or []),
                    int(word_count),
                    now,
                ),
            )
            return int(cur.lastrowid)

    def get_note_summaries(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM note_summaries ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            results: list[dict[str, Any]] = []
            for row in rows:
                d = dict(row)
                d["key_points"] = json.loads(d["key_points_json"])
                d["study_tips"] = json.loads(d.get("study_tips_json") or "[]")
                results.append(d)
            return results

    def delete_note_summary(self, summary_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM note_summaries WHERE id = ?", (summary_id,))
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Quiz Attempts
    # ------------------------------------------------------------------
    def save_quiz_attempt(
        self,
        topic: str,
        source_type: str,
        difficulty: str,
        questions: list[dict[str, Any]],
        user_answers: list[int],
        score: int,
    ) -> int:
        now = self._now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO quiz_attempts
                    (topic, source_type, difficulty, total_questions, score,
                     questions_json, user_answers_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    topic.strip() or "Untitled Quiz",
                    source_type,
                    difficulty,
                    len(questions),
                    int(score),
                    json.dumps(questions),
                    json.dumps(user_answers),
                    now,
                ),
            )
            return int(cur.lastrowid)

    def get_quiz_attempts(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM quiz_attempts ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            results: list[dict[str, Any]] = []
            for row in rows:
                d = dict(row)
                d["questions"] = json.loads(d["questions_json"])
                d["user_answers"] = json.loads(d["user_answers_json"])
                results.append(d)
            return results

    def delete_quiz_attempt(self, attempt_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM quiz_attempts WHERE id = ?", (attempt_id,))
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Dashboard Analytics
    # ------------------------------------------------------------------
    def get_dashboard_stats(self) -> dict[str, Any]:
        today_str = date.today().isoformat()
        with self._connect() as conn:
            tasks = [dict(r) for r in conn.execute("SELECT * FROM tasks").fetchall()]
            sessions = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM study_sessions ORDER BY session_date ASC"
                ).fetchall()
            ]
            quizzes = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, topic, difficulty, total_questions, score, created_at "
                    "FROM quiz_attempts ORDER BY created_at ASC"
                ).fetchall()
            ]
            notes_count = conn.execute(
                "SELECT COUNT(*) AS cnt FROM note_summaries"
            ).fetchone()["cnt"]
            plans_count = conn.execute(
                "SELECT COUNT(*) AS cnt FROM study_plans"
            ).fetchone()["cnt"]

        total_tasks = len(tasks)
        completed_tasks = sum(1 for t in tasks if t["status"] == "Completed")
        in_progress_tasks = sum(1 for t in tasks if t["status"] == "In Progress")
        pending_tasks = sum(1 for t in tasks if t["status"] == "Pending")
        overdue_tasks = sum(
            1
            for t in tasks
            if t["status"] != "Completed"
            and t.get("deadline")
            and str(t["deadline"]) < today_str
        )

        priority_counts = {"High": 0, "Medium": 0, "Low": 0}
        for t in tasks:
            if t["priority"] in priority_counts:
                priority_counts[t["priority"]] += 1

        total_study_hours = round(sum(float(s["duration_hours"]) for s in sessions), 2)
        completed_study_hours = round(
            sum(float(s["duration_hours"]) for s in sessions if s["status"] == "Completed"),
            2,
        )
        delayed_sessions = sum(1 for s in sessions if s["status"] == "Delayed")
        completed_sessions = sum(1 for s in sessions if s["status"] == "Completed")

        # Study hours grouped by subject
        subject_progress: dict[str, dict[str, float]] = {}
        for s in sessions:
            subj = s["subject"]
            entry = subject_progress.setdefault(
                subj, {"completed_hours": 0.0, "remaining_hours": 0.0}
            )
            if s["status"] == "Completed":
                entry["completed_hours"] += float(s["duration_hours"])
            else:
                entry["remaining_hours"] += float(s["duration_hours"])

        # Study hours by date
        daily_study: dict[str, dict[str, float]] = {}
        for s in sessions:
            dt = str(s["session_date"])
            entry = daily_study.setdefault(dt, {"completed": 0.0, "planned": 0.0})
            entry["planned"] += float(s["duration_hours"])
            if s["status"] == "Completed":
                entry["completed"] += float(s["duration_hours"])

        # Average quiz percentage
        quiz_percentages = [
            round((q["score"] / q["total_questions"]) * 100, 1)
            for q in quizzes
            if q["total_questions"] > 0
        ]
        avg_quiz_score = (
            round(sum(quiz_percentages) / len(quiz_percentages), 1)
            if quiz_percentages
            else 0.0
        )

        upcoming_tasks = [
            t
            for t in tasks
            if t["status"] != "Completed" and t.get("deadline")
        ]
        upcoming_tasks.sort(key=lambda x: str(x["deadline"]))

        return {
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "in_progress_tasks": in_progress_tasks,
            "pending_tasks": pending_tasks,
            "open_tasks": pending_tasks + in_progress_tasks,
            "overdue_tasks": overdue_tasks,
            "task_completion_rate": round((completed_tasks / total_tasks) * 100, 1)
            if total_tasks
            else 0.0,
            "priority_counts": priority_counts,
            "total_study_plans": plans_count,
            "total_study_sessions": len(sessions),
            "completed_sessions": completed_sessions,
            "delayed_sessions": delayed_sessions,
            "total_study_hours": total_study_hours,
            "completed_study_hours": completed_study_hours,
            "study_completion_rate": round(
                (completed_study_hours / total_study_hours) * 100, 1
            )
            if total_study_hours
            else 0.0,
            "subject_progress": subject_progress,
            "daily_study": daily_study,
            "notes_summarized": notes_count,
            "quizzes_taken": len(quizzes),
            "avg_quiz_score": avg_quiz_score,
            "quiz_history": quizzes,
            "upcoming_tasks": upcoming_tasks[:8],
            "all_tasks": tasks,
        }
