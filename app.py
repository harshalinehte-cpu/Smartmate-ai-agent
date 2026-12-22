"""Main Streamlit application entry point for SmartMate AI Agent."""

from __future__ import annotations

import streamlit as st

from src.ai_service import GeminiAIService
from src.config import get_model_name, is_api_key_configured
from src.database import DatabaseManager
from src.ui.chat_assistant import render_chat_assistant
from src.ui.dashboard import render_dashboard
from src.ui.model_controls import ensure_models_loaded, render_model_selector
from src.ui.notes_summarizer import render_notes_summarizer
from src.ui.quiz_generator import render_quiz_generator
from src.ui.study_planner import render_study_planner
from src.ui.task_manager import render_task_manager
from src.ui.theme import apply_theme

NAV_ITEMS = [
    "📊 Progress Dashboard",
    "💬 AI Chat Assistant",
    "✅ Smart Task Manager",
    "📅 AI Study Planner",
    "📝 Notes Summarizer",
    "🧠 Quiz Generator",
]


def _get_db() -> DatabaseManager:
    if "db_manager" not in st.session_state:
        st.session_state["db_manager"] = DatabaseManager()
    return st.session_state["db_manager"]


def main() -> None:
    st.set_page_config(
        page_title="SmartMate AI Agent",
        page_icon="⚡",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    db = _get_db()

    # Load persisted theme preference
    if "theme_mode" not in st.session_state:
        st.session_state["theme_mode"] = db.get_setting("theme_mode", "dark")

    # Load persisted or env-configured model preference (never hard-coded)
    if "gemini_model" not in st.session_state:
        saved_model = db.get_setting("gemini_model", "").strip()
        st.session_state["gemini_model"] = saved_model or get_model_name()

    # Handle programmatic page redirects before sidebar radio instantiates
    nav_target = st.session_state.pop("nav_target", None)
    if nav_target in NAV_ITEMS:
        st.session_state["active_nav"] = nav_target
    elif "active_nav" not in st.session_state:
        st.session_state["active_nav"] = NAV_ITEMS[0]

    # Apply theme CSS
    palette = apply_theme(st.session_state["theme_mode"])

    # Instantiate AI service using existing environment API key
    ai_service = GeminiAIService(model_name=st.session_state["gemini_model"])
    ensure_models_loaded(db, ai_service, force_refresh=False)
    ai_service.model_name = st.session_state.get("gemini_model", "")

    # Sidebar Navigation & Settings
    with st.sidebar:
        st.markdown(
            f"""
            <div class="sm-brand">
                <div class="sm-brand-logo">⚡</div>
                <div>
                    <div style="font-size:1.15rem;font-weight:800;line-height:1.1;">SmartMate AI</div>
                    <div style="font-size:0.78rem;color:{palette['text_muted']};">Personal Productivity Agent</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        selected_page = st.radio(
            "Navigation",
            NAV_ITEMS,
            key="active_nav",
            label_visibility="collapsed",
        )

        st.markdown("---")

        # Appearance (Dark / Light mode)
        st.caption("APPEARANCE")
        is_light = st.toggle(
            "☀️ Light Mode" if st.session_state["theme_mode"] == "light" else "🌙 Dark Mode",
            value=(st.session_state["theme_mode"] == "light"),
            key="theme_toggle_switch",
        )
        new_mode = "light" if is_light else "dark"
        if new_mode != st.session_state["theme_mode"]:
            st.session_state["theme_mode"] = new_mode
            db.set_setting("theme_mode", new_mode)
            st.rerun()

        st.markdown("---")

        # Gemini AI Status & Free-Tier Model Selector
        st.caption("GEMINI FREE TIER ENGINE")
        api_ready = is_api_key_configured()
        if api_ready:
            st.markdown(
                f"<span class='sm-badge' style='background:rgba(16,185,129,0.18);color:{palette['success']};'>"
                "● Free Tier Ready</span>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f"<span class='sm-badge' style='background:rgba(245,158,11,0.18);color:{palette['warning']};'>"
                "● API Key Missing (.env)</span>",
                unsafe_allow_html=True,
            )

        active_model = render_model_selector(
            db, ai_service, key_prefix="sidebar", compact=True
        )
        ai_service.model_name = active_model

        # Quick live snapshot
        stats = db.get_dashboard_stats()
        st.markdown("---")
        st.caption("QUICK SNAPSHOT")
        q1, q2 = st.columns(2)
        with q1:
            st.metric("Done", stats["completed_tasks"])
        with q2:
            st.metric("Open", stats["open_tasks"])

    # Route to selected module
    if selected_page == "📊 Progress Dashboard":
        render_dashboard(db, theme_mode=st.session_state["theme_mode"])
    elif selected_page == "💬 AI Chat Assistant":
        render_chat_assistant(db, ai_service)
    elif selected_page == "✅ Smart Task Manager":
        render_task_manager(db, theme_mode=st.session_state["theme_mode"])
    elif selected_page == "📅 AI Study Planner":
        render_study_planner(db, ai_service, theme_mode=st.session_state["theme_mode"])
    elif selected_page == "📝 Notes Summarizer":
        render_notes_summarizer(db, ai_service, theme_mode=st.session_state["theme_mode"])
    elif selected_page == "🧠 Quiz Generator":
        render_quiz_generator(db, ai_service, theme_mode=st.session_state["theme_mode"])


if __name__ == "__main__":
    main()
