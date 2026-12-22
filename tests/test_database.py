"""Unit tests for the SQLite DatabaseManager."""

from __future__ import annotations

from datetime import date, timedelta
import pytest

from src.database import DatabaseManager


@pytest.fixture()
def db(tmp_path) -> DatabaseManager:
    return DatabaseManager(db_path=tmp_path / "test_smartmate.db")


def test_task_crud_and_filters(db: DatabaseManager) -> None:
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()

    t1 = db.add_task("Build API", "Create endpoints", "Work", "High", tomorrow, "Pending")
    t2 = db.add_task("Write Tests", "Pytest coverage", "Study", "Low", yesterday, "Pending")

    all_tasks = db.get_tasks()
    assert len(all_tasks) == 2

    high_only = db.get_tasks(priority_filter="High")
    assert len(high_only) == 1
    assert high_only[0]["id"] == t1

    search_res = db.get_tasks(search="Pytest")
    assert len(search_res) == 1
    assert search_res[0]["id"] == t2

    assert db.update_task(t1, title="Build REST API", status="In Progress")
    updated = db.get_task(t1)
    assert updated is not None
    assert updated["title"] == "Build REST API"
    assert updated["status"] == "In Progress"
    assert updated["completed_at"] is None

    next_status = db.toggle_task_status(t1)
    assert next_status == "Completed"
    assert db.get_task(t1)["completed_at"] is not None

    assert db.delete_task(t2)
    assert db.get_task(t2) is None

    with pytest.raises(ValueError):
        db.add_task("   ")


def test_chat_history_persistence(db: DatabaseManager) -> None:
    db.add_chat_message("user", "Hello SmartMate!")
    db.add_chat_message("assistant", "Hi! How can I help you stay productive?")

    history = db.get_chat_history()
    assert len(history) == 2
    assert history[0]["role"] == "user"
    assert history[1]["role"] == "assistant"

    db.clear_chat_history()
    assert db.get_chat_history() == []


def test_study_plan_and_adaptive_adjustment(db: DatabaseManager) -> None:
    today = date.today().isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    plan_id = db.create_study_plan(
        title="Finals Prep",
        subjects=["Math", "Physics"],
        daily_hours=2.0,
        target_deadline=tomorrow,
        plan_summary="Initial plan",
        sessions=[
            {
                "day_number": 1,
                "session_date": today,
                "subject": "Math",
                "topic": "Integrals",
                "duration_hours": 1.5,
            },
            {
                "day_number": 2,
                "session_date": tomorrow,
                "subject": "Physics",
                "topic": "Optics",
                "duration_hours": 2.0,
            },
        ],
    )

    sessions = db.get_study_sessions(plan_id)
    assert len(sessions) == 2

    assert db.update_study_session_status(sessions[0]["id"], "Completed")
    assert db.update_study_session_status(sessions[1]["id"], "Delayed")

    # Replace only uncompleted sessions; completed session must be preserved!
    db.replace_uncompleted_sessions(
        plan_id,
        [
            {
                "day_number": 2,
                "session_date": tomorrow,
                "subject": "Physics",
                "topic": "Optics Catch-up & Lab Review",
                "duration_hours": 2.5,
            }
        ],
        new_summary="Adjusted for delayed Physics session.",
    )

    updated_sessions = db.get_study_sessions(plan_id)
    assert len(updated_sessions) == 2
    assert any(s["status"] == "Completed" and s["topic"] == "Integrals" for s in updated_sessions)
    assert any(
        s["status"] == "Pending" and "Catch-up" in s["topic"] for s in updated_sessions
    )
    assert db.get_study_plan(plan_id)["plan_summary"].startswith("Adjusted")

    assert db.delete_study_plan(plan_id)
    assert db.get_study_sessions(plan_id) == []


def test_notes_quizzes_settings_and_dashboard_stats(db: DatabaseManager) -> None:
    db.set_setting("theme_mode", "light")
    assert db.get_setting("theme_mode") == "light"

    sum_id = db.save_note_summary(
        filename="biology.pdf",
        file_type="PDF",
        source_preview="Cells are the basic unit of life.",
        summary="Overview of cell structure.",
        key_points=["Mitochondria produce ATP", "Nucleus stores DNA"],
        study_tips=["Draw diagrams"],
        word_count=420,
    )
    summaries = db.get_note_summaries()
    assert len(summaries) == 1
    assert summaries[0]["id"] == sum_id
    assert len(summaries[0]["key_points"]) == 2

    q_id = db.save_quiz_attempt(
        topic="Biology",
        source_type="notes",
        difficulty="Medium",
        questions=[
            {
                "question": "Powerhouse of the cell?",
                "options": ["Nucleus", "Mitochondria", "Ribosome", "Golgi"],
                "correct_index": 1,
                "explanation": "Mitochondria generate ATP.",
            }
        ],
        user_answers=[1],
        score=1,
    )
    attempts = db.get_quiz_attempts()
    assert len(attempts) == 1
    assert attempts[0]["id"] == q_id

    db.add_task("Task A", priority="High", status="Completed")
    db.add_task(
        "Task B",
        priority="Medium",
        deadline=(date.today() - timedelta(days=2)).isoformat(),
        status="Pending",
    )

    stats = db.get_dashboard_stats()
    assert stats["total_tasks"] == 2
    assert stats["completed_tasks"] == 1
    assert stats["overdue_tasks"] == 1
    assert stats["notes_summarized"] == 1
    assert stats["quizzes_taken"] == 1
    assert stats["avg_quiz_score"] == 100.0
