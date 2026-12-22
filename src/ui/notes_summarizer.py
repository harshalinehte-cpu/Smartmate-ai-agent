"""Notes Summarizer view for SmartMate AI Agent."""

from __future__ import annotations

import html
import streamlit as st

from src.ai_service import AIServiceError, GeminiAIService
from src.database import DatabaseManager
from src.file_parser import FileParseError, extract_text_from_upload
from src.ui.theme import get_palette, render_api_warning_banner, render_page_header


def _build_markdown_export(filename: str, summary: str, key_points: list[str], study_tips: list[str]) -> str:
    lines = [
        f"# Summary: {filename}",
        "",
        "## Overview",
        summary,
        "",
        "## Key Points",
    ]
    lines.extend(f"- {pt}" for pt in key_points)
    if study_tips:
        lines.extend(["", "## Study Tips"])
        lines.extend(f"- {tip}" for tip in study_tips)
    return "\n".join(lines)


def render_notes_summarizer(
    db: DatabaseManager, ai: GeminiAIService, theme_mode: str = "dark"
) -> None:
    palette = get_palette(theme_mode)

    render_page_header(
        "Notes Summarizer",
        "Upload TXT or PDF study notes to generate concise summaries and extract key takeaways.",
        badge_text="TXT & PDF Support",
    )

    if not ai.is_configured():
        render_api_warning_banner()

    tab_upload, tab_history = st.tabs(["📄 Summarize Notes", "📚 Saved Summaries"])

    with tab_upload:
        uploaded = st.file_uploader(
            "Upload your notes (.txt or .pdf)",
            type=["txt", "pdf"],
            help="Maximum file size: 15 MB. PDFs must contain selectable text.",
        )

        parsed_doc = None
        if uploaded is not None:
            try:
                parsed_doc = extract_text_from_upload(uploaded)
                st.success(
                    f"Loaded **{parsed_doc.filename}** ({parsed_doc.file_type}) — "
                    f"{parsed_doc.word_count:,} words across {parsed_doc.page_count} page(s)."
                )
                with st.expander("Preview Extracted Text"):
                    preview_text = parsed_doc.text[:3500]
                    if len(parsed_doc.text) > 3500:
                        preview_text += "\n\n... [truncated preview]"
                    st.text(preview_text)
            except FileParseError as exc:
                st.error(str(exc))

        col_detail, col_btn = st.columns([1.4, 1.6])
        with col_detail:
            detail_level = st.selectbox(
                "Summary Detail Level",
                ["Brief", "Concise", "Detailed"],
                index=1,
            )
        with col_btn:
            st.markdown("<div style='height:1.75rem;'></div>", unsafe_allow_html=True)
            summarize_clicked = st.button(
                "✨ Generate Summary & Key Points",
                type="primary",
                disabled=(parsed_doc is None),
                use_container_width=True,
            )

        if summarize_clicked and parsed_doc is not None:
            with st.spinner("Analyzing your notes with Gemini..."):
                try:
                    result = ai.summarize_notes(
                        parsed_doc.text,
                        filename=parsed_doc.filename,
                        detail_level=detail_level,
                    )
                    db.save_note_summary(
                        filename=parsed_doc.filename,
                        file_type=parsed_doc.file_type,
                        source_preview=parsed_doc.text[:1000],
                        summary=result["summary"],
                        key_points=result["key_points"],
                        study_tips=result["study_tips"],
                        word_count=parsed_doc.word_count,
                    )
                    st.session_state["latest_summary_result"] = {
                        "filename": parsed_doc.filename,
                        "file_type": parsed_doc.file_type,
                        "word_count": parsed_doc.word_count,
                        "raw_text": parsed_doc.text,
                        **result,
                    }
                    # Also cache text so Quiz Generator can use it directly!
                    st.session_state["shared_notes_for_quiz"] = {
                        "filename": parsed_doc.filename,
                        "text": parsed_doc.text,
                    }
                    st.toast("Notes summarized and saved!", icon="📝")
                except AIServiceError as exc:
                    st.error(str(exc))

        latest = st.session_state.get("latest_summary_result")
        if latest:
            st.markdown("---")
            st.markdown(f"### Summary of `{latest['filename']}`")
            st.markdown(
                f"""
                <div class="sm-card" style="border-left:4px solid {palette['primary']};">
                    <h4 style="margin-top:0;">📌 Concise Summary</h4>
                    <p style="line-height:1.65;margin-bottom:0;">{html.escape(latest['summary'])}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            kp_col, tip_col = st.columns([1.4, 1])
            with kp_col:
                st.markdown("#### ⭐ Important Points")
                for idx, pt in enumerate(latest["key_points"], start=1):
                    st.markdown(f"**{idx}.** {pt}")
            with tip_col:
                if latest.get("study_tips"):
                    st.markdown("#### 💡 Revision Tips")
                    for tip in latest["study_tips"]:
                        st.markdown(f"- {tip}")

            # Export & quick-handoff actions
            act1, act2 = st.columns(2)
            with act1:
                md_export = _build_markdown_export(
                    latest["filename"],
                    latest["summary"],
                    latest["key_points"],
                    latest.get("study_tips", []),
                )
                st.download_button(
                    "📥 Download Summary (.md)",
                    data=md_export.encode("utf-8"),
                    file_name=f"{latest['filename']}_summary.md",
                    mime="text/markdown",
                    use_container_width=True,
                )
            with act2:
                if st.button(
                    "🧠 Create Quiz from These Notes",
                    use_container_width=True,
                ):
                    st.session_state["prefer_shared_notes"] = True
                    st.session_state["nav_target"] = "🧠 Quiz Generator"
                    st.rerun()

    with tab_history:
        saved = db.get_note_summaries()
        if not saved:
            st.info("No saved note summaries yet. Upload a TXT or PDF file to get started.")
        else:
            for item in saved:
                with st.expander(
                    f"📄 {item['filename']} ({item['file_type']} • {item['word_count']:,} words) — {item['created_at'][:10]}"
                ):
                    st.markdown("**Summary**")
                    st.write(item["summary"])
                    st.markdown("**Key Points**")
                    for pt in item["key_points"]:
                        st.markdown(f"- {pt}")
                    if item.get("study_tips"):
                        st.markdown("**Study Tips**")
                        for tip in item["study_tips"]:
                            st.markdown(f"- {tip}")

                    c_dl, c_del = st.columns([1.5, 1])
                    with c_dl:
                        md_content = _build_markdown_export(
                            item["filename"],
                            item["summary"],
                            item["key_points"],
                            item.get("study_tips", []),
                        )
                        st.download_button(
                            "📥 Export Markdown",
                            data=md_content.encode("utf-8"),
                            file_name=f"{item['filename']}_summary.md",
                            mime="text/markdown",
                            key=f"dl_sum_{item['id']}",
                        )
                    with c_del:
                        if st.button("🗑️ Delete", key=f"del_sum_{item['id']}"):
                            db.delete_note_summary(item["id"])
                            st.toast("Summary deleted.", icon="🗑️")
                            st.rerun()
