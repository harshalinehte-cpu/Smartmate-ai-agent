"""Google Gemini API service layer for SmartMate AI Agent."""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from typing import Any

from src.config import MAX_PROMPT_CHARS, get_api_key, get_model_name


class AIServiceError(Exception):
    """User-friendly error raised when a Gemini API call fails."""


class GeminiAIService:
    """Wrapper around Google Gemini API with dynamic model discovery and error handling."""

    def __init__(
        self,
        api_key: str | None = None,
        model_name: str | None = None,
        client: Any | None = None,
    ) -> None:
        self.api_key = get_api_key(api_key)
        self.model_name = get_model_name(model_name)
        self._client = client

    def is_configured(self) -> bool:
        return bool(self._client or self.api_key)

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client

        if not self.api_key:
            raise AIServiceError(
                "Gemini API key is not configured. Set the GEMINI_API_KEY environment "
                "variable (or add it to your .env file) to enable AI features."
            )

        try:
            from google import genai
        except ImportError as exc:
            raise AIServiceError(
                "The 'google-genai' package is not installed. Run: pip install google-genai"
            ) from exc

        self._client = genai.Client(api_key=self.api_key)
        return self._client

    def list_available_models(self, *, free_tier_only: bool = True) -> list[str]:
        """Query Gemini models.list() and return Free Tier models supporting generateContent."""
        client = self._get_client()
        try:
            raw_models = client.models.list()
            all_supported: list[str] = []
            for model in raw_models:
                raw_name = str(getattr(model, "name", "") or "").strip()
                if not raw_name:
                    continue

                # Strictly filter to models that support generateContent.
                actions = (
                    getattr(model, "supported_actions", None)
                    or getattr(model, "supported_generation_methods", None)
                )
                if actions is not None:
                    action_list = [str(a).lower() for a in actions]
                    if not any("generatecontent" in a for a in action_list):
                        continue

                clean_name = raw_name.removeprefix("models/").strip()
                if clean_name and clean_name not in all_supported:
                    all_supported.append(clean_name)

            if free_tier_only:
                free_models = [
                    m for m in all_supported if is_free_tier_text_model(m)
                ]
                candidates = free_models or [
                    m for m in all_supported if not _is_paid_or_specialized_model(m)
                ]
            else:
                candidates = all_supported

            return sorted(candidates, key=_model_rank_key)
        except AIServiceError:
            raise
        except Exception as exc:
            raise AIServiceError(_format_api_error(exc, model_name=self.model_name)) from exc

    def _get_probe_client(self) -> Any:
        """Return a fast single-attempt Gemini client for probing model availability."""
        if self._client is not None:
            return self._client
        if not self.api_key:
            return self._get_client()
        try:
            from google import genai
            from google.genai import types

            return genai.Client(
                api_key=self.api_key,
                http_options=types.HttpOptions(
                    timeout=15000,
                    retry_options=types.HttpRetryOptions(attempts=1),
                ),
            )
        except Exception:
            return self._get_client()

    def probe_model(self, model_name: str) -> bool:
        """Verify quickly that a discovered model is currently callable with generateContent."""
        if not model_name or not model_name.strip():
            return False
        client = self._get_probe_client()
        try:
            response = client.models.generate_content(
                model=model_name.strip(),
                contents="Reply with OK",
            )
            return bool(getattr(response, "text", None) and str(response.text).strip())
        except Exception:
            return False

    def discover_and_select_model(
        self,
        current_model: str = "",
        *,
        verify_live: bool = True,
        max_probes: int = 8,
    ) -> dict[str, Any]:
        """Fetch Free Tier generateContent models and auto-select a working model."""
        models = self.list_available_models(free_tier_only=True)
        if not models:
            raise AIServiceError(
                "No Free Tier models supporting generateContent were found for your Gemini API key."
            )

        ordered_candidates = list(models)
        clean_current = (current_model or "").strip()
        if clean_current and clean_current in ordered_candidates:
            ordered_candidates.remove(clean_current)
            ordered_candidates.insert(0, clean_current)

        if not verify_live:
            return {
                "models": models,
                "selected_model": ordered_candidates[0],
                "verified": False,
            }

        for candidate in ordered_candidates[:max_probes]:
            if self.probe_model(candidate):
                return {
                    "models": models,
                    "selected_model": candidate,
                    "verified": True,
                }

        return {
            "models": models,
            "selected_model": ordered_candidates[0],
            "verified": False,
        }

    def _generate_text(
        self,
        contents: Any,
        *,
        system_instruction: str | None = None,
        temperature: float = 0.6,
        expect_json: bool = False,
    ) -> str:
        if not self.model_name or not self.model_name.strip():
            raise AIServiceError(
                "No Gemini model is currently selected. Please choose an available model "
                "from the Model Selector, click 'Refresh Models', or set GEMINI_MODEL in your .env file."
            )

        client = self._get_client()

        config_kwargs: dict[str, Any] = {"temperature": temperature}
        if system_instruction:
            config_kwargs["system_instruction"] = system_instruction
        if expect_json:
            config_kwargs["response_mime_type"] = "application/json"

        try:
            try:
                from google.genai import types

                config_obj: Any = types.GenerateContentConfig(**config_kwargs)
            except ImportError:
                config_obj = config_kwargs

            response = client.models.generate_content(
                model=self.model_name,
                contents=contents,
                config=config_obj,
            )
            text = getattr(response, "text", None)
            if not text or not str(text).strip():
                raise AIServiceError(
                    "Gemini returned an empty response. Please try rephrasing your request."
                )
            return str(text).strip()
        except AIServiceError:
            raise
        except Exception as exc:
            raise AIServiceError(_format_api_error(exc, model_name=self.model_name)) from exc

    # ------------------------------------------------------------------
    # 1. AI Chat Assistant
    # ------------------------------------------------------------------
    def chat(
        self,
        user_message: str,
        history: list[dict[str, Any]] | None = None,
        productivity_context: str | None = None,
    ) -> str:
        if not user_message or not user_message.strip():
            raise AIServiceError("Please enter a question or message.")

        system_prompt = (
            "You are SmartMate, a friendly, concise, and helpful personal productivity "
            "and study assistant. Give clear, simple, well-structured answers that are "
            "easy to understand. Use bullet points or short examples when helpful."
        )
        if productivity_context:
            system_prompt += f"\n\nCurrent user workspace snapshot:\n{productivity_context}"

        recent_history = (history or [])[-10:]
        conversation_lines: list[str] = []
        for msg in recent_history:
            role_label = "User" if msg.get("role") == "user" else "SmartMate"
            conversation_lines.append(f"{role_label}: {msg.get('content', '')}")
        conversation_lines.append(f"User: {user_message.strip()}")
        conversation_lines.append("SmartMate:")

        prompt = "\n\n".join(conversation_lines)
        return self._generate_text(
            prompt, system_instruction=system_prompt, temperature=0.7
        )

    # ------------------------------------------------------------------
    # 3. AI Study Planner
    # ------------------------------------------------------------------
    def generate_study_plan(
        self,
        subjects: list[str],
        daily_hours: float,
        start_date: str,
        deadline: str,
        goal_notes: str = "",
    ) -> dict[str, Any]:
        clean_subjects = [s.strip() for s in subjects if s.strip()]
        if not clean_subjects:
            raise AIServiceError("Please provide at least one subject for the study plan.")

        start_dt = date.fromisoformat(start_date)
        end_dt = date.fromisoformat(deadline)
        total_days = max(1, (end_dt - start_dt).days + 1)
        planned_days = min(total_days, 21)

        prompt = f"""
Create a realistic, personalized daily study plan as a JSON object.

Student details:
- Subjects: {", ".join(clean_subjects)}
- Available study hours per day: {daily_hours}
- Start date: {start_dt.isoformat()}
- Target deadline: {end_dt.isoformat()}
- Days to schedule (cap at {planned_days} days starting from {start_dt.isoformat()}): {planned_days}
- Extra goals or constraints: {goal_notes or "Balance fundamentals, active recall, and revision."}

Return strictly valid JSON with this exact schema:
{{
  "plan_summary": "A concise 2-3 sentence overview of the study strategy.",
  "sessions": [
    {{
      "day_number": 1,
      "session_date": "YYYY-MM-DD",
      "subject": "Subject name",
      "topic": "Specific actionable topic or milestone",
      "duration_hours": 1.5,
      "notes": "Short practical tip or deliverable for this session"
    }}
  ]
}}

Rules:
- Keep each day's total duration_hours close to {daily_hours} hours.
- Use sequential ISO dates starting at {start_dt.isoformat()} and not exceeding {end_dt.isoformat()}.
- Include review/practice sessions near the deadline.
- Every subject in the list must be covered.
"""
        raw = self._generate_text(
            prompt,
            system_instruction="You are an expert academic study coach. Output only valid JSON.",
            temperature=0.4,
            expect_json=True,
        )
        data = _extract_json(raw)
        return _normalize_study_plan(data, clean_subjects, daily_hours, start_dt, end_dt)

    def adjust_study_plan(
        self,
        plan_title: str,
        subjects: list[str],
        daily_hours: float,
        deadline: str,
        current_sessions: list[dict[str, Any]],
        adjustment_reason: str = "",
    ) -> dict[str, Any]:
        completed = [s for s in current_sessions if s.get("status") == "Completed"]
        delayed = [s for s in current_sessions if s.get("status") == "Delayed"]
        pending = [s for s in current_sessions if s.get("status") == "Pending"]

        today_dt = date.today()
        end_dt = max(today_dt, date.fromisoformat(deadline))

        prompt = f"""
Adjust an existing study plan based on the learner's progress and delays.

Plan title: {plan_title}
Subjects: {", ".join(subjects)}
Daily available hours: {daily_hours}
Today's date: {today_dt.isoformat()}
Target deadline: {end_dt.isoformat()}
User note / reason for adjustment: {adjustment_reason or "Reschedule delayed topics and optimize remaining time."}

Already COMPLETED sessions (do NOT repeat these in the output):
{json.dumps([{"subject": s["subject"], "topic": s["topic"], "hours": s["duration_hours"]} for s in completed], indent=2)}

DELAYED sessions (prioritize catching these up):
{json.dumps([{"subject": s["subject"], "topic": s["topic"], "hours": s["duration_hours"]} for s in delayed], indent=2)}

REMAINING PENDING sessions:
{json.dumps([{"subject": s["subject"], "topic": s["topic"], "hours": s["duration_hours"]} for s in pending], indent=2)}

Return strictly valid JSON with this exact schema for the UPDATED REMAINING sessions only (from {today_dt.isoformat()} to {end_dt.isoformat()}):
{{
  "plan_summary": "Brief explanation of how the plan was adjusted to stay on track.",
  "sessions": [
    {{
      "day_number": 1,
      "session_date": "YYYY-MM-DD",
      "subject": "Subject name",
      "topic": "Specific topic (prioritize delayed items first)",
      "duration_hours": 1.5,
      "notes": "Tip for staying on schedule"
    }}
  ]
}}
"""
        raw = self._generate_text(
            prompt,
            system_instruction="You are an adaptive study planner. Output only valid JSON.",
            temperature=0.4,
            expect_json=True,
        )
        data = _extract_json(raw)
        return _normalize_study_plan(
            data, subjects, daily_hours, today_dt, end_dt, day_offset=len(completed)
        )

    # ------------------------------------------------------------------
    # 4. Notes Summarizer
    # ------------------------------------------------------------------
    def summarize_notes(
        self,
        text: str,
        filename: str = "notes.txt",
        detail_level: str = "Concise",
    ) -> dict[str, Any]:
        if not text or not text.strip():
            raise AIServiceError("Cannot summarize empty notes.")

        truncated = text[:MAX_PROMPT_CHARS]
        was_truncated = len(text) > MAX_PROMPT_CHARS

        style_guide = {
            "Brief": "2-3 sentences summary and 4-5 crisp key points",
            "Concise": "1-2 short paragraphs summary and 6-8 important key points",
            "Detailed": "3 structured paragraphs summary and 8-12 comprehensive key points",
        }.get(detail_level, "1-2 short paragraphs summary and 6-8 important key points")

        prompt = f"""
Analyze the following study notes from '{filename}' and produce a clear summary.
Target format: {style_guide}.

Return strictly valid JSON with this exact schema:
{{
  "summary": "Clear, simple, understandable summary of the document.",
  "key_points": [
    "Important point 1",
    "Important point 2"
  ],
  "study_tips": [
    "Actionable takeaway or revision tip 1",
    "Actionable takeaway or revision tip 2"
  ]
}}

Notes content:
\"\"\"
{truncated}
\"\"\"
"""
        raw = self._generate_text(
            prompt,
            system_instruction="You summarize study notes clearly for students. Output only valid JSON.",
            temperature=0.3,
            expect_json=True,
        )
        data = _extract_json(raw)
        summary = str(data.get("summary", "")).strip()
        if not summary:
            raise AIServiceError("Failed to generate a summary from the model response.")

        key_points = [str(p).strip() for p in data.get("key_points", []) if str(p).strip()]
        study_tips = [str(t).strip() for t in data.get("study_tips", []) if str(t).strip()]

        if was_truncated:
            study_tips.append(
                "Note: The document was very long, so the first section was summarized."
            )

        return {
            "summary": summary,
            "key_points": key_points or ["Review the summary above for the main ideas."],
            "study_tips": study_tips,
        }

    # ------------------------------------------------------------------
    # 5. Quiz Generator
    # ------------------------------------------------------------------
    def generate_quiz(
        self,
        source_text: str,
        *,
        is_notes: bool = False,
        num_questions: int = 5,
        difficulty: str = "Medium",
    ) -> list[dict[str, Any]]:
        if not source_text or not source_text.strip():
            raise AIServiceError("Please enter a topic or upload notes to generate a quiz.")

        num_questions = max(3, min(int(num_questions), 15))
        clipped = source_text.strip()[:MAX_PROMPT_CHARS]

        if is_notes:
            context_block = f"Generate questions strictly based on these study notes:\n\"\"\"\n{clipped}\n\"\"\""
        else:
            context_block = f"Generate questions on the topic: {clipped}"

        prompt = f"""
Create a {difficulty}-difficulty multiple-choice quiz with exactly {num_questions} questions.
{context_block}

Return strictly valid JSON with this exact schema:
{{
  "questions": [
    {{
      "question": "Clear question text?",
      "options": ["Option A", "Option B", "Option C", "Option D"],
      "correct_index": 0,
      "explanation": "Simple, clear explanation of why this option is correct."
    }}
  ]
}}

Rules:
- Each question MUST have exactly 4 distinct options.
- correct_index MUST be an integer from 0 to 3 matching the right option.
- Explanations should be educational and easy to understand.
"""
        raw = self._generate_text(
            prompt,
            system_instruction="You are a teacher writing high-quality MCQ quizzes. Output only valid JSON.",
            temperature=0.5,
            expect_json=True,
        )
        data = _extract_json(raw)
        raw_questions = data.get("questions", []) if isinstance(data, dict) else data
        return _normalize_quiz_questions(raw_questions)


