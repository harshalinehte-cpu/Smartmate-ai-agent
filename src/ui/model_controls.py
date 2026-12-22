"""Dynamic Gemini model discovery and configurable selector UI."""

from __future__ import annotations

import streamlit as st

from src.ai_service import AIServiceError, GeminiAIService
from src.config import get_configured_models, get_model_name
from src.database import DatabaseManager

CUSTOM_OPTION = "✏️ Custom model name..."


def _merge_model_lists(*lists: list[str]) -> list[str]:
    merged: list[str] = []
    for lst in lists:
        for item in lst:
            cleaned = str(item).strip()
            if cleaned and cleaned not in merged:
                merged.append(cleaned)
    return merged


def ensure_models_loaded(
    db: DatabaseManager,
    ai_service: GeminiAIService,
    *,
    force_refresh: bool = False,
) -> list[str]:
    """Fetch generateContent models via models.list() and auto-select a working model."""
    if "gemini_model" not in st.session_state:
        saved_model = db.get_setting("gemini_model", "").strip()
        st.session_state["gemini_model"] = saved_model or get_model_name()

    already_loaded = st.session_state.get("models_discovered_once", False)
    if (not already_loaded or force_refresh) and ai_service.is_configured():
        current_before = str(st.session_state.get("gemini_model", "")).strip()
        try:
            result = ai_service.discover_and_select_model(
                current_model=current_before,
                verify_live=True,
            )
            discovered = result["models"]
            selected = result["selected_model"]
            verified = bool(result["verified"])

            st.session_state["discovered_models"] = discovered
            st.session_state["model_verified"] = verified
            st.session_state["model_discovery_error"] = ""

            # Always switch to the verified supported model if none was set,
            # if the previous model wasn't valid, or on explicit refresh.
            if selected and (
                force_refresh
                or not current_before
                or current_before not in discovered
                or verified
            ):
                st.session_state["gemini_model"] = selected
                st.session_state["model_custom_mode"] = False
                db.set_setting("gemini_model", selected)
        except AIServiceError as exc:
            st.session_state.setdefault("discovered_models", [])
            st.session_state["model_verified"] = False
            st.session_state["model_discovery_error"] = str(exc)
        st.session_state["models_discovered_once"] = True

    env_models = get_configured_models()
    discovered_models = list(st.session_state.get("discovered_models", []))
    current_model = str(st.session_state.get("gemini_model", "")).strip()

    all_models = _merge_model_lists(
        discovered_models,
        env_models,
        [current_model] if current_model else [],
    )

    if not current_model and all_models:
        st.session_state["gemini_model"] = all_models[0]
        db.set_setting("gemini_model", all_models[0])

    return all_models


def _on_select_model(select_key: str, db: DatabaseManager) -> None:
    chosen = str(st.session_state.get(select_key, "")).strip()
    if chosen and chosen != CUSTOM_OPTION:
        st.session_state["gemini_model"] = chosen
        st.session_state["model_custom_mode"] = False
        db.set_setting("gemini_model", chosen)
    elif chosen == CUSTOM_OPTION:
        st.session_state["model_custom_mode"] = True


def _on_custom_model_change(custom_key: str, db: DatabaseManager) -> None:
    typed = str(st.session_state.get(custom_key, "")).strip()
    st.session_state["gemini_model"] = typed
    db.set_setting("gemini_model", typed)


def render_model_selector(
    db: DatabaseManager,
    ai_service: GeminiAIService,
    *,
    key_prefix: str,
    compact: bool = False,
) -> str:
    """Render a configurable Gemini model selector populated from models.list()."""
    models = ensure_models_loaded(db, ai_service, force_refresh=False)
    current_model = str(st.session_state.get("gemini_model", "")).strip()
    discovery_error = st.session_state.get("model_discovery_error", "")
    custom_mode = bool(st.session_state.get("model_custom_mode", False))
    verified = bool(st.session_state.get("model_verified", False))
    discovered_count = len(st.session_state.get("discovered_models", []))

    options = list(models) + [CUSTOM_OPTION]
    select_key = f"{key_prefix}_model_select"
    custom_key = f"{key_prefix}_custom_model_input"

    if custom_mode or not current_model or current_model not in models:
        st.session_state[select_key] = CUSTOM_OPTION
    else:
        st.session_state[select_key] = current_model

    if compact:
        selected = st.selectbox(
            "Gemini Model",
            options=options,
            key=select_key,
            on_change=_on_select_model,
            args=(select_key, db),
            label_visibility="collapsed",
        )
        if st.button(
            "🔄 Refresh Models",
            key=f"{key_prefix}_refresh_models",
            use_container_width=True,
            disabled=not ai_service.is_configured(),
        ):
            st.session_state["model_custom_mode"] = False
            with st.spinner("Fetching available Gemini models..."):
                ensure_models_loaded(db, ai_service, force_refresh=True)
            st.toast(
                f"Connected to {st.session_state.get('gemini_model', 'model')}!",
                icon="✅",
            )
            st.rerun()
    else:
        col_sel, col_ref = st.columns([3, 1.15])
        with col_sel:
            selected = st.selectbox(
                "Active Free-Tier Gemini Model (fetched via Gemini models.list)",
                options=options,
                key=select_key,
                on_change=_on_select_model,
                args=(select_key, db),
            )
        with col_ref:
            st.markdown("<div style='height:1.75rem;'></div>", unsafe_allow_html=True)
            if st.button(
                "🔄 Refresh Models",
                key=f"{key_prefix}_refresh_models",
                use_container_width=True,
                disabled=not ai_service.is_configured(),
            ):
                st.session_state["model_custom_mode"] = False
                with st.spinner("Fetching available Gemini models..."):
                    ensure_models_loaded(db, ai_service, force_refresh=True)
                st.toast(
                    f"Connected to {st.session_state.get('gemini_model', 'model')}!",
                    icon="✅",
                )
                st.rerun()

    if selected == CUSTOM_OPTION:
        st.session_state[custom_key] = current_model
        st.text_input(
            "Enter Gemini Model ID",
            placeholder="Type a Gemini model ID enabled on your API key",
            key=custom_key,
            on_change=_on_custom_model_change,
            args=(custom_key, db),
        )

    active_model = str(st.session_state.get("gemini_model", "")).strip()

    if discovery_error:
        st.caption(f"⚠️ Model discovery note: {discovery_error}")
    elif active_model and verified:
        st.caption(f"🟢 Free Tier Connected: `{active_model}` ({discovered_count} free-tier models)")
    elif active_model and discovered_count:
        st.caption(f"🔵 Free Tier Selected: `{active_model}` ({discovered_count} free-tier models)")
    elif not active_model:
        st.caption("Click Refresh Models to fetch Free Tier models for your API key.")

    return active_model
