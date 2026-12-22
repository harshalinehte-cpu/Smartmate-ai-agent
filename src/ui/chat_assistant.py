"""AI Chat Assistant view for SmartMate AI Agent."""

from __future__ import annotations

import streamlit as st

from src.ai_service import AIServiceError, GeminiAIService
from src.database import DatabaseManager
from src.ui.model_controls import render_model_selector
from src.ui.theme import render_api_warning_banner, render_page_header

QUICK_PROMPTS = [
    "What should I prioritize first based on my current tasks?",
    "Explain the Feynman learning technique in simple terms.",
    "Give me a 25-minute deep focus routine to avoid distractions.",
    "How can I prepare effectively for an exam in 7 days?",
]


def _build_productivity_context(db: DatabaseManager) -> str:
    stats = db.get_dashboard_stats()
    upcoming = [
        f"- {t['title']} (Priority: {t['priority']}, Status: {t['status']}, Due: {t['deadline']})"
        for t in stats["upcoming_tasks"][:5]
    ]
    upcoming_block = "\n".join(upcoming) if upcoming else "- No upcoming deadlines."
    return (
        f"Tasks: {stats['completed_tasks']} completed, {stats['open_tasks']} open "
        f"({stats['overdue_tasks']} overdue).\n"
        f"Study hours: {stats['completed_study_hours']}h completed out of "
        f"{stats['total_study_hours']}h planned.\n"
        f"Quizzes taken: {stats['quizzes_taken']} (avg score {stats['avg_quiz_score']}%).\n"
        f"Top upcoming tasks:\n{upcoming_block}"
    )


def render_chat_assistant(db: DatabaseManager, ai: GeminiAIService) -> None:
    render_page_header(
        "AI Chat Assistant",
        "Ask questions in natural language and get clear, simple answers with full conversation memory.",
        badge_text="Gemini Free Tier Only",
    )

    if not ai.is_configured():
        render_api_warning_banner()

    # Configurable Gemini model selector right inside Chat Assistant
    status_icon = "🟢" if st.session_state.get("model_verified") else "🤖"
    with st.expander(
        f"{status_icon} Model Settings — Active: {ai.model_name or 'Not selected'}",
        expanded=not bool(ai.model_name),
    ):
        active_model = render_model_selector(db, ai, key_prefix="chat", compact=False)
        ai.model_name = active_model

    # Controls bar
    ctrl_left, ctrl_right = st.columns([3.5, 1.2])
    with ctrl_left:
        include_context = st.toggle(
            "Share my task & study progress with SmartMate for personalized advice",
            value=True,
            key="chat_include_context",
        )
    with ctrl_right:
        if st.button("Clear History", use_container_width=True):
            db.clear_chat_history()
            st.toast("Conversation history cleared.", icon="🧹")
            st.rerun()

    history = db.get_chat_history()

    # Starter suggestions when conversation is empty
    if not history:
        st.markdown("#### Try asking SmartMate:")
        cols = st.columns(2)
        for idx, prompt_text in enumerate(QUICK_PROMPTS):
            with cols[idx % 2]:
                if st.button(
                    f"💬 {prompt_text}",
                    key=f"quick_prompt_{idx}",
                    use_container_width=True,
                ):
                    st.session_state["pending_chat_prompt"] = prompt_text
                    st.rerun()

    # Render saved chat history
    for msg in history:
        avatar = "🧑‍💻" if msg["role"] == "user" else "🤖"
        with st.chat_message(msg["role"], avatar=avatar):
            st.markdown(msg["content"])

    # Handle either typed input or clicked starter prompt
    queued_prompt = st.session_state.pop("pending_chat_prompt", None)
    user_input = st.chat_input("Ask SmartMate anything about your studies, tasks, or goals...")
    prompt = queued_prompt or user_input

    if prompt:
        with st.chat_message("user", avatar="🧑‍💻"):
            st.markdown(prompt)

        context_str = _build_productivity_context(db) if include_context else None

        with st.chat_message("assistant", avatar="🤖"):
            with st.spinner(f"SmartMate is thinking ({ai.model_name or 'no model'})..."):
                try:
                    reply = ai.chat(
                        prompt,
                        history=history,
                        productivity_context=context_str,
                    )
                    st.markdown(reply)
                    db.add_chat_message("user", prompt)
                    db.add_chat_message("assistant", reply)
                except AIServiceError as exc:
                    st.error(str(exc))
