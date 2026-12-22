"""Dark/Light theme engine and reusable UI components for SmartMate AI Agent."""

from __future__ import annotations

import html
import streamlit as st

PALETTES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#0B1120",
        "bg_secondary": "#111827",
        "card": "#162033",
        "card_hover": "#1E293B",
        "border": "#26334D",
        "text": "#F1F5F9",
        "text_muted": "#94A3B8",
        "primary": "#6366F1",
        "primary_hover": "#818CF8",
        "accent": "#22D3EE",
        "success": "#10B981",
        "warning": "#F59E0B",
        "danger": "#EF4444",
        "input_bg": "#0F172A",
        "plotly_template": "plotly_dark",
        "shadow": "0 8px 24px rgba(0, 0, 0, 0.35)",
    },
    "light": {
        "bg": "#F8FAFC",
        "bg_secondary": "#FFFFFF",
        "card": "#FFFFFF",
        "card_hover": "#F1F5F9",
        "border": "#E2E8F0",
        "text": "#0F172A",
        "text_muted": "#475569",
        "primary": "#4F46E5",
        "primary_hover": "#4338CA",
        "accent": "#0891B2",
        "success": "#059669",
        "warning": "#D97706",
        "danger": "#DC2626",
        "input_bg": "#FFFFFF",
        "plotly_template": "plotly_white",
        "shadow": "0 6px 20px rgba(15, 23, 42, 0.06)",
    },
}


def get_palette(mode: str = "dark") -> dict[str, str]:
    return PALETTES["light"] if mode == "light" else PALETTES["dark"]


