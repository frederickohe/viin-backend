from __future__ import annotations

import uuid
from contextvars import ContextVar
from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from core.marketing.model.marketing import (
    CatalogItem,
    ContentTask,
    ContentVersion,
    MarketingBusiness,
    MarketingLesson,
    MetricSnapshot,
    PublishJob,
    StrategyIdea,
    StrategyWeek,
)


def new_id() -> str:
    return str(uuid.uuid4())


def package_dict(item: CatalogItem) -> dict:
    price = float(item.price_ghs) if item.price_ghs is not None else None
    return {
        "id": item.id,
        "name": item.name,
        "category_code": item.category_code,
        "level": item.level,
        "description": item.description or "",
        "contents": item.contents or "",
        "audience": item.audience or "",
        "price_ghs": price,
        "photo_url": item.photo_url or "",
        "available": bool(item.available),
    }


def business_dict(row: MarketingBusiness, notify_phone: str = "") -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "kind": row.kind or "business",
        "market": row.market or "",
        "store_url": row.store_url or "",
        "tagline": row.tagline or "",
        "description": row.description or "",
        "voice": row.voice or "",
        "audience": row.audience or "",
        "objectives": row.objectives or "",
        "restrictions": row.restrictions or "",
        "social_accounts": row.social_accounts or {},
        "flow_mode": row.flow_mode or "gates",
        "gate_generation": True if row.gate_generation is None else bool(row.gate_generation),
        "gate_posting": True if row.gate_posting is None else bool(row.gate_posting),
        "content_source": "remotion" if (row.content_source or "remotion") == "ai" else (row.content_source or "remotion"),
        "strategy_count": 3 if row.strategy_count is None else int(row.strategy_count),
        "trigger_weekday": 5 if row.trigger_weekday is None else int(row.trigger_weekday),
        "trigger_hour": 9 if row.trigger_hour is None else int(row.trigger_hour),
        "trigger_minute": 0 if row.trigger_minute is None else int(row.trigger_minute),
        "sms_phone": row.sms_phone or "",
        "notify_phone": notify_phone or row.sms_phone or "",
    }


def idea_dict(row: StrategyIdea) -> dict:
    return {
        "id": row.id,
        "week_id": row.week_id,
        "package_id": row.package_id,
        "title": row.title,
        "objective": row.objective,
        "audience": row.audience or "",
        "concept": row.concept or "",
        "hook": row.hook or "",
        "storyline": row.storyline or "",
        "visual_direction": row.visual_direction or "",
        "caption": row.caption or "",
        "hashtags": row.hashtags or "",
        "call_to_action": row.call_to_action or "",
        "platforms": row.platforms or [],
        "suggested_day": row.suggested_day or "",
        "why": row.why or "",
        "brief": row.brief or "",
        "steps": list(row.steps or []),
        "prompts": list(row.prompts or []),
        "status": row.status,
        "decision_note": row.decision_note or "",
        "score": row.score,
        "score_note": row.score_note or "",
    }