# ----------------------------------------------------------------------
# JSON Parsing & Normalization Helpers
# ----------------------------------------------------------------------
def _extract_json(raw_text: str) -> Any:
    """Extract and parse JSON from raw LLM text (including markdown code fences)."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        obj_start = cleaned.find("{")
        obj_end = cleaned.rfind("}")
        if obj_start != -1 and obj_end > obj_start:
            try:
                return json.loads(cleaned[obj_start : obj_end + 1])
            except json.JSONDecodeError:
                pass
        arr_start = cleaned.find("[")
        arr_end = cleaned.rfind("]")
        if arr_start != -1 and arr_end > arr_start:
            try:
                return json.loads(cleaned[arr_start : arr_end + 1])
            except json.JSONDecodeError:
                pass

    raise AIServiceError(
        "SmartMate received an unexpected response format from Gemini. Please try again."
    )


def _normalize_study_plan(
    data: Any,
    subjects: list[str],
    daily_hours: float,
    start_dt: date,
    end_dt: date,
    day_offset: int = 0,
) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise AIServiceError("Study plan response was not in the expected format.")

    summary = str(data.get("plan_summary", "Personalized study plan generated.")).strip()
    raw_sessions = data.get("sessions", [])
    if not isinstance(raw_sessions, list) or not raw_sessions:
        raise AIServiceError("Gemini did not return any study sessions. Please try again.")

    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_sessions, start=1):
        if not isinstance(item, dict):
            continue
        fallback_date = min(end_dt, start_dt + timedelta(days=idx - 1)).isoformat()
        raw_date = str(item.get("session_date", fallback_date)).strip()
        try:
            parsed_date = date.fromisoformat(raw_date).isoformat()
        except ValueError:
            parsed_date = fallback_date

        try:
            hours = round(max(0.25, min(12.0, float(item.get("duration_hours", daily_hours)))), 2)
        except (TypeError, ValueError):
            hours = round(max(0.5, float(daily_hours)), 2)

        subject = str(item.get("subject", subjects[(idx - 1) % len(subjects)])).strip()
        topic = str(item.get("topic", "Focused study session")).strip()
        notes = str(item.get("notes", "")).strip()

        normalized.append(
            {
                "day_number": int(item.get("day_number", day_offset + idx)),
                "session_date": parsed_date,
                "subject": subject or subjects[0],
                "topic": topic or "Focused study session",
                "duration_hours": hours,
                "status": "Pending",
                "notes": notes,
            }
        )

    if not normalized:
        raise AIServiceError("No valid study sessions were found in the generated plan.")

    return {"plan_summary": summary, "sessions": normalized}


def _normalize_quiz_questions(raw_questions: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_questions, list) or not raw_questions:
        raise AIServiceError("No quiz questions were generated. Please try again.")

    valid: list[dict[str, Any]] = []
    for item in raw_questions:
        if not isinstance(item, dict):
            continue
        question = str(item.get("question", "")).strip()
        options = [str(o).strip() for o in item.get("options", []) if str(o).strip()]
        explanation = str(item.get("explanation", "Review this concept carefully.")).strip()

        if not question or len(options) < 2:
            continue

        options = options[:4]
        try:
            correct_index = int(item.get("correct_index", 0))
        except (TypeError, ValueError):
            correct_index = 0
        if not (0 <= correct_index < len(options)):
            correct_index = 0

        valid.append(
            {
                "question": question,
                "options": options,
                "correct_index": correct_index,
                "explanation": explanation,
            }
        )

    if not valid:
        raise AIServiceError("Could not parse valid quiz questions. Please try again.")
    return valid


_PAID_OR_SPECIALIZED_KEYWORDS = (
    "pro",
    "ultra",
    "max",
    "omni",
    "image",
    "imagen",
    "veo",
    "lyria",
    "tts",
    "audio",
    "embedding",
    "nano-banana",
    "deep-research",
    "robotics",
    "computer-use",
    "live",
)


def _is_paid_or_specialized_model(model_name: str) -> bool:
    lower = model_name.lower()
    return any(keyword in lower for keyword in _PAID_OR_SPECIALIZED_KEYWORDS)


def is_free_tier_text_model(model_name: str) -> bool:
    """Return True for standard Google Gemini API Free Tier text-generation model families."""
    lower = model_name.lower().strip()
    if not lower or _is_paid_or_specialized_model(lower):
        return False
    # Free-tier text families: Gemini Flash / Flash-Lite models and open Gemma instruction models.
    if lower.startswith("gemini-") and "flash" in lower:
        return True
    if lower.startswith("gemma-"):
        return True
    return False


def _model_rank_key(model_name: str) -> tuple[int, int, int, tuple[int, ...], str]:
    """Generic ranking preferring fast Free Tier Gemini Flash-Lite/Flash models without hard-coding IDs."""
    lower = model_name.lower()
    is_gemini = 0 if lower.startswith("gemini-") else 1
    is_preview = 1 if ("preview" in lower or "exp" in lower) else 0
    if "flash-lite" in lower:
        tier_rank = 0
    elif "flash" in lower:
        tier_rank = 1
    else:
        tier_rank = 2
    nums = [int(n) for n in re.findall(r"\d+", lower)[:3]]
    while len(nums) < 3:
        nums.append(0)
    neg_version = tuple(-n for n in nums)
    return (is_gemini, is_preview, tier_rank, neg_version, lower)


def _format_api_error(exc: Exception, model_name: str = "") -> str:
    msg = str(exc)
    lower = msg.lower()
    model_label = f"'{model_name}'" if model_name else "The selected Gemini model"

    if (
        "404" in lower
        or "not_found" in lower
        or "not found" in lower
        or "not available" in lower
        or "not supported" in lower
        or "unsupported" in lower
        or "deprecated" in lower
        or "retired" in lower
        or "invalid model" in lower
    ):
        return (
            f"Model not available: {model_label} is not available for your Gemini API key "
            "or does not support content generation. Click 'Refresh Models' to load and "
            "auto-select a working model available on your key."
        )
    if (
        "503" in lower
        or "high demand" in lower
        or "overloaded" in lower
        or "'status': 'unavailable'" in lower
        or '"status": "unavailable"' in lower
        or "503 unavailable" in lower
    ):
        return (
            f"Model temporarily unavailable: {model_label} is currently experiencing high demand. "
            "Click 'Refresh Models' to auto-select another available model or pick a different one "
            "from the Model Selector."
        )
    if (
        "api_key" in lower
        or "api key" in lower
        or "401" in lower
        or "unauthenticated" in lower
        or "permission_denied" in lower
    ):
        return (
            "Your existing Gemini API key was rejected or lacks access for this request. "
            "Verify your GEMINI_API_KEY in .env or check which models are enabled on your key."
        )
    if (
        "429" in lower
        or "quota" in lower
        or "resource_exhausted" in lower
        or "rate limit" in lower
        or "billing" in lower
        or "free tier" in lower
    ):
        return (
            f"Free-tier rate limit or billing restriction for {model_label}. "
            "SmartMate uses Google Gemini Free Tier models only—wait a moment for the "
            "per-minute quota to reset, or click 'Refresh Models' to switch to another "
            "available Free Tier model."
        )
    if "connection" in lower or "timeout" in lower or "network" in lower or "dns" in lower:
        return (
            "Network error while contacting the Gemini API. Please check your internet "
            "connection and try again."
        )
    return f"Gemini API error: {msg}"
