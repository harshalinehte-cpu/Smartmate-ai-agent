"""Progress Dashboard view for SmartMate AI Agent."""

from __future__ import annotations

from datetime import date, timedelta
import html
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.database import DatabaseManager
from src.ui.theme import (
    get_palette,
    priority_badge_html,
    render_kpi_card,
    render_page_header,
    status_badge_html,
)


def _seed_sample_data(db: DatabaseManager) -> None:
    """Populate realistic starter tasks and study sessions for quick exploration."""
    today = date.today()
    sample_tasks = [
        (
            "Complete Python Algorithms Assignment",
            "Implement BFS, DFS, and Dijkstra shortest path exercises.",
            "Study",
            "High",
            (today + timedelta(days=2)).isoformat(),
            "In Progress",
        ),
        (
            "Review Linear Algebra Lecture Notes",
            "Focus on eigenvalues, eigenvectors, and orthogonality.",
            "Study",
            "Medium",
            (today + timedelta(days=4)).isoformat(),
            "Pending",
        ),
        (
            "Submit Weekly Project Milestone",
            "Push documentation and demo video before Friday evening.",
            "Work",
            "High",
            (today + timedelta(days=1)).isoformat(),
            "Pending",
        ),
        (
            "Organize Study Desk & Notes Folder",
            "Sort PDF readings by course module.",
            "Personal",
            "Low",
            (today - timedelta(days=1)).isoformat(),
            "Completed",
        ),
        (
            "Practice 20 SQL Query Problems",
            "Joins, window functions, and CTE aggregations.",
            "Study",
            "Medium",
            today.isoformat(),
            "Completed",
        ),
    ]
    for title, desc, cat, prio, dl, status in sample_tasks:
        db.add_task(
            title=title,
            description=desc,
            category=cat,
            priority=prio,
            deadline=dl,
            status=status,
        )

    sample_sessions = [
        {
            "day_number": 1,
            "session_date": (today - timedelta(days=2)).isoformat(),
            "subject": "Python",
            "topic": "Data Structures & Complexity",
            "duration_hours": 2.0,
            "status": "Completed",
            "notes": "Solved 8 practice exercises.",
        },
        {
            "day_number": 2,
            "session_date": (today - timedelta(days=1)).isoformat(),
            "subject": "Linear Algebra",
            "topic": "Matrix Transformations",
            "duration_hours": 1.5,
            "status": "Completed",
            "notes": "Reviewed worked examples.",
        },
        {
            "day_number": 3,
            "session_date": today.isoformat(),
            "subject": "SQL & Databases",
            "topic": "Indexing & Query Plans",
            "duration_hours": 1.5,
            "status": "Completed",
            "notes": "Built SQLite benchmarks.",
        },
        {
            "day_number": 4,
            "session_date": (today + timedelta(days=1)).isoformat(),
            "subject": "Python",
            "topic": "Graph Algorithms",
            "duration_hours": 2.0,
            "status": "Pending",
            "notes": "Focus on BFS & Dijkstra.",
        },
        {
            "day_number": 5,
            "session_date": (today + timedelta(days=2)).isoformat(),
            "subject": "Linear Algebra",
            "topic": "Eigenvalues & Practice Quiz",
            "duration_hours": 2.0,
            "status": "Pending",
            "notes": "Complete timed self-test.",
        },
    ]
    db.create_study_plan(
        title="Midterm Readiness Sprint",
        subjects=["Python", "Linear Algebra", "SQL & Databases"],
        daily_hours=2.0,
        target_deadline=(today + timedelta(days=5)).isoformat(),
        plan_summary="Balanced 5-day revision sprint combining core concepts and active problem solving.",
        sessions=sample_sessions,
    )