def version_dict(row: ContentVersion) -> dict:
    return {
        "id": row.id,
        "task_id": row.task_id,
        "version_no": row.version_no,
        "video_url": row.video_url or "",
        "caption": row.caption or "",
        "source": row.source,
        "review_status": row.review_status,
        "review_note": row.review_note or "",
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def task_dict(row: ContentTask, versions: list[ContentVersion]) -> dict:
    return {
        "id": row.id,
        "idea_id": row.idea_id,
        "path": row.path,
        "assignee": row.assignee or "",
        "status": row.status,
        "script": row.script or "",
        "storyboard": row.storyboard or "",
        "error": row.error or "",
        "draft_video_url": row.draft_video_url or "",
        "versions": [version_dict(v) for v in versions],
    }


def job_dict(row: PublishJob, metrics: MetricSnapshot | None) -> dict:
    return {
        "id": row.id,
        "version_id": row.version_id,
        "platform": row.platform,
        "status": row.status,
        "public_url": row.public_url or "",
        "error": row.error or "",
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "metrics": None
        if metrics is None
        else {
            "views": metrics.views,
            "likes": metrics.likes,
            "comments": metrics.comments,
            "shares": metrics.shares,
            "saves": metrics.saves,
            "clicks": metrics.clicks,
            "enquiries": metrics.enquiries,
        },
    }


def lesson_dict(row: MarketingLesson) -> dict:
    return {
        "id": row.id,
        "body": row.body,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def week_dict(row: StrategyWeek, ideas: list[StrategyIdea]) -> dict:
    return {
        "id": row.id,
        "week_of": row.week_of.isoformat(),
        "source": row.source,
        "owner_note": row.owner_note or "",
        "ideas": [idea_dict(i) for i in ideas],
    }


def businesses_for(db: Session, owner_user_id: str) -> list[MarketingBusiness]:
    from core.marketing.service.columns import ensure_flow_columns

    ensure_flow_columns()
    return (
        db.query(MarketingBusiness)
        .filter(MarketingBusiness.owner_user_id == owner_user_id)
        .order_by(MarketingBusiness.created_at.asc())
        .all()
    )


pinned_business_id: ContextVar[str | None] = ContextVar("pinned_business_id", default=None)


def owned_business(db: Session, owner_user_id: str) -> MarketingBusiness | None:
    rows = businesses_for(db, owner_user_id)
    if not rows:
        return None
    active = next((row for row in rows if row.active), None)
    if active is not None:
        return active
    rows[0].active = True
    db.commit()
    return rows[0]


def require_business(db: Session, owner_user_id: str) -> MarketingBusiness:
    pinned = pinned_business_id.get()
    if pinned:
        pinned_row = (
            db.query(MarketingBusiness)
            .filter(MarketingBusiness.id == pinned, MarketingBusiness.owner_user_id == owner_user_id)
            .one_or_none()
        )
        if pinned_row is not None:
            return pinned_row
    row = owned_business(db, owner_user_id)
    if row is None:
        raise LookupError("Marketing workspace is not ready")
    return row


def catalog_for(db: Session, business_id: str) -> list[CatalogItem]:
    return (
        db.query(CatalogItem)
        .filter(CatalogItem.business_id == business_id)
        .order_by(CatalogItem.created_at.asc())
        .all()
    )


def latest_week(db: Session, business_id: str) -> StrategyWeek | None:
    return (
        db.query(StrategyWeek)
        .filter(StrategyWeek.business_id == business_id)
        .order_by(StrategyWeek.week_of.desc())
        .first()
    )


def ideas_for_business(db: Session, business_id: str) -> list[StrategyIdea]:
    return (
        db.query(StrategyIdea)
        .filter(StrategyIdea.business_id == business_id)
        .order_by(StrategyIdea.created_at.desc())
        .all()
    )


def ideas_for_week(db: Session, week_id: str) -> list[StrategyIdea]:
    return (
        db.query(StrategyIdea)
        .filter(StrategyIdea.week_id == week_id)
        .order_by(StrategyIdea.created_at.asc())
        .all()
    )


def tasks_for(db: Session, business_id: str) -> list[ContentTask]:
    return (
        db.query(ContentTask)
        .filter(ContentTask.business_id == business_id)
        .order_by(ContentTask.created_at.desc())
        .all()
    )


def versions_for(db: Session, task_ids: list[str]) -> list[ContentVersion]:
    if not task_ids:
        return []
    return (
        db.query(ContentVersion)
        .filter(ContentVersion.task_id.in_(task_ids))
        .order_by(ContentVersion.version_no.asc())
        .all()
    )


def jobs_for(db: Session, business_id: str) -> list[PublishJob]:
    return (
        db.query(PublishJob)
        .filter(PublishJob.business_id == business_id)
        .order_by(PublishJob.created_at.desc())
        .all()
    )


def latest_metrics(db: Session, job_ids: list[str]) -> dict[str, MetricSnapshot]:
    if not job_ids:
        return {}
    rows = (
        db.query(MetricSnapshot)
        .filter(MetricSnapshot.job_id.in_(job_ids))
        .order_by(MetricSnapshot.pulled_at.desc())
        .all()
    )
    found: dict[str, MetricSnapshot] = {}
    for row in rows:
        found.setdefault(row.job_id, row)
    return found


def notify_phone_for(db: Session, business: MarketingBusiness) -> str:
    explicit = (business.sms_phone or "").strip()
    if explicit:
        return explicit
    from core.user.model.User import User

    user = db.query(User).filter(User.id == business.owner_user_id).one_or_none()
    if user is None:
        return ""
    return (user.phone or user.whatsapp_number or "").strip()


def lessons_for(db: Session, business_id: str, limit: int = 5) -> list[MarketingLesson]:
    return (
        db.query(MarketingLesson)
        .filter(MarketingLesson.business_id == business_id)
        .order_by(MarketingLesson.created_at.desc())
        .limit(limit)
        .all()
    )


def strategy_records(
    db: Session,
    business_id: str,
    tasks: list[ContentTask],
    versions_by_task: dict[str, list[ContentVersion]],
    jobs: list[PublishJob],
) -> list[dict]:
    ideas = ideas_for_business(db, business_id)
    weeks = {
        row.id: row
        for row in db.query(StrategyWeek).filter(StrategyWeek.business_id == business_id).all()
    }
    tasks_by_idea: dict[str, list[ContentTask]] = {}
    for task in tasks:
        tasks_by_idea.setdefault(task.idea_id, []).append(task)
    jobs_by_version: dict[str, list[PublishJob]] = {}
    for job in jobs:
        jobs_by_version.setdefault(job.version_id, []).append(job)
    records = []
    for idea in ideas:
        payload = idea_dict(idea)
        week = weeks.get(idea.week_id)
        payload["week_of"] = week.week_of.isoformat() if week else ""
        payload["submissions"] = _submissions(
            tasks_by_idea.get(idea.id, []),
            versions_by_task,
            jobs_by_version,
        )
        records.append(payload)
    return records


def _submissions(
    tasks: list[ContentTask],
    versions_by_task: dict[str, list[ContentVersion]],
    jobs_by_version: dict[str, list[PublishJob]],
) -> list[dict]:
    found: list[dict] = []
    for task in tasks:
        seen_urls = set()
        for version in versions_by_task.get(task.id, []):
            url = version.video_url or ""
            if url:
                seen_urls.add(url)
            found.append(
                {
                    "id": version.id,
                    "task_id": task.id,
                    "kind": "video",
                    "title": f"Video v{version.version_no}",
                    "url": url,
                    "caption": version.caption or "",
                    "status": version.review_status,
                    "source": version.source,
                    "note": version.review_note or "",
                    "created_at": version.created_at.isoformat() if version.created_at else None,
                    "posts": [
                        {
                            "platform": job.platform,
                            "status": job.status,
                            "public_url": job.public_url or "",
                            "error": job.error or "",
                        }
                        for job in jobs_by_version.get(version.id, [])
                    ],
                }
            )
        draft = task.draft_video_url or ""
        if draft and draft not in seen_urls:
            found.append(
                {
                    "id": f"draft-{task.id}",
                    "task_id": task.id,
                    "kind": "video",
                    "title": "Uploaded video",
                    "url": draft,
                    "caption": "",
                    "status": "uploaded",
                    "source": task.path,
                    "note": "",
                    "created_at": task.updated_at.isoformat() if task.updated_at else None,
                    "posts": [],
                }
            )
    return found


def _account_status(business: MarketingBusiness) -> list[dict]:
    from core.marketing.zernio_accounts import profiles_for

    return profiles_for(business)


def workspace_payload(db: Session, business: MarketingBusiness) -> dict:
    from core.marketing.llm import remotion_ready, text_provider, video_ready
    from core.marketing.zernio_accounts import api_keys_for, slot_views

    packages = catalog_for(db, business.id)
    week = latest_week(db, business.id)
    ideas = ideas_for_week(db, week.id) if week else []
    tasks = tasks_for(db, business.id)
    versions = versions_for(db, [t.id for t in tasks])
    by_task: dict[str, list[ContentVersion]] = {}
    for version in versions:
        by_task.setdefault(version.task_id, []).append(version)
    jobs = jobs_for(db, business.id)
    metrics = latest_metrics(db, [j.id for j in jobs])
    lessons = lessons_for(db, business.id)
    return {
        "business": business_dict(business, notify_phone_for(db, business)),
        "catalog": [package_dict(p) for p in packages],
        "week": week_dict(week, ideas) if week else None,
        "strategies": strategy_records(db, business.id, tasks, by_task, jobs),
        "tasks": [task_dict(t, by_task.get(t.id, [])) for t in tasks],
        "jobs": [job_dict(j, metrics.get(j.id)) for j in jobs],
        "lessons": [lesson_dict(row) for row in lessons],
        "keys": {
            "text": text_provider(),
            "video": video_ready(),
            "remotion": remotion_ready(),
            "zernio": bool(api_keys_for(business)),
            "accounts": _account_status(business),
            "zernio_accounts": slot_views(business),
        },
        "server_today": datetime.now(timezone.utc).date().isoformat(),
        "agents": [
            {"id": row.id, "name": row.name, "kind": row.kind or "business", "active": row.id == business.id}
            for row in businesses_for(db, business.owner_user_id)
        ],
    }


def _stored_prompts(raw) -> list[dict]:
    prompts: list[dict] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        text = str(item.get("prompt") or "").strip()
        if not text:
            continue
        kind = str(item.get("kind") or "resource").lower()
        if kind not in {"image", "video", "resource"}:
            kind = "resource"
        prompts.append(
            {
                "id": str(item.get("id") or new_id()),
                "kind": kind,
                "title": str(item.get("title") or kind.title())[:160],
                "prompt": text[:3000],
            }
        )
    return prompts


def _stored_steps(raw) -> list[dict]:
    steps: list[dict] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        steps.append(
            {
                "id": str(item.get("id") or new_id()),
                "kind": "content" if item.get("kind") == "content" else "work",
                "title": title[:160],
                "detail": str(item.get("detail") or "")[:1500],
                "status": "done" if item.get("status") == "done" else "open",
            }
        )
    return steps


def add_idea(db: Session, week: StrategyWeek, payload: dict) -> StrategyIdea:
    row = StrategyIdea(
        id=new_id(),
        week_id=week.id,
        business_id=week.business_id,
        package_id=payload.get("package_id"),
        title=payload["title"],
        objective=payload.get("objective") or "awareness",
        audience=payload.get("audience") or "",
        concept=payload.get("concept") or "",
        hook=payload.get("hook") or "",
        storyline=payload.get("storyline") or "",
        visual_direction=payload.get("visual_direction") or "",
        caption=payload.get("caption") or "",
        hashtags=payload.get("hashtags") or "",
        call_to_action=payload.get("call_to_action") or "",
        platforms=payload.get("platforms") or [],
        suggested_day=payload.get("suggested_day") or "",
        why=payload.get("why") or "",
        brief=payload.get("brief") or "",
        steps=_stored_steps(payload.get("steps")),
        prompts=_stored_prompts(payload.get("prompts")),
        status="proposed",
        decision_note="",
        score=None,
        score_note="",
        created_at=datetime.now(timezone.utc),
    )
    db.add(row)
    return row


def find_owned_idea(db: Session, business_id: str, idea_id: str) -> StrategyIdea:
    row = (
        db.query(StrategyIdea)
        .filter(StrategyIdea.id == idea_id, StrategyIdea.business_id == business_id)
        .one_or_none()
    )
    if row is None:
        raise LookupError("Idea not found")
    return row


def find_owned_task(db: Session, business_id: str, task_id: str) -> ContentTask:
    row = (
        db.query(ContentTask)
        .filter(ContentTask.id == task_id, ContentTask.business_id == business_id)
        .one_or_none()
    )
    if row is None:
        raise LookupError("Task not found")
    return row


def find_owned_version(db: Session, business_id: str, version_id: str) -> tuple[ContentVersion, ContentTask]:
    version = db.query(ContentVersion).filter(ContentVersion.id == version_id).one_or_none()
    if version is None:
        raise LookupError("Version not found")
    task = find_owned_task(db, business_id, version.task_id)
    return version, task


def next_version_no(db: Session, task_id: str) -> int:
    current = (
        db.query(ContentVersion)
        .filter(ContentVersion.task_id == task_id)
        .order_by(ContentVersion.version_no.desc())
        .first()
    )
    return 1 if current is None else current.version_no + 1


def week_exists(db: Session, business_id: str, week_of: date) -> StrategyWeek | None:
    return (
        db.query(StrategyWeek)
        .filter(StrategyWeek.business_id == business_id, StrategyWeek.week_of == week_of)
        .one_or_none()
    )
