"""Smart Task Manager view for SmartMate AI Agent."""

from __future__ import annotations

from datetime import date
import streamlit as st

from src.database import DatabaseManager
from src.ui.theme import (
    get_palette,
    render_kpi_card,
    render_page_header,
)

CATEGORIES = ["General", "Study", "Work", "Project", "Personal", "Health"]
PRIORITIES = ["High", "Medium", "Low"]
STATUSES = ["Pending", "In Progress", "Completed"]


def render_task_manager(db: DatabaseManager, theme_mode: str = "dark") -> None:
    palette = get_palette(theme_mode)
    stats = db.get_dashboard_stats()

    render_page_header(
        "Smart Task Manager",
        "Organize tasks with priorities, deadlines, and statuses—persisted automatically in SQLite.",
        badge_text="Task CRUD & Tracking",
    )

    # Compact metrics strip
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        render_kpi_card("📋", "Total Tasks", str(stats["total_tasks"]), "All tracked items", palette["primary"])
    with m2:
        render_kpi_card("⏳", "Pending", str(stats["pending_tasks"]), f"{stats['in_progress_tasks']} in progress", palette["warning"])
    with m3:
        render_kpi_card("✅", "Completed", str(stats["completed_tasks"]), f"{stats['task_completion_rate']}% completion", palette["success"])
    with m4:
        render_kpi_card("🔥", "Overdue", str(stats["overdue_tasks"]), "Past deadline", palette["danger"])

    st.markdown("<div style='height:0.85rem;'></div>", unsafe_allow_html=True)

    # Add New Task Form
    with st.expander("➕ Add New Task", expanded=(stats["total_tasks"] == 0)):
        with st.form("add_task_form", clear_on_submit=True):
            col_title, col_cat = st.columns([2.5, 1])
            with col_title:
                title = st.text_input("Task Title *", placeholder="e.g., Finish Machine Learning Lab 3")
            with col_cat:
                category = st.selectbox("Category", CATEGORIES, index=1)

            description = st.text_area(
                "Description (optional)",
                placeholder="Add notes, links, or deliverables...",
                height=80,
            )

            c_prio, c_status, c_has_dl, c_dl = st.columns([1, 1, 0.9, 1.1])
            with c_prio:
                priority = st.selectbox("Priority", PRIORITIES, index=1)
            with c_status:
                status = st.selectbox("Initial Status", STATUSES, index=0)
            with c_has_dl:
                has_deadline = st.checkbox("Set Deadline", value=True)
            with c_dl:
                deadline_val = st.date_input("Deadline Date", value=date.today())

            submitted = st.form_submit_button("Add Task", type="primary", use_container_width=True)
            if submitted:
                if not title.strip():
                    st.error("Please enter a task title.")
                else:
                    dl_str = deadline_val.isoformat() if has_deadline else None
                    db.add_task(
                        title=title,
                        description=description,
                        category=category,
                        priority=priority,
                        deadline=dl_str,
                        status=status,
                    )
                    st.toast(f"Task '{title.strip()}' added!", icon="✅")
                    st.rerun()

    # Filters Bar
    st.markdown("### Your Tasks")
    f_search, f_status, f_prio = st.columns([2.2, 1.2, 1.2])
    with f_search:
        search_text = st.text_input(
            "Search",
            placeholder="Search by title, description, or category...",
            label_visibility="collapsed",
        )
    with f_status:
        status_filter = st.selectbox(
            "Status Filter",
            ["All"] + STATUSES,
            label_visibility="collapsed",
        )
    with f_prio:
        priority_filter = st.selectbox(
            "Priority Filter",
            ["All"] + PRIORITIES,
            label_visibility="collapsed",
        )

    tasks = db.get_tasks(
        status_filter=status_filter,
        priority_filter=priority_filter,
        search=search_text,
    )

    if not tasks:
        st.info("No tasks match your current filters. Add a task above or adjust the filters.")
        return

    today_str = date.today().isoformat()
    editing_id = st.session_state.get("editing_task_id")

    for task in tasks:
        tid = task["id"]
        is_done = task["status"] == "Completed"
        dl = task.get("deadline") or ""
        is_overdue = bool(dl and dl < today_str and not is_done)

        if dl:
            if is_overdue:
                dl_text = f"⚠️ Overdue ({dl})"
            elif dl == today_str and not is_done:
                dl_text = f"📅 Due Today ({dl})"
            else:
                dl_text = f"📅 Due: {dl}"
        else:
            dl_text = "No deadline"

        title_md = f"~~**{task['title']}**~~" if is_done else f"**{task['title']}**"

        with st.container(border=True):
            card_col, act_col = st.columns([4.6, 1.9])
            with card_col:
                t_col, d_col = st.columns([3.2, 1.4])
                with t_col:
                    st.markdown(title_md)
                with d_col:
                    st.caption(dl_text)

                if task.get("description"):
                    st.caption(task["description"])

                st.write(
                    f"Priority: {task['priority']}  •  "
                    f"Status: {task['status']}  •  "
                    f"Category: {task['category']}"
                )

            with act_col:
                b1, b2, b3 = st.columns(3)
                with b1:
                    toggle_label = "↩️" if is_done else "✅"
                    toggle_help = "Reopen task" if is_done else "Mark completed"
                    if st.button(toggle_label, key=f"toggle_{tid}", help=toggle_help, use_container_width=True):
                        db.toggle_task_status(tid)
                        st.rerun()
                with b2:
                    if st.button("✏️", key=f"edit_btn_{tid}", help="Edit task", use_container_width=True):
                        st.session_state["editing_task_id"] = None if editing_id == tid else tid
                        st.rerun()
                with b3:
                    if st.button("🗑️", key=f"del_btn_{tid}", help="Delete task", use_container_width=True):
                        db.delete_task(tid)
                        if editing_id == tid:
                            st.session_state["editing_task_id"] = None
                        st.toast("Task deleted.", icon="🗑️")
                        st.rerun()

        # Inline edit form when this task is selected
        if editing_id == tid:
            with st.form(f"edit_task_form_{tid}"):
                st.markdown(f"**Editing Task #{tid}**")
                ec1, ec2 = st.columns([2.2, 1])
                with ec1:
                    new_title = st.text_input("Title", value=task["title"])
                with ec2:
                    cat_idx = CATEGORIES.index(task["category"]) if task["category"] in CATEGORIES else 0
                    new_cat = st.selectbox("Category", CATEGORIES, index=cat_idx)

                new_desc = st.text_area("Description", value=task["description"] or "", height=75)

                ec3, ec4, ec5, ec6 = st.columns([1, 1, 0.85, 1.15])
                with ec3:
                    new_prio = st.selectbox("Priority", PRIORITIES, index=PRIORITIES.index(task["priority"]))
                with ec4:
                    new_status = st.selectbox("Status", STATUSES, index=STATUSES.index(task["status"]))
                with ec5:
                    keep_dl = st.checkbox("Has Deadline", value=bool(dl))
                with ec6:
                    try:
                        parsed_dl = date.fromisoformat(dl) if dl else date.today()
                    except ValueError:
                        parsed_dl = date.today()
                    new_dl = st.date_input("Deadline", value=parsed_dl)

                save_col, cancel_col = st.columns(2)
                with save_col:
                    save_clicked = st.form_submit_button("Save Changes", type="primary", use_container_width=True)
                with cancel_col:
                    cancel_clicked = st.form_submit_button("Cancel", use_container_width=True)

                if save_clicked:
                    if not new_title.strip():
                        st.error("Title cannot be empty.")
                    else:
                        db.update_task(
                            tid,
                            title=new_title,
                            description=new_desc,
                            category=new_cat,
                            priority=new_prio,
                            deadline=new_dl.isoformat() if keep_dl else "",
                            status=new_status,
                        )
                        st.session_state["editing_task_id"] = None
                        st.toast("Task updated!", icon="✨")
                        st.rerun()
                elif cancel_clicked:
                    st.session_state["editing_task_id"] = None
                    st.rerun()
