"""AI Study Planner view for SmartMate AI Agent."""

from __future__ import annotations

from datetime import date, timedelta
import html
import pandas as pd
import streamlit as st

from src.ai_service import AIServiceError, GeminiAIService
from src.database import DatabaseManager
from src.ui.theme import (
    get_palette,
    render_api_warning_banner,
    render_page_header,
    status_badge_html,
)

SESSION_STATUSES = ["Pending", "Completed", "Delayed"]


def render_study_planner(
    db: DatabaseManager, ai: GeminiAIService, theme_mode: str = "dark"
) -> None:
    palette = get_palette(theme_mode)

    render_page_header(
        "AI Study Planner",
        "Create personalized daily study schedules and dynamically rebalance them when sessions are completed or delayed.",
        badge_text="Adaptive Study Scheduling",
    )

    if not ai.is_configured():
        render_api_warning_banner()

    plans = db.get_study_plans()
    tab_active, tab_create = st.tabs(["📅 My Study Plans", "✨ Generate New Plan"])

    # ------------------------------------------------------------------
    # Tab 1: Active Study Plans & Adaptive Adjustment
    # ------------------------------------------------------------------
    with tab_active:
        if not plans:
            st.info(
                "You don't have any study plans yet. Switch to **✨ Generate New Plan** to create one with Gemini AI."
            )
        else:
            plan_labels = {
                p["id"]: f"{p['title']} (Deadline: {p['target_deadline']})"
                for p in plans
            }
            selected_id = st.selectbox(
                "Select a Study Plan",
                options=list(plan_labels.keys()),
                format_func=lambda pid: plan_labels[pid],
            )
            plan = db.get_study_plan(selected_id)
            if plan:
                sessions = db.get_study_sessions(selected_id)
                total_sessions = len(sessions)
                completed_sessions = sum(1 for s in sessions if s["status"] == "Completed")
                delayed_sessions = sum(1 for s in sessions if s["status"] == "Delayed")
                total_hrs = round(sum(float(s["duration_hours"]) for s in sessions), 1)
                done_hrs = round(
                    sum(float(s["duration_hours"]) for s in sessions if s["status"] == "Completed"),
                    1,
                )
                pct = int((completed_sessions / total_sessions) * 100) if total_sessions else 0

                # Plan overview card
                st.markdown(
                    f"""
                    <div class="sm-card" style="border-left:4px solid {palette['primary']};">
                        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.5rem;">
                            <h4 style="margin:0;">{html.escape(plan['title'])}</h4>
                            <span style="color:{palette['text_muted']};font-size:0.88rem;">
                                🎯 Deadline: <strong>{html.escape(plan['target_deadline'])}</strong> •
                                ⏱️ {plan['daily_hours']}h/day
                            </span>
                        </div>
                        <p style="margin:0.5rem 0 0.4rem 0;color:{palette['text_muted']};">
                            {html.escape(plan['plan_summary'] or 'Follow your daily sessions below.')}
                        </p>
                        <div style="font-size:0.85rem;color:{palette['text_muted']};">
                            <strong>Subjects:</strong> {html.escape(', '.join(plan['subjects']))}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                # Progress bar & stats
                st.progress(pct / 100.0, text=f"Progress: {completed_sessions}/{total_sessions} sessions completed ({done_hrs}h / {total_hrs}h) • {delayed_sessions} delayed")

                # Adaptive AI Rescheduling Box
                with st.expander(
                    f"🔄 Adjust Plan with AI {'(Recommended — Delayed Sessions Detected!)' if delayed_sessions else ''}",
                    expanded=(delayed_sessions > 0),
                ):
                    st.caption(
                        "Completed sessions are always preserved. SmartMate will rebalance your "
                        "delayed and remaining topics from today through your deadline."
                    )
                    adj_reason = st.text_input(
                        "What changed? (optional)",
                        placeholder="e.g., Missed 2 days due to illness, or finished Algebra early and want more Calculus practice",
                        key=f"adj_reason_{selected_id}",
                    )
                    adj_hours = st.number_input(
                        "Updated daily study hours",
                        min_value=0.5,
                        max_value=14.0,
                        value=float(plan["daily_hours"]),
                        step=0.5,
                        key=f"adj_hours_{selected_id}",
                    )
                    if st.button(
                        "🤖 Recalculate & Adjust Schedule",
                        type="primary",
                        key=f"adjust_btn_{selected_id}",
                    ):
                        with st.spinner("Gemini is rebalancing your study schedule..."):
                            try:
                                adjusted = ai.adjust_study_plan(
                                    plan_title=plan["title"],
                                    subjects=plan["subjects"],
                                    daily_hours=adj_hours,
                                    deadline=plan["target_deadline"],
                                    current_sessions=sessions,
                                    adjustment_reason=adj_reason,
                                )
                                db.replace_uncompleted_sessions(
                                    selected_id,
                                    adjusted["sessions"],
                                    new_summary=adjusted["plan_summary"],
                                )
                                st.toast("Study plan adjusted successfully!", icon="✨")
                                st.rerun()
                            except AIServiceError as exc:
                                st.error(str(exc))

                # Action bar: export & delete
                exp_col, del_col = st.columns([1.4, 1.2])
                with exp_col:
                    if sessions:
                        csv_bytes = pd.DataFrame(sessions)[
                            ["day_number", "session_date", "subject", "topic", "duration_hours", "status", "notes"]
                        ].to_csv(index=False).encode("utf-8")
                        st.download_button(
                            "📥 Export Schedule (CSV)",
                            data=csv_bytes,
                            file_name=f"study_plan_{selected_id}.csv",
                            mime="text/csv",
                            use_container_width=True,
                        )
                with del_col:
                    if st.button("🗑️ Delete Plan", key=f"del_plan_{selected_id}", use_container_width=True):
                        db.delete_study_plan(selected_id)
                        st.toast("Study plan deleted.", icon="🗑️")
                        st.rerun()

                # Daily Sessions List
                st.markdown("#### Daily Schedule")
                for sess in sessions:
                    sid = sess["id"]
                    c_info, c_status, c_task = st.columns([3.8, 1.35, 1.15])
                    with c_info:
                        st.markdown(
                            f"""
                            <div class="sm-card" style="padding:0.8rem 1rem;margin-bottom:0.5rem;">
                                <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.4rem;">
                                    <strong>Day {sess['day_number']} • {html.escape(sess['topic'])}</strong>
                                    <span style="color:{palette['text_muted']};font-size:0.84rem;">
                                        📅 {html.escape(sess['session_date'])} • ⏱️ {sess['duration_hours']}h
                                    </span>
                                </div>
                                <div style="margin-top:0.35rem;">
                                    <span class="sm-badge" style="background:rgba(99,102,241,0.18);color:{palette['primary']};">📚 {html.escape(sess['subject'])}</span>
                                    {status_badge_html(sess['status'])}
                                </div>
                                {f"<div style='margin-top:0.35rem;font-size:0.86rem;color:{palette['text_muted']};'>💡 {html.escape(sess['notes'])}</div>" if sess.get('notes') else ''}
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                    with c_status:
                        st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)
                        new_status = st.selectbox(
                            "Status",
                            SESSION_STATUSES,
                            index=SESSION_STATUSES.index(sess["status"]),
                            key=f"sess_status_{sid}",
                            label_visibility="collapsed",
                        )
                        if new_status != sess["status"]:
                            db.update_study_session_status(sid, new_status)
                            st.toast(f"Marked session as {new_status}.", icon="📌")
                            st.rerun()
                    with c_task:
                        st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)
                        if st.button(
                            "+ Task",
                            key=f"sess_to_task_{sid}",
                            help="Send this study session to Smart Task Manager",
                            use_container_width=True,
                        ):
                            db.add_task(
                                title=f"Study: {sess['subject']} - {sess['topic']}",
                                description=sess.get("notes") or f"Planned {sess['duration_hours']}h study session.",
                                category="Study",
                                priority="Medium",
                                deadline=sess["session_date"],
                                status="Completed" if sess["status"] == "Completed" else "Pending",
                            )
                            st.toast("Added to Smart Task Manager!", icon="✅")

    # ------------------------------------------------------------------
    # Tab 2: Generate New AI Study Plan
    # ------------------------------------------------------------------
    with tab_create:
        st.markdown("Tell SmartMate what you are studying and when your deadline is.")
        with st.form("generate_study_plan_form"):
            plan_title = st.text_input(
                "Plan Title",
                placeholder="e.g., Final Exam Prep — Spring Semester",
            )
            subjects_raw = st.text_area(
                "Subjects (comma-separated or one per line) *",
                placeholder="Data Structures\nOperating Systems\nLinear Algebra",
                height=100,
            )
            col_hrs, col_start, col_end = st.columns(3)
            with col_hrs:
                daily_hours = st.slider(
                    "Available Study Hours / Day",
                    min_value=0.5,
                    max_value=12.0,
                    value=2.5,
                    step=0.5,
                )
            with col_start:
                start_dt = st.date_input("Start Date", value=date.today())
            with col_end:
                end_dt = st.date_input(
                    "Target Deadline", value=date.today() + timedelta(days=7)
                )

            goal_notes = st.text_area(
                "Goals, Weak Areas, or Preferences (optional)",
                placeholder="e.g., Spend extra time on Dynamic Programming and include mock tests on the last 2 days.",
                height=80,
            )

            submitted = st.form_submit_button(
                "✨ Generate Personalized Study Plan",
                type="primary",
                use_container_width=True,
            )

            if submitted:
                subjects = [
                    part.strip()
                    for line in subjects_raw.splitlines()
                    for part in line.split(",")
                    if part.strip()
                ]
                if not subjects:
                    st.error("Please enter at least one subject.")
                elif end_dt < start_dt:
                    st.error("Target deadline must be on or after the start date.")
                else:
                    with st.spinner("Generating your personalized study schedule with Gemini..."):
                        try:
                            generated = ai.generate_study_plan(
                                subjects=subjects,
                                daily_hours=daily_hours,
                                start_date=start_dt.isoformat(),
                                deadline=end_dt.isoformat(),
                                goal_notes=goal_notes,
                            )
                            title_final = (
                                plan_title.strip()
                                or f"{subjects[0]} & Study Plan ({end_dt.isoformat()})"
                            )
                            db.create_study_plan(
                                title=title_final,
                                subjects=subjects,
                                daily_hours=daily_hours,
                                target_deadline=end_dt.isoformat(),
                                plan_summary=generated["plan_summary"],
                                sessions=generated["sessions"],
                            )
                            st.success(
                                f"Study plan **{title_final}** created with "
                                f"{len(generated['sessions'])} sessions! Switch to **📅 My Study Plans** to track it."
                            )
                            st.rerun()
                        except AIServiceError as exc:
                            st.error(str(exc))
