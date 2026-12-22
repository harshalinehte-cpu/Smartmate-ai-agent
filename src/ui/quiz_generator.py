"""Interactive MCQ Quiz Generator view for SmartMate AI Agent."""

from __future__ import annotations

import html
import streamlit as st

from src.ai_service import AIServiceError, GeminiAIService
from src.database import DatabaseManager
from src.file_parser import FileParseError, extract_text_from_upload
from src.ui.theme import get_palette, render_api_warning_banner, render_page_header


def render_quiz_generator(
    db: DatabaseManager, ai: GeminiAIService, theme_mode: str = "dark"
) -> None:
    palette = get_palette(theme_mode)

    render_page_header(
        "Quiz Generator",
        "Generate interactive MCQ quizzes from any topic or uploaded study notes with instant scores and explanations.",
        badge_text="Active Recall & Testing",
    )

    if not ai.is_configured():
        render_api_warning_banner()

    tab_quiz, tab_history = st.tabs(["🧠 Take a Quiz", "📊 Quiz History"])

    with tab_quiz:
        shared_notes = st.session_state.get("shared_notes_for_quiz")
        source_options = ["Enter a Topic", "Upload Notes (TXT/PDF)"]
        if shared_notes:
            source_options.append(f"Use Summarized Notes ({shared_notes['filename']})")

        default_src_idx = 2 if shared_notes and st.session_state.pop("prefer_shared_notes", False) else 0
        source_mode = st.radio(
            "Quiz Source",
            source_options,
            index=default_src_idx,
            horizontal=True,
        )

        source_text = ""
        source_label = ""
        is_notes = False

        if source_mode == "Enter a Topic":
            topic_input = st.text_input(
                "Enter Topic or Subject",
                placeholder="e.g., Python Decorators, Photosynthesis, World War II, SQL Joins",
            )
            source_text = topic_input.strip()
            source_label = source_text
            is_notes = False
        elif source_mode == "Upload Notes (TXT/PDF)":
            uploaded = st.file_uploader(
                "Upload notes to generate questions from",
                type=["txt", "pdf"],
                key="quiz_file_uploader",
            )
            if uploaded is not None:
                try:
                    doc = extract_text_from_upload(uploaded)
                    st.success(f"Ready to quiz on **{doc.filename}** ({doc.word_count:,} words).")
                    source_text = doc.text
                    source_label = doc.filename
                    is_notes = True
                except FileParseError as exc:
                    st.error(str(exc))
        else:
            st.info(f"Using notes loaded from Notes Summarizer: **{shared_notes['filename']}**")
            source_text = shared_notes["text"]
            source_label = shared_notes["filename"]
            is_notes = True

        c_num, c_diff, c_gen = st.columns([1, 1, 1.3])
        with c_num:
            num_questions = st.slider("Number of Questions", min_value=3, max_value=10, value=5)
        with c_diff:
            difficulty = st.selectbox("Difficulty", ["Easy", "Medium", "Hard"], index=1)
        with c_gen:
            st.markdown("<div style='height:1.75rem;'></div>", unsafe_allow_html=True)
            gen_clicked = st.button(
                "✨ Generate Quiz",
                type="primary",
                use_container_width=True,
            )

        if gen_clicked:
            if not source_text:
                st.error("Please enter a topic or upload a valid TXT/PDF file first.")
            else:
                with st.spinner("Creating your personalized MCQ quiz with Gemini..."):
                    try:
                        questions = ai.generate_quiz(
                            source_text,
                            is_notes=is_notes,
                            num_questions=num_questions,
                            difficulty=difficulty,
                        )
                        st.session_state["active_quiz"] = {
                            "topic": source_label or "Custom Quiz",
                            "source_type": "notes" if is_notes else "topic",
                            "difficulty": difficulty,
                            "questions": questions,
                            "submitted": False,
                            "user_answers": [],
                            "score": 0,
                        }
                        st.toast(f"Generated {len(questions)} questions!", icon="🧠")
                        st.rerun()
                    except AIServiceError as exc:
                        st.error(str(exc))

        # Active Quiz Interactive Runner
        active_quiz = st.session_state.get("active_quiz")
        if active_quiz:
            st.markdown("---")
            st.markdown(
                f"### Quiz: {active_quiz['topic']} "
                f"<span class='sm-badge' style='background:rgba(99,102,241,0.18);color:{palette['primary']};'>"
                f"{html.escape(active_quiz['difficulty'])}</span>",
                unsafe_allow_html=True,
            )
            questions = active_quiz["questions"]

            if not active_quiz["submitted"]:
                with st.form("quiz_runner_form"):
                    selections: list[int] = []
                    for idx, q in enumerate(questions):
                        st.markdown(f"**Q{idx + 1}. {q['question']}**")
                        choice = st.radio(
                            f"Select answer for Q{idx + 1}",
                            options=list(range(len(q["options"]))),
                            format_func=lambda opt_i, opts=q["options"]: f"{chr(65 + opt_i)}. {opts[opt_i]}",
                            key=f"quiz_q_{idx}",
                            label_visibility="collapsed",
                        )
                        selections.append(int(choice))
                        st.markdown("<div style='height:0.35rem;'></div>", unsafe_allow_html=True)

                    submit_quiz = st.form_submit_button(
                        "Submit Answers & View Explanations",
                        type="primary",
                        use_container_width=True,
                    )

                if submit_quiz:
                    score = sum(
                        1
                        for idx, q in enumerate(questions)
                        if selections[idx] == q["correct_index"]
                    )
                    active_quiz["submitted"] = True
                    active_quiz["user_answers"] = selections
                    active_quiz["score"] = score
                    db.save_quiz_attempt(
                        topic=active_quiz["topic"],
                        source_type=active_quiz["source_type"],
                        difficulty=active_quiz["difficulty"],
                        questions=questions,
                        user_answers=selections,
                        score=score,
                    )
                    st.rerun()
            else:
                score = active_quiz["score"]
                total = len(questions)
                pct = round((score / total) * 100, 1) if total else 0.0
                accent = (
                    palette["success"]
                    if pct >= 80
                    else (palette["warning"] if pct >= 50 else palette["danger"])
                )
                feedback_msg = (
                    "Outstanding work! You've mastered these concepts."
                    if pct >= 80
                    else (
                        "Good effort! Review the explanations below to sharpen your understanding."
                        if pct >= 50
                        else "Great practice run! Read through the explanations below and try again."
                    )
                )
                st.markdown(
                    f"""
                    <div class="sm-card" style="border-left:5px solid {accent};">
                        <div style="font-size:1.45rem;font-weight:800;">
                            🏆 Your Score: {score} / {total} ({pct}%)
                        </div>
                        <div style="margin-top:0.3rem;color:{palette['text_muted']};">
                            {html.escape(feedback_msg)}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                for idx, q in enumerate(questions):
                    user_ans = active_quiz["user_answers"][idx]
                    correct_idx = q["correct_index"]
                    is_right = user_ans == correct_idx
                    border_color = palette["success"] if is_right else palette["danger"]
                    icon = "✅ Correct" if is_right else "❌ Incorrect"

                    user_opt_text = q["options"][user_ans] if 0 <= user_ans < len(q["options"]) else "N/A"
                    correct_opt_text = q["options"][correct_idx]

                    st.markdown(
                        f"""
                        <div class="sm-card" style="border-left:4px solid {border_color};">
                            <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;">
                                <strong>Q{idx + 1}. {html.escape(q['question'])}</strong>
                                <span style="font-weight:700;color:{border_color};">{icon}</span>
                            </div>
                            <div style="margin-top:0.45rem;font-size:0.92rem;">
                                <div><strong>Your Answer:</strong> {chr(65 + user_ans)}. {html.escape(user_opt_text)}</div>
                                <div><strong>Correct Answer:</strong> {chr(65 + correct_idx)}. {html.escape(correct_opt_text)}</div>
                            </div>
                            <div style="margin-top:0.5rem;padding:0.55rem 0.75rem;border-radius:10px;background:rgba(99,102,241,0.1);font-size:0.9rem;">
                                💡 <strong>Explanation:</strong> {html.escape(q['explanation'])}
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                c_retry, c_clear = st.columns(2)
                with c_retry:
                    if st.button("🔁 Retake Same Quiz", use_container_width=True):
                        active_quiz["submitted"] = False
                        active_quiz["user_answers"] = []
                        st.rerun()
                with c_clear:
                    if st.button("✨ Start New Quiz", type="primary", use_container_width=True):
                        st.session_state.pop("active_quiz", None)
                        st.rerun()

    with tab_history:
        attempts = db.get_quiz_attempts()
        if not attempts:
            st.info("No completed quizzes yet. Generate and submit a quiz to track your scores here.")
        else:
            for att in attempts:
                total = att["total_questions"]
                score = att["score"]
                pct = round((score / total) * 100, 1) if total else 0.0
                with st.expander(
                    f"🧠 {att['topic']} — {score}/{total} ({pct}%) • {att['difficulty']} • {att['created_at'][:10]}"
                ):
                    for idx, q in enumerate(att["questions"]):
                        u_idx = att["user_answers"][idx] if idx < len(att["user_answers"]) else -1
                        c_idx = q["correct_index"]
                        mark = "✅" if u_idx == c_idx else "❌"
                        st.markdown(f"**{mark} Q{idx + 1}. {q['question']}**")
                        st.caption(
                            f"Correct: {q['options'][c_idx]} | Explanation: {q['explanation']}"
                        )
                    if st.button("🗑️ Delete Attempt", key=f"del_quiz_{att['id']}"):
                        db.delete_quiz_attempt(att["id"])
                        st.toast("Quiz attempt removed.", icon="🗑️")
                        st.rerun()