def apply_theme(mode: str = "dark") -> dict[str, str]:
    """Inject modern responsive CSS for dark or light mode."""
    p = get_palette(mode)
    st.markdown(
        f"""
        <style>
        /* Main canvas & typography */
        .stApp {{
            background-color: {p['bg']};
            color: {p['text']};
        }}
        .block-container {{
            padding-top: 1.5rem;
            padding-bottom: 2.5rem;
            max-width: 1280px;
        }}
        h1, h2, h3, h4, h5, h6, p, span, label, li, div {{
            color: {p['text']};
        }}
        .stCaption, small {{
            color: {p['text_muted']} !important;
        }}

        /* Sidebar styling */
        section[data-testid="stSidebar"] {{
            background-color: {p['bg_secondary']};
            border-right: 1px solid {p['border']};
        }}
        section[data-testid="stSidebar"] .stRadio > div {{
            gap: 0.35rem;
        }}
        section[data-testid="stSidebar"] .stRadio label {{
            padding: 0.55rem 0.8rem;
            border-radius: 10px;
            border: 1px solid transparent;
            transition: all 0.18s ease;
        }}
        section[data-testid="stSidebar"] .stRadio label:hover {{
            background-color: {p['card_hover']};
            border-color: {p['border']};
        }}

        /* Header bar transparency */
        header[data-testid="stHeader"] {{
            background-color: transparent;
        }}

        /* Inputs & selects */
        .stTextInput input,
        .stTextArea textarea,
        .stNumberInput input,
        .stDateInput input,
        .stSelectbox div[data-baseweb="select"] > div {{
            background-color: {p['input_bg']} !important;
            color: {p['text']} !important;
            border: 1px solid {p['border']} !important;
            border-radius: 10px !important;
        }}

        /* Buttons */
        .stButton > button,
        .stDownloadButton > button {{
            border-radius: 10px;
            border: 1px solid {p['border']};
            background-color: {p['card']};
            color: {p['text']};
            font-weight: 600;
            transition: all 0.18s ease;
        }}
        .stButton > button:hover,
        .stDownloadButton > button:hover {{
            border-color: {p['primary']};
            background-color: {p['card_hover']};
        }}
        .stButton > button[kind="primary"] {{
            background: linear-gradient(135deg, {p['primary']}, {p['accent']});
            color: #FFFFFF !important;
            border: none;
        }}
        .stButton > button[kind="primary"] * {{
            color: #FFFFFF !important;
        }}
        .stButton > button[kind="primary"]:hover {{
            opacity: 0.93;
            transform: translateY(-1px);
        }}

        /* Tabs & Expanders */
        .stTabs [data-baseweb="tab-list"] {{
            gap: 0.5rem;
            border-bottom: 1px solid {p['border']};
        }}
        .stTabs [data-baseweb="tab"] {{
            border-radius: 10px 10px 0 0;
            padding: 0.5rem 1rem;
            color: {p['text_muted']};
        }}
        .stTabs [aria-selected="true"] {{
            background-color: {p['card']};
            color: {p['primary']} !important;
            border-bottom: 2px solid {p['primary']};
        }}
        div[data-testid="stExpander"] {{
            background-color: {p['card']};
            border: 1px solid {p['border']};
            border-radius: 14px;
            overflow: hidden;
        }}
        div[data-testid="stFileUploader"] section {{
            background-color: {p['card']};
            border: 1.5px dashed {p['border']};
            border-radius: 14px;
        }}

        /* Chat messages */
        div[data-testid="stChatMessage"] {{
            background-color: {p['card']};
            border: 1px solid {p['border']};
            border-radius: 14px;
            padding: 0.9rem 1.1rem;
            margin-bottom: 0.65rem;
        }}

        /* Custom SmartMate cards */
        .sm-hero {{
            background: linear-gradient(135deg, {p['card']} 0%, {p['bg_secondary']} 100%);
            border: 1px solid {p['border']};
            border-left: 4px solid {p['primary']};
            border-radius: 16px;
            padding: 1.25rem 1.5rem;
            margin-bottom: 1.25rem;
            box-shadow: {p['shadow']};
        }}
        .sm-hero-title {{
            font-size: 1.6rem;
            font-weight: 800;
            margin: 0;
            letter-spacing: -0.02em;
            color: {p['text']};
        }}
        .sm-hero-sub {{
            font-size: 0.95rem;
            margin: 0.35rem 0 0 0;
            color: {p['text_muted']};
        }}
        .sm-kpi {{
            background-color: {p['card']};
            border: 1px solid {p['border']};
            border-radius: 16px;
            padding: 1.1rem 1.2rem;
            box-shadow: {p['shadow']};
            height: 100%;
            transition: transform 0.16s ease, border-color 0.16s ease;
        }}
        .sm-kpi:hover {{
            transform: translateY(-2px);
            border-color: {p['primary']};
        }}
        .sm-kpi-header {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 0.45rem;
        }}
        .sm-kpi-label {{
            font-size: 0.82rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: {p['text_muted']};
        }}
        .sm-kpi-icon {{
            width: 34px;
            height: 34px;
            border-radius: 10px;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            font-size: 1.05rem;
        }}
        .sm-kpi-value {{
            font-size: 1.75rem;
            font-weight: 800;
            line-height: 1.15;
            color: {p['text']};
        }}
        .sm-kpi-sub {{
            font-size: 0.82rem;
            margin-top: 0.35rem;
            color: {p['text_muted']};
        }}
        .sm-card {{
            background-color: {p['card']};
            border: 1px solid {p['border']};
            border-radius: 14px;
            padding: 1rem 1.15rem;
            margin-bottom: 0.75rem;
            box-shadow: {p['shadow']};
        }}
        .sm-badge {{
            display: inline-block;
            padding: 0.18rem 0.6rem;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 700;
            letter-spacing: 0.02em;
            margin-right: 0.35rem;
        }}
        .sm-brand {{
            display: flex;
            align-items: center;
            gap: 0.7rem;
            padding: 0.35rem 0.25rem 0.9rem 0.25rem;
            border-bottom: 1px solid {p['border']};
            margin-bottom: 0.9rem;
        }}
        .sm-brand-logo {{
            width: 40px;
            height: 40px;
            border-radius: 12px;
            background: linear-gradient(135deg, {p['primary']}, {p['accent']});
            color: #FFFFFF !important;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.25rem;
            font-weight: 800;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
    return p


def render_page_header(title: str, subtitle: str, badge_text: str = "") -> None:
    safe_title = html.escape(title)
    safe_sub = html.escape(subtitle)
    badge_html = ""
    if badge_text:
        safe_badge = html.escape(badge_text)
        badge_html = (
            f'<span class="sm-badge" style="background:rgba(99,102,241,0.18);'
            f'color:#818CF8;margin-bottom:0.45rem;">{safe_badge}</span>'
        )
    st.markdown(
        f"""
        <div class="sm-hero">
            {badge_html}
            <div class="sm-hero-title">{safe_title}</div>
            <div class="sm-hero-sub">{safe_sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(
    icon: str,
    label: str,
    value: str,
    subtext: str = "",
    accent: str = "#6366F1",
) -> None:
    safe_label = html.escape(label)
    safe_value = html.escape(value)
    safe_sub = html.escape(subtext)
    st.markdown(
        f"""
        <div class="sm-kpi" style="border-top: 3px solid {accent};">
            <div class="sm-kpi-header">
                <span class="sm-kpi-label">{safe_label}</span>
                <span class="sm-kpi-icon" style="background:{accent}22;color:{accent};">{icon}</span>
            </div>
            <div class="sm-kpi-value">{safe_value}</div>
            <div class="sm-kpi-sub">{safe_sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def priority_badge_html(priority: str) -> str:
    colors = {
        "High": ("#EF4444", "rgba(239,68,68,0.16)"),
        "Medium": ("#F59E0B", "rgba(245,158,11,0.16)"),
        "Low": ("#10B981", "rgba(16,185,129,0.16)"),
    }
    fg, bg = colors.get(priority, ("#94A3B8", "rgba(148,163,184,0.16)"))
    return f'<span class="sm-badge" style="color:{fg};background:{bg};">{html.escape(priority)} Priority</span>'


def status_badge_html(status: str) -> str:
    colors = {
        "Completed": ("#10B981", "rgba(16,185,129,0.16)"),
        "In Progress": ("#38BDF8", "rgba(56,189,248,0.16)"),
        "Pending": ("#A78BFA", "rgba(167,139,250,0.16)"),
        "Delayed": ("#EF4444", "rgba(239,68,68,0.16)"),
    }
    fg, bg = colors.get(status, ("#94A3B8", "rgba(148,163,184,0.16)"))
    return f'<span class="sm-badge" style="color:{fg};background:{bg};">{html.escape(status)}</span>'


def render_api_warning_banner() -> None:
    st.warning(
        "**Gemini API key not detected.** AI features (Chat, Study Plan Generation, "
        "Notes Summarizer, and Quiz Generator) require `GEMINI_API_KEY`. "
        "Copy `.env.example` to `.env`, add your key from Google AI Studio, and restart the app "
        "(or set `GEMINI_API_KEY` as an environment variable)."
    )
