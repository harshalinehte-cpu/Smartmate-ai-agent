"""Unit tests for GeminiAIService (dynamic model discovery, mocking & error handling)."""

from __future__ import annotations

from datetime import date, timedelta
import json
from pathlib import Path
import re
from types import SimpleNamespace
import pytest

from src.ai_service import AIServiceError, GeminiAIService, _extract_json


class _FakeModels:
    def __init__(
        self,
        response_text: str | None = None,
        exc: Exception | None = None,
        listed_models: list[SimpleNamespace] | None = None,
    ) -> None:
        self._response_text = response_text
        self._exc = exc
        self._listed_models = listed_models or []
        self.last_call = None

    def generate_content(self, **kwargs):
        self.last_call = kwargs
        if self._exc:
            raise self._exc
        return SimpleNamespace(text=self._response_text)

    def list(self):
        if self._exc:
            raise self._exc
        return self._listed_models


class _FakeClient:
    def __init__(
        self,
        response_text: str | None = None,
        exc: Exception | None = None,
        listed_models: list[SimpleNamespace] | None = None,
    ) -> None:
        self.models = _FakeModels(
            response_text=response_text, exc=exc, listed_models=listed_models
        )


def test_no_hardcoded_gemini_model_names_in_source() -> None:
    """Verify app.py and src/ contain zero hard-coded Gemini model IDs."""
    root = Path(__file__).resolve().parent.parent
    files_to_check = [root / "app.py"] + list((root / "src").rglob("*.py"))
    pattern = re.compile(r"gemini-\d+(?:\.\d+)?-[a-z0-9-]+", re.IGNORECASE)
    for py_file in files_to_check:
        text = py_file.read_text(encoding="utf-8")
        assert not pattern.search(text), f"Hard-coded model name found in {py_file}"


def test_missing_api_key_and_missing_model_raise_friendly_errors(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)

    svc_no_model = GeminiAIService(api_key="", model_name="")
    assert not svc_no_model.is_configured()
    with pytest.raises(AIServiceError, match="No Gemini model is currently selected"):
        svc_no_model.chat("Hello")

    svc_no_key = GeminiAIService(api_key="", model_name="custom-configured-model")
    with pytest.raises(AIServiceError, match="GEMINI_API_KEY"):
        svc_no_key.chat("Hello")


def test_list_available_models_filters_free_tier_generate_content() -> None:
    fake_models = [
        SimpleNamespace(name="models/gemma-9-it", supported_actions=["generateContent"]),
        SimpleNamespace(name="models/gemini-9-pro", supported_actions=["generateContent"]),
        SimpleNamespace(name="models/gemini-9-ultra", supported_actions=["generateContent"]),
        SimpleNamespace(name="models/gemini-omni-flash", supported_actions=["generateContent"]),
        SimpleNamespace(name="models/embed-only", supported_actions=["embedContent"]),
        SimpleNamespace(name="models/vision-image-gen", supported_actions=["generateContent"]),
        SimpleNamespace(name="models/deep-research-v1", supported_actions=["generateContent"]),
        SimpleNamespace(
            name="models/gemini-9-flash",
            supported_generation_methods=["generateContent", "countTokens"],
        ),
        SimpleNamespace(
            name="models/gemini-9-flash-lite",
            supported_actions=["generateContent"],
        ),
    ]
    svc = GeminiAIService(client=_FakeClient(listed_models=fake_models))
    discovered = svc.list_available_models(free_tier_only=True)
    # Paid / specialized / non-generateContent models must be excluded
    for excluded in (
        "gemini-9-pro",
        "gemini-9-ultra",
        "gemini-omni-flash",
        "embed-only",
        "vision-image-gen",
        "deep-research-v1",
    ):
        assert excluded not in discovered
    # Free-tier models included and ranked flash-lite -> flash -> gemma
    assert discovered == ["gemini-9-flash-lite", "gemini-9-flash", "gemma-9-it"]


def test_discover_and_select_model_skips_unavailable_candidates() -> None:
    class _SelectiveModels:
        def list(self):
            return [
                SimpleNamespace(name="models/gemini-1-flash", supported_actions=["generateContent"]),
                SimpleNamespace(name="models/gemini-2-flash", supported_actions=["generateContent"]),
            ]

        def generate_content(self, **kwargs):
            if kwargs["model"] == "gemini-2-flash":
                raise RuntimeError("404 NOT_FOUND")
            return SimpleNamespace(text="OK")

    svc = GeminiAIService(client=SimpleNamespace(models=_SelectiveModels()))
    res = svc.discover_and_select_model(current_model="gemini-2-flash", verify_live=True)
    assert res["verified"] is True
    assert res["selected_model"] == "gemini-1-flash"
    assert set(res["models"]) == {"gemini-1-flash", "gemini-2-flash"}


