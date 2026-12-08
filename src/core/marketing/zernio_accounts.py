"""Connected Zernio accounts for Instagram, TikTok, and YouTube."""

from __future__ import annotations

import os
import time

import httpx

PUBLISH_PLATFORMS = ("instagram", "tiktok", "youtube")

_cache: tuple[float, list[dict[str, str]]] | None = None


def connected_accounts() -> list[dict[str, str]]:
    """Accounts Zernio can post to. Cached for a minute. Never includes Facebook."""
    global _cache
    now = time.time()
    if _cache and now - _cache[0] < 60:
        return _cache[1]
    key = os.getenv("ZERNIO_API_KEY", "").strip()
    if not key:
        return []
    base = os.getenv("ZERNIO_BASE_URL", "https://zernio.com/api/v1").rstrip("/")
    try:
        response = httpx.get(
            f"{base}/accounts",
            headers={"Authorization": f"Bearer {key}"},
            params={"limit": 100},
            timeout=12,
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError):
        return _cache[1] if _cache else []
    raw = payload.get("accounts") if isinstance(payload, dict) else []
    found: list[dict[str, str]] = []
    seen: set[str] = set()
    for account in raw or []:
        if not isinstance(account, dict):
            continue
        platform = str(account.get("platform") or "").strip().lower()
        if platform not in PUBLISH_PLATFORMS or platform in seen:
            continue
        if account.get("isActive") is False or str(account.get("status") or "").lower() == "disconnected":
            continue
        account_id = str(account.get("_id") or account.get("id") or "").strip()
        if not account_id:
            continue
        name = str(account.get("username") or account.get("displayName") or "").strip()
        found.append({"platform": platform, "id": account_id, "name": name})
        seen.add(platform)
    _cache = (now, found)
    return found


def account_map() -> dict[str, str]:
    return {item["platform"]: item["id"] for item in connected_accounts()}
