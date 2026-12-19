"""Text generation for marketing. OpenRouter first, then the Groq key already on the server."""

from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx


def text_provider() -> str:
    if os.getenv("OPENROUTER_API_KEY", "").strip():
        return "openrouter"
    if os.getenv("GROQ_API_KEY", "").strip():
        return "groq"
    return "none"


def remotion_ready() -> bool:
    return bool(os.getenv("REMOTION_RENDER_URL", "").strip())


def video_ready() -> bool:
    return bool(
        os.getenv("GOOGLE_API_KEY", "").strip()
        and os.getenv("VEO_MODEL", "").strip()
        and os.getenv("VEO_GENERATE_URL", "").strip()
    )


def zernio_ready() -> bool:
    return bool(os.getenv("ZERNIO_API_KEY", "").strip())


def complete(system: str, user: str, *, max_tokens: int = 1800, timeout: float = 60) -> str | None:
    provider = text_provider()
    if provider == "openrouter":
        url = "https://openrouter.ai/api/v1/chat/completions"
        key = os.environ["OPENROUTER_API_KEY"].strip()
        model = os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini").strip()
    elif provider == "groq":
        base = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
        url = f"{base}/chat/completions"
        key = os.environ["GROQ_API_KEY"].strip()
        model = os.getenv("LLM_MODEL", "qwen/qwen3.8-27b").strip()
    else:
        return None

    response = httpx.post(
        url,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "temperature": 0.4,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        },
        timeout=timeout,
    )
    response.raise_for_status()
    data = response.json()
    return data["choices"][0]["message"]["content"]


def parse_json_array(text: str) -> list[dict[str, Any]]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?", "", cleaned).strip()
    cleaned = re.sub(r"```$", "", cleaned).strip()
    decoder = json.JSONDecoder()
    for index, char in enumerate(cleaned):
        if char not in "{[":
            continue
        try:
            parsed, _end = decoder.raw_decode(cleaned[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return [parsed]
        if isinstance(parsed, list):
            return [item for item in parsed if isinstance(item, dict)]
    return []
