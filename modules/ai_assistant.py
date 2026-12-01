"""Gemini wrapper. The LLM explains findings only; it never approves or denies claims."""
from __future__ import annotations

import re
import time
from functools import lru_cache

from utils.helpers import get_secret

SYSTEM_GUARDRAIL = (
    "You are a healthcare payment-integrity analyst assistant. Explain flags and "
    "patterns using only the data provided. Never approve, deny or adjudicate a claim; "
    "recommend human review steps instead."
)


REQUEST_TIMEOUT_MS = 25_000   # one Gemini call may take at most 25 s
TOTAL_DEADLINE_S = 45         # give up on all fallbacks after 45 s and show the rule-based text


def get_client():
    api_key = get_secret("GEMINI_API_KEY")
    if not api_key or api_key == "your-key-here":
        return None
    from google import genai
    from google.genai import types
    # Hard per-request time limit and no hidden SDK retries, so a slow model can never freeze the page.
    return genai.Client(api_key=api_key, http_options=types.HttpOptions(
        timeout=REQUEST_TIMEOUT_MS, retry_options=types.HttpRetryOptions(attempts=1)))


def _version_key(name: str) -> tuple:
    """Sort key so 'gemini-3.5-flash' ranks above 'gemini-2.5-flash'; previews rank below stable."""
    nums = tuple(int(n) for n in re.findall(r"\d+", name.split("/")[-1])[:3])
    stable = 0 if any(t in name for t in ("preview", "exp", "lite", "image", "tts", "audio", "live")) else 1
    return (stable, nums)


@lru_cache(maxsize=1)
def available_models() -> list[str]:
    """Text-generation models this API key can use, best Flash model first."""
    client = get_client()
    if client is None:
        return []
    names = []
    for m in client.models.list():
        actions = getattr(m, "supported_actions", None) or []
        if "generateContent" in actions and "gemini" in m.name:
            names.append(m.name.removeprefix("models/"))
    flash = sorted([n for n in names if "flash" in n], key=_version_key, reverse=True)
    others = sorted([n for n in names if "flash" not in n], key=_version_key, reverse=True)
    return flash + others


@lru_cache(maxsize=1)
def resolve_model() -> str:
    """Use GEMINI_MODEL if this key can use it; otherwise the newest stable Flash model."""
    wanted = (get_secret("GEMINI_MODEL") or "").strip()
    models = available_models()
    if wanted and (not models or wanted in models):
        return wanted
    if not models:
        raise RuntimeError("No Gemini models are available for this API key.")
    return models[0]


BUSY = ("503", "UNAVAILABLE", "500", "INTERNAL", "DEADLINE")        # temporary: retry once, then move on
TIMEOUT = ("timed out", "Timeout", "TIMEOUT", "ReadTimeout", "ConnectTimeout")  # too slow: move on
QUOTA = ("429", "RESOURCE_EXHAUSTED")                               # daily/minute quota: move on immediately
RETIRED = ("404", "NOT_FOUND", "403", "PERMISSION_DENIED")          # model retired/not allowed: move on
MAX_FALLBACK_MODELS = 6


class GeminiUnavailable(RuntimeError):
    """All candidate models were busy or out of quota. Callers should fall back gracefully."""


def ask(prompt: str, system: str = SYSTEM_GUARDRAIL, json_mode: bool = False) -> str:
    """Call Gemini. On a busy/overloaded response, retry once, then try the next-best model."""
    client = get_client()
    if client is None:
        return "Gemini API key not configured. Add GEMINI_API_KEY to .env."
    from google.genai import types

    tried: list[str] = []
    first = resolve_model()
    candidates = [first] + [m for m in available_models() if m != first and "flash" in m]
    last_error = None
    started = time.monotonic()
    for model in candidates[:MAX_FALLBACK_MODELS]:
        for attempt in range(2):
            if time.monotonic() - started > TOTAL_DEADLINE_S:
                tried.append("stopped after 45 s")
                raise GeminiUnavailable("Gemini is unavailable right now (" + "; ".join(tried) + ").", last_error)
            try:
                resp = client.models.generate_content(
                    model=model, contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system,
                        response_mime_type="application/json" if json_mode else None,
                        temperature=0.3),
                )
                ask.last_model = model
                return resp.text
            except Exception as e:  # google.genai raises APIError subclasses
                last_error = e
                msg = str(e)
                if any(code in msg for code in QUOTA):
                    tried.append(f"{model}: quota used up")
                    break                      # this model's allowance is gone; try the next model
                if any(code in msg for code in TIMEOUT) or type(e).__name__.endswith("Timeout"):
                    tried.append(f"{model}: too slow")
                    break                      # don't wait on a slow model twice; try the next one
                if any(code in msg for code in RETIRED):
                    tried.append(f"{model}: not available to this key")
                    break
                if not any(code in msg for code in BUSY):
                    raise
                if attempt == 0:
                    time.sleep(2)
                else:
                    tried.append(f"{model}: busy")
    raise GeminiUnavailable("Gemini is unavailable right now (" + "; ".join(tried) + ").", last_error)


ask.last_model = None
