"""ElevenLabs speech for the content assistant."""

from __future__ import annotations

import logging
import os

import httpx

logger = logging.getLogger(__name__)


def elevenlabs_configured() -> bool:
    return bool((os.getenv("ELEVENLABS_API_KEY") or "").strip())


def synthesize(text: str) -> bytes | None:
    spoken = " ".join((text or "").split())
    key = (os.getenv("ELEVENLABS_API_KEY") or "").strip()
    if not key or not spoken:
        return None
    voice = (os.getenv("ELEVENLABS_VOICE_ID") or "21m00Tcm4TlvDq8ikWAM").strip()
    model = (os.getenv("ELEVENLABS_MODEL_ID") or "eleven_turbo_v2_5").strip()
    try:
        response = httpx.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice}",
            headers={"xi-api-key": key, "Accept": "audio/mpeg"},
            json={"text": spoken[:1200], "model_id": model},
            timeout=40,
        )
    except httpx.HTTPError as exc:
        logger.warning("ElevenLabs request failed: %s", exc)
        return None
    if response.status_code >= 400:
        logger.warning("ElevenLabs speech failed with status %s", response.status_code)
        return None
    return response.content or None