def render_dashboard(db: DatabaseManager, theme_mode: str = "dark") -> None:
    palette = get_palette(theme_mode)
    stats = db.get_dashboard_stats()

    render_page_header(
        "Progress Dashboard",
        "Track your tasks, study hours, quiz accuracy, and upcoming deadlines at a glance.",
        badge_text="Live Workspace Analytics",
    )

    # Helpful onboarding banner when workspace has no data yet.
    if stats["total_tasks"] == 0 and stats["total_study_sessions"] == 0:
        info_col, btn_col = st.columns([4, 1.4])
        with info_col:
            st.info(
                "Your workspace is fresh! Add tasks, generate an AI study plan, or load "
                "sample data to preview the interactive charts immediately."
            )
        with btn_col:
            if st.button("Load Sample Data", type="primary", use_container_width=True):
                _seed_sample_data(db)
                st.toast("Sample tasks and study plan added!", icon="✅")
                st.rerun()

    # Row 1: KPI Cards
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card(
            "✅",
            "Completed Tasks",
            str(stats["completed_tasks"]),
            f"{stats['task_completion_rate']}% of {stats['total_tasks']} total tasks",
            accent=palette["success"],
        )
    with c2:
        overdue_note = (
            f"{stats['overdue_tasks']} overdue"
            if stats["overdue_tasks"]
            else "All deadlines on track"
        )
        render_kpi_card(
            "📌",
            "Pending Tasks",
            str(stats["open_tasks"]),
            f"{stats['in_progress_tasks']} in progress • {overdue_note}",
            accent=palette["warning"] if stats["overdue_tasks"] == 0 else palette["danger"],
        )
    with c3:
        render_kpi_card(
            "⏱️",
            "Study Hours Done",
            f"{stats['completed_study_hours']}h",
            f"of {stats['total_study_hours']}h planned ({stats['study_completion_rate']}%)",
            accent=palette["primary"],
        )
    with c4:
        render_kpi_card(
            "🧠",
            "Avg Quiz Score",
            f"{stats['avg_quiz_score']}%" if stats["quizzes_taken"] else "—",
            f"{stats['quizzes_taken']} quizzes • {stats['notes_summarized']} notes summarized",
            accent=palette["accent"],
        )

    st.markdown("<div style='height:1rem;'></div>", unsafe_allow_html=True)

    # Row 2: Task Status Donut + Study Progress by Subject
    chart_left, chart_right = st.columns(2)

    with chart_left:
        st.subheader("Task Completion Overview")
        if stats["total_tasks"] > 0:
            task_df = pd.DataFrame(
                {
                    "Status": ["Completed", "In Progress", "Pending"],
                    "Count": [
                        stats["completed_tasks"],
                        stats["in_progress_tasks"],
                        stats["pending_tasks"],
                    ],
                }
            )
            task_df = task_df[task_df["Count"] > 0]
            fig = px.pie(
                task_df,
                names="Status",
                values="Count",
                hole=0.58,
                color="Status",
                color_discrete_map={
                    "Completed": palette["success"],
                    "In Progress": palette["accent"],
                    "Pending": palette["primary"],
                },
                template=palette["plotly_template"],
            )
            fig.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(t=15, b=15, l=10, r=10),
                height=310,
                legend=dict(orientation="h", yanchor="bottom", y=-0.15, xanchor="center", x=0.5),
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.caption("No tasks yet. Add tasks in **Smart Task Manager** to see your breakdown.")

    with chart_right:
        st.subheader("Study Hours by Subject")
        subject_progress = stats["subject_progress"]
        if subject_progress:
            subj_rows = []
            for subj, vals in subject_progress.items():
                subj_rows.append(
                    {
                        "Subject": subj,
                        "Hours": round(vals["completed_hours"], 2),
                        "Progress": "Completed",
                    }
                )
                subj_rows.append(
                    {
                        "Subject": subj,
                        "Hours": round(vals["remaining_hours"], 2),
                        "Progress": "Remaining",
                    }
                )
            subj_df = pd.DataFrame(subj_rows)
            fig2 = px.bar(
                subj_df,
                x="Subject",
                y="Hours",
                color="Progress",
                barmode="stack",
                color_discrete_map={
                    "Completed": palette["success"],
                    "Remaining": palette["primary"],
                },
                template=palette["plotly_template"],
            )
            fig2.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(t=15, b=15, l=10, r=10),
                height=310,
                xaxis_title="",
                yaxis_title="Hours",
                legend=dict(orientation="h", yanchor="bottom", y=-0.22, xanchor="center", x=0.5),
            )
            st.plotly_chart(fig2, use_container_width=True)
        else:
            st.caption("Generate a plan in **AI Study Planner** to track subject study hours.")

    # Row 3: Daily Study Timeline + Priority/Quiz Trend
    row3_left, row3_right = st.columns(2)

    with row3_left:
        st.subheader("Daily Study Timeline")
        daily_study = stats["daily_study"]
        if daily_study:
            dates = sorted(daily_study.keys())
            planned = [daily_study[d]["planned"] for d in dates]
            completed = [daily_study[d]["completed"] for d in dates]
            fig3 = go.Figure()
            fig3.add_trace(
                go.Scatter(
                    x=dates,
                    y=planned,
                    name="Planned Hours",
                    mode="lines+markers",
                    line=dict(color=palette["primary"], width=2.5, dash="dot"),
                )
            )
            fig3.add_trace(
                go.Scatter(
                    x=dates,
                    y=completed,
                    name="Completed Hours",
                    mode="lines+markers",
                    fill="tozeroy",
                    line=dict(color=palette["success"], width=3),
                    fillcolor="rgba(16, 185, 129, 0.16)",
                )
            )
            fig3.update_layout(
                template=palette["plotly_template"],
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(t=15, b=15, l=10, r=10),
                height=290,
                yaxis_title="Hours",
                legend=dict(orientation="h", yanchor="bottom", y=-0.25, xanchor="center", x=0.5),
            )
            st.plotly_chart(fig3, use_container_width=True)
        else:
            st.caption("Your planned vs. completed daily study hours will appear here.")

    with row3_right:
        st.subheader("Quiz Performance & Task Priority")
        quiz_history = stats["quiz_history"]
        if quiz_history:
            q_df = pd.DataFrame(
                [
                    {
                        "Quiz": f"#{idx + 1} {q['topic'][:18]}",
                        "Score (%)": round((q["score"] / q["total_questions"]) * 100, 1)
                        if q["total_questions"]
                        else 0,
                        "Difficulty": q["difficulty"],
                    }
                    for idx, q in enumerate(quiz_history[-10:])
                ]
            )
            fig4 = px.bar(
                q_df,
                x="Quiz",
                y="Score (%)",
                color="Difficulty",
                range_y=[0, 105],
                template=palette["plotly_template"],
                color_discrete_map={
                    "Easy": palette["success"],
                    "Medium": palette["primary"],
                    "Hard": palette["warning"],
                },
            )
            fig4.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(t=15, b=15, l=10, r=10),
                height=290,
                xaxis_title="",
            )
            st.plotly_chart(fig4, use_container_width=True)
        elif stats["total_tasks"] > 0:
            prio_df = pd.DataFrame(
                {
                    "Priority": ["High", "Medium", "Low"],
                    "Tasks": [
                        stats["priority_counts"]["High"],
                        stats["priority_counts"]["Medium"],
                        stats["priority_counts"]["Low"],
                    ],
                }
            )
            fig4 = px.bar(
                prio_df,
                x="Priority",
                y="Tasks",
                color="Priority",
                color_discrete_map={
                    "High": palette["danger"],
                    "Medium": palette["warning"],
                    "Low": palette["success"],
                },
                template=palette["plotly_template"],
            )
            fig4.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(t=15, b=15, l=10, r=10),
                height=290,
                showlegend=False,
            )
            st.plotly_chart(fig4, use_container_width=True)
        else:
            st.caption("Take a quiz in **Quiz Generator** or add tasks to populate this chart.")

    # Row 4: Upcoming Deadlines
    st.markdown("---")
    st.subheader("Upcoming Deadlines")
    upcoming = stats["upcoming_tasks"]
    today_str = date.today().isoformat()
    if not upcoming:
        st.caption("No upcoming open deadlines right now.")
    else:
        for task in upcoming:
            dl = str(task.get("deadline") or "")
            is_overdue = dl and dl < today_str
            dl_tag = (
                f"<span style='color:{palette['danger']};font-weight:700;'>Overdue: {html.escape(dl)}</span>"
                if is_overdue
                else f"<span style='color:{palette['text_muted']};'>Due: {html.escape(dl)}</span>"
            )
            col_info, col_action = st.columns([5, 1.3])
            with col_info:
                st.markdown(
                    f"""
                    <div class="sm-card" style="margin-bottom:0.45rem;padding:0.75rem 1rem;">
                        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.4rem;">
                            <strong>{html.escape(task['title'])}</strong>
                            <span>{dl_tag}</span>
                        </div>
                        <div style="margin-top:0.35rem;">
                            {priority_badge_html(task['priority'])}
                            {status_badge_html(task['status'])}
                            <span class="sm-badge" style="background:rgba(148,163,184,0.16);color:{palette['text_muted']};">{html.escape(task['category'])}</span>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with col_action:
                st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)
                if st.button(
                    "Mark Done",
                    key=f"dash_done_{task['id']}",
                    use_container_width=True,
                ):
                    db.update_task(task["id"], status="Completed")
                    st.toast(f"Completed '{task['title']}'!", icon="🎉")
                    st.rerun()
