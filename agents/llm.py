"""Shared Gemini LLM helper for all JanConnect AI agents."""

import json
import os
import re
from dotenv import load_dotenv

load_dotenv()

try:
    from google import genai
    from google.genai import types
except ImportError:
    genai = None
    types = None

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
FALLBACK_MODEL_NAME = "gemini-3.5-flash-lite"
_ACTIVE_MODEL = None


def is_demo_mode():
    """Return True when DEMO_MODE is enabled or GEMINI_API_KEY is not configured."""
    load_dotenv(override=True)
    demo_flag = os.getenv("DEMO_MODE", "false").strip().lower() in ("true", "1", "yes")
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    no_key = not api_key or api_key == "your_gemini_api_key_here"
    return demo_flag or no_key


def _extract_json(raw_text):
    """Parse JSON from model output, stripping optional markdown fences."""
    if not raw_text:
        raise ValueError("Empty response from model")
    text = raw_text.strip()
    # Remove markdown code fences if present
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if fence_match:
        text = fence_match.group(1).strip()
    return json.loads(text)


def call_gemini(prompt, fallback, demo_response=None):
    """Call Gemini forcing JSON output (temperature=0.2), retry once on parse failure.

    Returns (result_dict, used_fallback_bool).
    Never raises an exception so the live application cannot crash.
    """
    global _ACTIVE_MODEL

    if is_demo_mode():
        if demo_response is not None:
            return dict(demo_response), False
        return dict(fallback), False

    if genai is None or types is None:
        return dict(fallback), True

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    try:
        client = genai.Client(api_key=api_key)
    except Exception:
        return dict(fallback), True

    model_to_use = _ACTIVE_MODEL or MODEL_NAME
    last_error = None
    for attempt in range(2):
        try:
            attempt_prompt = prompt
            if attempt == 1:
                attempt_prompt = (
                    prompt
                    + "\n\nCRITICAL: Your previous output was not valid JSON. "
                    "Return ONLY a single valid JSON object with no extra text."
                )

            try:
                response = client.models.generate_content(
                    model=model_to_use,
                    contents=attempt_prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.2,
                        response_mime_type="application/json",
                    ),
                )
                _ACTIVE_MODEL = model_to_use
            except Exception as api_exc:
                # If primary model is unavailable (404 NOT_FOUND for new keys), switch to supported Flash model
                if "404" in str(api_exc) and model_to_use != FALLBACK_MODEL_NAME:
                    model_to_use = FALLBACK_MODEL_NAME
                    response = client.models.generate_content(
                        model=model_to_use,
                        contents=attempt_prompt,
                        config=types.GenerateContentConfig(
                            temperature=0.2,
                            response_mime_type="application/json",
                        ),
                    )
                    _ACTIVE_MODEL = model_to_use
                else:
                    raise

            parsed = _extract_json(getattr(response, "text", ""))
            if isinstance(parsed, dict):
                return parsed, False
            last_error = ValueError("JSON output was not an object")
        except Exception as exc:
            last_error = exc
            continue

    _ = last_error
    return dict(fallback), True
