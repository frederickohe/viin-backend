"""Refresh Zernio post status and read analytics. Facebook is never included."""

from __future__ import annotations

import os
import time

import httpx
from loguru import logger
from sqlalchemy.orm import Session

from core.marketing.model.marketing import MetricSnapshot, PublishJob
from core.marketing.service.records import new_id

_synced: dict[str, float] = {}


def _headers(api_key: str) -> dict[str, str] | None:
    key = (api_key or "").strip()
    if not key:
        return None
    return {"Authorization": f"Bearer {key}"}


def _base() -> str:
    return os.getenv("ZERNIO_BASE_URL", "https://zernio.com/api/v1").rstrip("/")


def sync_posts(db: Session, business_id: str, api_keys: list[str] | None = None) -> None:
    """Update local jobs from Zernio. YouTube can stay on uploading after TikTok is live."""
    now = time.time()
    if now - _synced.get(business_id, 0) < 30:
        return
    _synced[business_id] = now
    keys = [key.strip() for key in (api_keys or []) if key and key.strip()]
    headers = _headers(keys[0]) if keys else None
    db.query(PublishJob).filter(
        PublishJob.business_id == business_id,
        PublishJob.error.ilike("%already scheduled%"),
    ).delete(synchronize_session=False)
    if headers is None:
        db.commit()
        return
    jobs = (
        db.query(PublishJob)
        .filter(PublishJob.business_id == business_id, PublishJob.zernio_post_id != "")
        .all()
    )
    by_post: dict[str, list[PublishJob]] = {}
    for job in jobs:
        by_post.setdefault(job.zernio_post_id, []).append(job)
    changed = False
    for post_id, group in by_post.items():
        body = None
        for key in keys:
            auth = _headers(key)
            if auth is None:
                continue
            try:
                response = httpx.get(f"{_base()}/posts/{post_id}", headers=auth, timeout=12)
                if response.status_code >= 400:
                    continue
                body = response.json()
                break
            except (httpx.HTTPError, ValueError):
                continue
        if body is None:
            continue
        post = body.get("post") or body.get("data") or body
        if isinstance(post, dict) and isinstance(post.get("post"), dict):
            post = post["post"]
        platforms = post.get("platforms") if isinstance(post, dict) else None
        if not isinstance(platforms, list):
            continue
        by_platform = {str(item.get("platform") or "").lower(): item for item in platforms if isinstance(item, dict)}
        for job in group:
            remote = by_platform.get(job.platform)
            if remote is None:
                continue
            status = str(remote.get("status") or "").lower()
            url = str(remote.get("platformPostUrl") or "")
            if status in {"published"} or url:
                job.status = "published"
                job.public_url = url or job.public_url
                job.error = ""
                changed = True
            elif status in {"uploading", "processing", "publishing", "pending", "scheduled"}:
                job.status = "publishing"
                job.error = f"{job.platform.title()} is still uploading this video. It shows on the channel when that finishes."
                changed = True
            elif status in {"failed", "error"}:
                job.status = "failed"
                job.error = str(
                    remote.get("errorMessage")
                    or remote.get("error")
                    or remote.get("message")
                    or "The platform did not accept this video."
                )[:500]
                changed = True
    if changed:
        db.commit()
    else:
        db.commit()


def analytics_posts(api_keys: list[str] | None = None) -> list[dict]:
    rows: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for key in api_keys or []:
        for row in _analytics_for_key(key):
            ident = (row["post_id"], row["platform"])
            if ident in seen:
                continue
            seen.add(ident)
            rows.append(row)
    return rows


def _analytics_for_key(api_key: str) -> list[dict]:
    headers = _headers(api_key)
    if headers is None:
        return []
    try:
        response = httpx.get(
            f"{_base()}/analytics",
            headers=headers,
            params={"platform": "tiktok,youtube,instagram", "source": "late", "limit": 30},
            timeout=20,
        )
        if response.status_code >= 400:
            logger.warning("[MARKETING] Analytics {}: {}", response.status_code, response.text[:200])
            return []
        body = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("[MARKETING] Analytics request failed: {}", exc)
        return []
    posts = body.get("posts") if isinstance(body, dict) else None
    if not isinstance(posts, list):
        return []
    rows: list[dict] = []
    for post in posts:
        if not isinstance(post, dict):
            continue
        metrics = post.get("analytics") or {}
        platforms = post.get("platforms")
        if not isinstance(platforms, list):
            platforms = [
                {
                    "platform": post.get("platform"),
                    "status": post.get("status"),
                    "platformPostUrl": post.get("platformPostUrl"),
                }
            ]
        for entry in platforms:
            if not isinstance(entry, dict):
                continue
            platform = str(entry.get("platform") or post.get("platform") or "").lower()
            if platform not in {"instagram", "tiktok", "youtube"}:
                continue
            entry_metrics = entry.get("analytics") or metrics or {}
            rows.append(
                {
                    "post_id": str(post.get("_id") or post.get("id") or ""),
                    "platform": platform,
                    "status": str(entry.get("status") or post.get("status") or ""),
                    "url": str(entry.get("platformPostUrl") or post.get("platformPostUrl") or ""),
                    "views": entry_metrics.get("views"),
                    "likes": entry_metrics.get("likes"),
                    "comments": entry_metrics.get("comments"),
                    "shares": entry_metrics.get("shares"),
                    "published_at": str(post.get("publishedAt") or ""),
                }
            )
    return rows


def remember_metrics(db: Session, job: PublishJob, row: dict) -> None:
    if row.get("views") is None and row.get("likes") is None:
        return
    db.add(
        MetricSnapshot(
            id=new_id(),
            job_id=job.id,
            views=row.get("views"),
            likes=row.get("likes"),
            comments=row.get("comments"),
            shares=row.get("shares"),
            saves=None,
            clicks=None,
            enquiries=None,
        )
    )
