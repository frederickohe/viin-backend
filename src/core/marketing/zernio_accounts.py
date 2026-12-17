"""Zernio accounts an agent can post to. Each agent keeps up to two API keys."""

from __future__ import annotations

import os
import time

import httpx

from utilities.crypto import decrypt_secret, encrypt_secret

PUBLISH_PLATFORMS = ("instagram", "tiktok", "youtube")
MAX_ZERNIO_ACCOUNTS = 2
_NONE = "__none__"

_cache: dict[str, tuple[float, list[dict[str, str]]]] = {}


def _base() -> str:
    return os.getenv("ZERNIO_BASE_URL", "https://zernio.com/api/v1").rstrip("/")


def _stored_values(business) -> list[str]:
    raw = getattr(business, "zernio_keys", None) or []
    if not isinstance(raw, list):
        return []
    values: list[str] = []
    for item in raw:
        text = str(item or "").strip()
        if text:
            values.append(text)
    return values


def saved_api_keys(business) -> list[str]:
    """Keys this agent saved. Empty when it is still on the server default, or opted out."""
    values = _stored_values(business)
    if not values or values == [_NONE]:
        return []
    keys: list[str] = []
    for item in values:
        if item == _NONE:
            continue
        plain = (decrypt_secret(item) or "").strip()
        if plain and plain not in keys:
            keys.append(plain)
    return keys[:MAX_ZERNIO_ACCOUNTS]


def api_keys_for(business) -> list[str]:
    """Keys used to post and read analytics for this agent."""
    saved = saved_api_keys(business)
    if saved:
        return saved
    if _stored_values(business) == [_NONE]:
        return []
    if (getattr(business, "kind", None) or "business") == "personal":
        return []
    env = os.getenv("ZERNIO_API_KEY", "").strip()
    return [env] if env else []


def fetch_accounts(api_key: str, *, force: bool = False) -> tuple[list[dict[str, str]], str]:
    """Profiles this key can publish to. The error is empty when Zernio accepted the key."""
    key = (api_key or "").strip()
    if not key:
        return [], "Paste a Zernio API key."
    now = time.time()
    cached = _cache.get(key)
    if cached and not force and now - cached[0] < 60:
        return cached[1], ""
    try:
        response = httpx.get(
            f"{_base()}/accounts",
            headers={"Authorization": f"Bearer {key}"},
            params={"limit": 100},
            timeout=12,
        )
    except httpx.HTTPError as exc:
        if cached:
            return cached[1], ""
        return [], f"Could not reach Zernio: {exc}"
    if response.status_code >= 400:
        return [], f"Zernio did not accept this key ({response.status_code})."
    try:
        payload = response.json()
    except ValueError:
        return [], "Zernio returned an unexpected response."
    raw = payload.get("accounts") if isinstance(payload, dict) else []
    found: list[dict[str, str]] = []
    seen: set[str] = set()
    for account in raw or []:
        if not isinstance(account, dict):
            continue
        platform = str(account.get("platform") or "").strip().lower()
        if platform not in PUBLISH_PLATFORMS:
            continue
        if account.get("isActive") is False or str(account.get("status") or "").lower() == "disconnected":
            continue
        account_id = str(account.get("_id") or account.get("id") or "").strip()
        if not account_id or account_id in seen:
            continue
        name = str(account.get("username") or account.get("displayName") or "").strip()
        found.append({"platform": platform, "id": account_id, "name": name})
        seen.add(account_id)
    _cache[key] = (now, found)
    return found, ""


def connected_accounts(api_key: str) -> list[dict[str, str]]:
    accounts, error = fetch_accounts(api_key)
    return accounts if not error else []


def account_map(api_key: str) -> dict[str, str]:
    """One profile per platform for a single Zernio account."""
    found: dict[str, str] = {}
    for item in connected_accounts(api_key):
        found.setdefault(item["platform"], item["id"])
    return found


def profiles_for(business) -> list[dict]:
    rows: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for key in api_keys_for(business):
        for account in connected_accounts(key):
            ident = (account["platform"], account["id"])
            if ident in seen:
                continue
            seen.add(ident)
            rows.append(
                {
                    "platform": account["platform"],
                    "name": account["name"],
                    "connected": True,
                }
            )
    present = {row["platform"] for row in rows}
    for platform in PUBLISH_PLATFORMS:
        if platform not in present:
            rows.append({"platform": platform, "name": "", "connected": False})
    return rows


def slot_views(business) -> list[dict]:
    saved = saved_api_keys(business)
    using_server = not saved and bool(api_keys_for(business))
    views: list[dict] = []
    for index, key in enumerate(api_keys_for(business)):
        accounts = connected_accounts(key)
        if accounts:
            label = ", ".join(
                f"{account['platform']} {account['name']}".strip() for account in accounts
            )
        else:
            label = "Connected. No Instagram, TikTok, or YouTube profile on this account yet."
        views.append(
            {
                "index": index,
                "label": label[:220],
                "source": "server" if using_server else "saved",
                "removable": not using_server,
                "profiles": [
                    {"platform": account["platform"], "name": account["name"]} for account in accounts
                ],
            }
        )
    return views


def connect_key(business, api_key: str) -> None:
    from sqlalchemy.orm.attributes import flag_modified

    key = (api_key or "").strip()
    _accounts, error = fetch_accounts(key, force=True)
    if error:
        raise ValueError(error)
    current = saved_api_keys(business)
    if not current and _stored_values(business) != [_NONE]:
        env = os.getenv("ZERNIO_API_KEY", "").strip()
        if env and env != key and (getattr(business, "kind", None) or "business") != "personal":
            current = [env]
    if key in current:
        raise ValueError("That Zernio account is already connected on this agent.")
    if len(current) >= MAX_ZERNIO_ACCOUNTS:
        raise ValueError("This agent already has two Zernio accounts. Remove one to connect another.")
    current.append(key)
    business.zernio_keys = [encrypt_secret(item) or item for item in current]
    flag_modified(business, "zernio_keys")


def remove_key(business, index: int) -> None:
    from sqlalchemy.orm.attributes import flag_modified

    current = saved_api_keys(business)
    if not current:
        raise ValueError("Connect this agent's own Zernio account before removing the server one.")
    if index < 0 or index >= len(current):
        raise ValueError("That Zernio account is not on this agent.")
    current.pop(index)
    business.zernio_keys = [encrypt_secret(item) or item for item in current] if current else [_NONE]
    flag_modified(business, "zernio_keys")