def test_chat_maintains_history() -> None:
    client = _FakeClient(response_text="Start with your highest priority task for 25 minutes.")
    svc = GeminiAIService(model_name="configured-model", client=client)
    reply = svc.chat(
        "What should I do next?",
        history=[
            {"role": "user", "content": "I feel overwhelmed."},
            {"role": "assistant", "content": "Let's break it into small steps."},
        ],
        productivity_context="Tasks: 1 completed, 3 open.",
    )
    assert "25 minutes" in reply
    assert client.models.last_call["model"] == "configured-model"
    assert "I feel overwhelmed." in client.models.last_call["contents"]


def test_generate_and_adjust_study_plan() -> None:
    today = date.today().isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    payload = {
        "plan_summary": "Focus on fundamentals first, then timed practice.",
        "sessions": [
            {
                "day_number": 1,
                "session_date": today,
                "subject": "Python",
                "topic": "Generators & Decorators",
                "duration_hours": 2.0,
                "notes": "Code 3 mini examples.",
            },
            {
                "day_number": 2,
                "session_date": tomorrow,
                "subject": "SQL",
                "topic": "Window Functions",
                "duration_hours": 2.0,
                "notes": "Practice RANK and ROW_NUMBER.",
            },
        ],
    }
    client = _FakeClient(response_text=f"```json\n{json.dumps(payload)}\n```")
    svc = GeminiAIService(model_name="configured-model", client=client)

    plan = svc.generate_study_plan(["Python", "SQL"], 2.0, today, tomorrow)
    assert len(plan["sessions"]) == 2
    assert plan["sessions"][0]["subject"] == "Python"

    adjusted = svc.adjust_study_plan(
        "Sprint",
        ["Python", "SQL"],
        2.0,
        tomorrow,
        current_sessions=[
            {
                "subject": "Python",
                "topic": "Generators & Decorators",
                "duration_hours": 2.0,
                "status": "Completed",
            },
            {
                "subject": "SQL",
                "topic": "Window Functions",
                "duration_hours": 2.0,
                "status": "Delayed",
            },
        ],
    )
    assert len(adjusted["sessions"]) == 2


def test_summarize_notes_and_generate_quiz() -> None:
    sum_payload = {
        "summary": "Photosynthesis converts sunlight into chemical energy.",
        "key_points": ["Occurs in chloroplasts", "Produces glucose and oxygen"],
        "study_tips": ["Memorize the light-dependent vs Calvin cycle steps"],
    }
    svc_sum = GeminiAIService(
        model_name="configured-model",
        client=_FakeClient(response_text=json.dumps(sum_payload)),
    )
    res = svc_sum.summarize_notes("Plants use sunlight to produce food...", filename="bio.txt")
    assert "Photosynthesis" in res["summary"]
    assert len(res["key_points"]) == 2

    quiz_payload = {
        "questions": [
            {
                "question": "Where does photosynthesis occur?",
                "options": ["Mitochondria", "Chloroplast", "Nucleus", "Ribosome"],
                "correct_index": 1,
                "explanation": "Chloroplasts contain chlorophyll.",
            }
        ]
    }
    svc_quiz = GeminiAIService(
        model_name="configured-model",
        client=_FakeClient(response_text=json.dumps(quiz_payload)),
    )
    qs = svc_quiz.generate_quiz("Photosynthesis", num_questions=5, difficulty="Easy")
    assert len(qs) == 1
    assert qs[0]["correct_index"] == 1
    assert len(qs[0]["options"]) == 4


def test_api_error_translation_and_model_not_available() -> None:
    svc_404 = GeminiAIService(
        model_name="unavailable-model-x",
        client=_FakeClient(exc=RuntimeError("404 NOT_FOUND: models/unavailable-model-x is not found")),
    )
    with pytest.raises(AIServiceError, match="Model not available: 'unavailable-model-x'"):
        svc_404.chat("Hi")

    svc_429 = GeminiAIService(
        model_name="configured-model",
        client=_FakeClient(exc=RuntimeError("429 RESOURCE_EXHAUSTED")),
    )
    with pytest.raises(AIServiceError, match="quota"):
        svc_429.chat("Hi")

    svc_401 = GeminiAIService(
        model_name="configured-model",
        client=_FakeClient(exc=RuntimeError("401 API key invalid")),
    )
    with pytest.raises(AIServiceError, match="existing Gemini API key"):
        svc_401.chat("Hi")

    assert _extract_json('Here you go:\n```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(AIServiceError):
        _extract_json("not valid json at all")
