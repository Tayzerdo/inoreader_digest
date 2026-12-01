"""Article summaries via the Claude API. Falls back to an excerpt with no API key."""
from __future__ import annotations

import logging
import os

import requests

log = logging.getLogger(__name__)

API_URL = "https://api.anthropic.com/v1/messages"
MODEL = os.getenv("CLAUDE_MODEL", "claude-haiku-5-5")
MAX_INPUT_CHARS = 12_000


def excerpt(text: str, max_chars: int = 320) -> str:
    text = (text or "").strip()
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rsplit(" ", 1)[0] + "…"


def summarize(title: str, source: str, text: str, language: str) -> tuple[str, str]:
    """Return (summary, model_used)."""
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key or len(text or "") < 200:
        return excerpt(text), "excerpt"

    prompt = (
        f"Summarize this article in {language} in 2-3 plain sentences for a busy reader. "
        "Give the key facts and why they matter. No preamble, no bullet points.\n\n"
        f"Title: {title}\nSource: {source}\n\n{text[:MAX_INPUT_CHARS]}"
    )
    try:
        resp = requests.post(
            API_URL,
            headers={"x-api-key": api_key, "anthropic-version": "2023-06-01",
                     "content-type": "application/json"},
            json={"model": MODEL, "max_tokens": 300,
                  "messages": [{"role": "user", "content": prompt}]},
            timeout=60,
        )
        resp.raise_for_status()
        out = "".join(b.get("text", "") for b in resp.json().get("content", [])
                      if b.get("type") == "text").strip()
        return (out, MODEL) if out else (excerpt(text), "excerpt")
    except requests.RequestException as exc:
        log.warning("Summary failed for %r: %s", title, exc)
        return excerpt(text), "excerpt"
