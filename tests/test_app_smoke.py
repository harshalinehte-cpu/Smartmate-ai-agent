"""Streamlit AppTest end-to-end UI tests for SmartMate AI Agent."""

from __future__ import annotations

from pathlib import Path
from streamlit.testing.v1 import AppTest

from src.database import DatabaseManager

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")

PAGES = [
    "📊 Progress Dashboard",
    "💬 AI Chat Assistant",
    "✅ Smart Task Manager",
    "📅 AI Study Planner",
    "📝 Notes Summarizer",
    "🧠 Quiz Generator",
]


def test_all_pages_render_and_theme_toggles(tmp_path, monkeypatch) -> None:
    db_file = tmp_path / "smoke.db"
    monkeypatch.setenv("SMARTMATE_DB_PATH", str(db_file))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    at = AppTest.from_file(APP_PATH, default_timeout=25)
    at.run()
    assert not at.exception

    # Switch through every sidebar navigation page and verify clean rendering
    for page in PAGES:
        at.sidebar.radio[0].set_value(page).run()
        assert not at.exception, f"Exception on page {page}: {at.exception}"

    # Toggle light/dark mode switch and verify persistence in SQLite
    at.sidebar.toggle[0].set_value(True).run()
    assert not at.exception
    db = DatabaseManager(db_path=db_file)
    assert db.get_setting("theme_mode") == "light"

    at.sidebar.toggle[0].set_value(False).run()
    assert not at.exception
    assert db.get_setting("theme_mode") == "dark"


def test_dashboard_sample_data_and_task_manager_flow(tmp_path, monkeypatch) -> None:
    db_file = tmp_path / "flow.db"
    monkeypatch.setenv("SMARTMATE_DB_PATH", str(db_file))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    at = AppTest.from_file(APP_PATH, default_timeout=25)
    at.run()
    assert not at.exception

    # Click "Load Sample Data" on empty dashboard to verify charts & KPIs render with real data
    sample_btn = [b for b in at.button if "Load Sample Data" in b.label][0]
    sample_btn.click().run()
    assert not at.exception

    db = DatabaseManager(db_path=db_file)
    stats = db.get_dashboard_stats()
    assert stats["total_tasks"] == 5
    assert stats["total_study_plans"] == 1

    # Navigate to Smart Task Manager and verify tasks render cleanly without raw HTML
    db.add_task(title="Plain Text Task", description="", category="Study", priority="High", status="Pending")
    at.sidebar.radio[0].set_value("✅ Smart Task Manager").run()
    assert not at.exception
    rendered_texts = [m.value for m in at.markdown]
    assert any("Plain Text Task" in t for t in rendered_texts)
    assert any("Priority: High" in t and "Status: Pending" in t and "Category: Study" in t for t in rendered_texts)
    assert not any("sm-badge" in t and "Plain Text Task" in t for t in rendered_texts)

    # Navigate to AI Study Planner and verify active study plan renders cleanly
    at.sidebar.radio[0].set_value("📅 AI Study Planner").run()
    assert not at.exception


def test_chat_assistant_model_selector_is_configurable(tmp_path, monkeypatch) -> None:
    db_file = tmp_path / "models.db"
    monkeypatch.setenv("SMARTMATE_DB_PATH", str(db_file))
    monkeypatch.setenv("GEMINI_MODELS", "test-model-one,test-model-two")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    at = AppTest.from_file(APP_PATH, default_timeout=25)
    at.run()
    assert not at.exception

    # Switch to AI Chat Assistant and confirm configured models are selectable
    at.sidebar.radio[0].set_value("💬 AI Chat Assistant").run()
    assert not at.exception
    assert at.session_state["gemini_model"] == "test-model-one"

    # Change model from Chat Assistant selector and verify SQLite persistence
    at.selectbox[0].set_value("test-model-two").run()
    assert not at.exception
    assert at.session_state["gemini_model"] == "test-model-two"
    db = DatabaseManager(db_path=db_file)
    assert db.get_setting("gemini_model") == "test-model-two"
