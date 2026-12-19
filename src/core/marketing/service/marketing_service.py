from __future__ import annotations

import asyncio
import os
import threading
from datetime import date, datetime, timezone

import httpx
from loguru import logger
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.marketing.llm import complete, parse_json_array, remotion_ready, text_provider, video_ready
from core.marketing.service.columns import ensure_flow_columns
from core.marketing.model.marketing import (
    CatalogItem,
    ContentTask,
    StrategyIdea,
    ContentVersion,
    MarketingBusiness,
    MarketingLesson,
    MetricSnapshot,
    PublishJob,
)
from core.marketing.planner import deterministic_ideas, deterministic_personal_ideas, sanitize_model_ideas
from core.marketing.seed import GIFTMO_PROFILE, OLD_PERSONAL_DESCRIPTION, PERSONAL_PROFILE
from core.marketing.service.records import (
    add_idea,
    catalog_for,
    find_owned_idea,
    find_owned_task,
    find_owned_version,
    lessons_for,
    new_id,
    next_version_no,
    owned_business,
    package_dict,
    require_business,
    week_exists,
    workspace_payload,
)
from utilities.dbconfig import SessionLocal

ZERNIO_PLATFORMS = ("instagram", "tiktok", "youtube")

_SECTION_KEYS = (
    "overview",
    "description",
    "setting & visual direction",
    "characters & cast",
    "script / dialogue",
    "beats",
    "product showcase",
    "video generation prompt",
    "caption",
)


def _section_key(line: str) -> str:
    key = line.strip().lower().split("(", 1)[0].strip().rstrip(":").strip()
    for known in _SECTION_KEYS:
        if key == known or key.startswith(known):
            return known
    return ""


def _note_sections(note: str) -> dict[str, str]:
    sections: dict[str, list[str]] = {}
    current = ""
    for line in note.splitlines():
        key = _section_key(line)
        if key:
            current = key
            sections.setdefault(current, [])
            continue
        if current:
            sections[current].append(line)
    return {key: "\n".join(lines).strip() for key, lines in sections.items()}


def _labeled_value(note: str, label: str) -> str:
    prefix = label.lower() + ":"
    for line in note.splitlines():
        if line.strip().lower().startswith(prefix):
            return line.split(":", 1)[1].strip()
    return ""


def _caption_text(block: str) -> str:
    paragraphs = [part.strip() for part in block.split("\n\n") if part.strip()]
    for paragraph in paragraphs:
        if "#" not in paragraph:
            continue
        lines = [
            line.strip()
            for line in paragraph.splitlines()
            if line.strip() and "suggested caption" not in line.lower() and not line.lower().startswith("not included")
        ]
        if lines:
            return "\n".join(lines)
    return ""


class MarketingService:
    def __init__(self, db: Session):
        self.db = db

    def ensure(self, owner_user_id: str) -> MarketingBusiness:
        ensure_flow_columns()
        existing = owned_business(self.db, owner_user_id)
        if existing:
            return existing
        business = MarketingBusiness(
            id=new_id(),
            owner_user_id=owner_user_id,
            social_accounts={},
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            **GIFTMO_PROFILE,
        )
        self.db.add(business)
        self.db.commit()
        self.db.refresh(business)
        return business

    def _sync_shop(self, business: MarketingBusiness) -> None:
        try:
            from core.marketing.shop_catalog import sync_giftmo_catalog

            sync_giftmo_catalog(self.db, business)
        except Exception as exc:
            logger.warning("[MARKETING] GiftMo shop sync failed: {}", exc)

    def workspace(self, owner_user_id: str, *, sync: bool = True) -> dict:
        business = self.ensure(owner_user_id)
        if (business.kind or "business") == "personal":
            self._refresh_personal_profile(business)
        else:
            self._sync_shop(business)
        if sync:
            try:
                from core.marketing.zernio_accounts import api_keys_for
                from core.marketing.zernio_posts import sync_posts

                sync_posts(self.db, business.id, api_keys_for(business))
            except Exception as exc:
                logger.warning("[MARKETING] Post status refresh failed: {}", exc)
        return workspace_payload(self.db, business)

    def _refresh_personal_profile(self, business: MarketingBusiness) -> None:
        current = (business.description or "").strip()
        if current and current != OLD_PERSONAL_DESCRIPTION:
            return
        for key, value in PERSONAL_PROFILE.items():
            setattr(business, key, value)
        business.updated_at = datetime.now(timezone.utc)
        self.db.commit()

    def open_personal(self, owner_user_id: str) -> dict:
        self.ensure(owner_user_id)
        from core.marketing.service.records import businesses_for

        rows = businesses_for(self.db, owner_user_id)
        personal = next((row for row in rows if (row.kind or "") == "personal"), None)
        if personal is None:
            personal = MarketingBusiness(
                id=new_id(),
                owner_user_id=owner_user_id,
                kind="personal",
                active=False,
                social_accounts={},
                content_source="human",
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                **PERSONAL_PROFILE,
            )
            self.db.add(personal)
            self.db.flush()
            rows.append(personal)
        for row in rows:
            row.active = row.id == personal.id
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise ValueError("The other agent could not be opened. Try again in a moment.") from None
        return self.workspace(owner_user_id)

    def activate_agent(self, owner_user_id: str, agent_id: str) -> dict:
        from core.marketing.service.records import businesses_for

        rows = businesses_for(self.db, owner_user_id)
        target = next((row for row in rows if row.id == agent_id), None)
        if target is None:
            raise LookupError("That flow was not found")
        for row in rows:
            row.active = row.id == target.id
        self.db.commit()
        return self.workspace(owner_user_id)

    def analytics(self, owner_user_id: str) -> dict:
        from datetime import datetime as dt

        from core.marketing.zernio_accounts import api_keys_for
        from core.marketing.zernio_posts import analytics_posts, remember_metrics, sync_posts

        business = require_business(self.db, owner_user_id)
        keys = api_keys_for(business)
        sync_posts(self.db, business.id, keys)
        remote = analytics_posts(keys)
        jobs = (
            self.db.query(PublishJob)
            .filter(PublishJob.business_id == business.id)
            .order_by(PublishJob.created_at.desc())
            .all()
        )
        by_key = {(job.zernio_post_id, job.platform): job for job in jobs}
        rows = []
        seen: set[tuple[str, str]] = set()
        for item in remote:
            job = by_key.get((item["post_id"], item["platform"]))
            if job is not None:
                remember_metrics(self.db, job, item)
                seen.add((job.zernio_post_id, job.platform))
            post_key = (
                f"{item['post_id']}:{item['platform']}"
                if item.get("post_id")
                else f"url:{item['platform']}:{item.get('url') or item.get('published_at')}"
            )
            rows.append(
                {
                    "id": post_key,
                    "platform": item["platform"],
                    "status": item["status"] or (job.status if job else ""),
                    "url": item["url"] or (job.public_url if job else ""),
                    "views": item["views"],
                    "likes": item["likes"],
                    "comments": item["comments"],
                    "shares": item["shares"],
                    "published_at": item["published_at"],
                    "note": job.error if job else "",
                }
            )
        for job in jobs:
            if (job.zernio_post_id, job.platform) in seen:
                continue
            if job.status == "skipped":
                continue
            post_key = f"{job.zernio_post_id}:{job.platform}" if job.zernio_post_id else f"job:{job.id}"
            rows.append(
                {
                    "id": post_key,
                    "platform": job.platform,
                    "status": job.status,
                    "url": job.public_url or "",
                    "views": None,
                    "likes": None,
                    "comments": None,
                    "shares": None,
                    "published_at": job.created_at.isoformat() if job.created_at else "",
                    "note": job.error or "",
                }
            )
        hidden = {str(item) for item in (business.dismissed_posts or [])}
        rows = [row for row in rows if row.get("id") not in hidden]
        self.db.commit()
        return {"posts": rows, "refreshed_at": dt.now(timezone.utc).isoformat()}

    def clear_analytics_post(self, owner_user_id: str, post_id: str) -> dict:
        from sqlalchemy.orm.attributes import flag_modified

        business = require_business(self.db, owner_user_id)
        key = (post_id or "").strip()
        if not key:
            raise ValueError("Choose a post to clear")
        current = [str(item) for item in (business.dismissed_posts or [])]
        if key not in current:
            current.append(key)
        business.dismissed_posts = current[-200:]
        flag_modified(business, "dismissed_posts")
        self.db.commit()
        return self.analytics(owner_user_id)

    def connect_zernio(self, owner_user_id: str, api_key: str) -> dict:
        from core.marketing.zernio_accounts import connect_key

        business = require_business(self.db, owner_user_id)
        connect_key(business, api_key)
        self.db.commit()
        return self.workspace(owner_user_id)

    def disconnect_zernio(self, owner_user_id: str, index: int) -> dict:
        from core.marketing.zernio_accounts import remove_key

        business = require_business(self.db, owner_user_id)
        remove_key(business, index)
        self.db.commit()
        return self.workspace(owner_user_id)

    def update_business(self, owner_user_id: str, fields: dict) -> dict:
        business = require_business(self.db, owner_user_id)
        allowed = {
            "name",
            "market",
            "store_url",
            "tagline",
            "description",
            "voice",
            "audience",
            "objectives",
            "restrictions",
            "social_accounts",
        }
        for key, value in fields.items():
            if key in allowed and value is not None:
                setattr(business, key, value)
        if "gate_generation" in fields and fields["gate_generation"] is not None:
            business.gate_generation = bool(fields["gate_generation"])
        if "gate_posting" in fields and fields["gate_posting"] is not None:
            business.gate_posting = bool(fields["gate_posting"])
        if "gate_generation" in fields or "gate_posting" in fields:
            both_off = not business.gate_generation and not business.gate_posting
            business.flow_mode = "autonomous" if both_off else "gates"
        elif "flow_mode" in fields and fields["flow_mode"] is not None:
            mode = str(fields["flow_mode"])
            if mode == "autonomous":
                business.flow_mode = "autonomous"
                business.gate_generation = False
                business.gate_posting = False
            elif mode == "gates":
                business.flow_mode = "gates"
                business.gate_generation = True
                business.gate_posting = True
            else:
                raise ValueError("Choose autonomous or human gates")
        if "content_source" in fields and fields["content_source"] is not None:
            source = str(fields["content_source"])
            if source == "ai":
                source = "remotion"
            if source not in {"remotion", "veo", "human"}:
                raise ValueError("Choose a Remotion animation, the video API, or a person")
            business.content_source = source
        if "strategy_count" in fields and fields["strategy_count"] is not None:
            count = int(fields["strategy_count"])
            if count < 1 or count > 8:
                raise ValueError("Ask for between 1 and 8 strategies")
            business.strategy_count = count
        if "trigger_weekday" in fields and fields["trigger_weekday"] is not None:
            weekday = int(fields["trigger_weekday"])
            if weekday < 0 or weekday > 6:
                raise ValueError("Pick a day of the week")
            business.trigger_weekday = weekday
        if "trigger_hour" in fields and fields["trigger_hour"] is not None:
            hour = int(fields["trigger_hour"])
            if hour < 0 or hour > 23:
                raise ValueError("Pick an hour from 0 to 23")
            business.trigger_hour = hour
        if "trigger_minute" in fields and fields["trigger_minute"] is not None:
            minute = int(fields["trigger_minute"])
            if minute < 0 or minute > 59:
                raise ValueError("Pick a minute from 0 to 59")
            business.trigger_minute = minute
        if "sms_phone" in fields and fields["sms_phone"] is not None:
            business.sms_phone = str(fields["sms_phone"]).strip()[:30]
        business.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        return self.workspace(owner_user_id)

    def add_package(self, owner_user_id: str, fields: dict) -> dict:
        business = require_business(self.db, owner_user_id)
        self.db.add(
            CatalogItem(
                id=new_id(),
                business_id=business.id,
                name=fields["name"].strip(),
                category_code=(fields.get("category_code") or "").strip(),
                level=(fields.get("level") or "").strip(),
                description=(fields.get("description") or "").strip(),
                contents=(fields.get("contents") or "").strip(),
                audience=(fields.get("audience") or "").strip(),
                price_ghs=fields.get("price_ghs"),
                photo_url=(fields.get("photo_url") or "").strip(),
                available=bool(fields.get("available")),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
        )
        self.db.commit()
        return self.workspace(owner_user_id)

    def update_package(self, owner_user_id: str, package_id: str, fields: dict) -> dict:
        business = require_business(self.db, owner_user_id)
        item = (
            self.db.query(CatalogItem)
            .filter(CatalogItem.id == package_id, CatalogItem.business_id == business.id)
            .one_or_none()
        )
        if item is None:
            raise LookupError("Package not found")
        for key in (
            "name",
            "category_code",
            "level",
            "description",
            "contents",
            "audience",
            "photo_url",
        ):
            if fields.get(key) is not None:
                setattr(item, key, str(fields[key]).strip())
        if "price_ghs" in fields:
            item.price_ghs = fields["price_ghs"]
        if fields.get("available") is not None:
            item.available = bool(fields["available"])
        item.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        return self.workspace(owner_user_id)

    def delete_package(self, owner_user_id: str, package_id: str) -> dict:
        business = require_business(self.db, owner_user_id)
        item = (
            self.db.query(CatalogItem)
            .filter(CatalogItem.id == package_id, CatalogItem.business_id == business.id)
            .one_or_none()
        )
        if item is None:
            raise LookupError("Package not found")
        self.db.delete(item)
        self.db.commit()
        return self.workspace(owner_user_id)

    def run_strategy(
        self,
        owner_user_id: str,
        *,
        week_of: date | None = None,
        owner_note: str = "",
        replace: bool = False,
    ) -> dict:
        business = require_business(self.db, owner_user_id)
        week_of = week_of or datetime.now(timezone.utc).date()
        note = (owner_note or "").strip()[:4000]
        existing = week_exists(self.db, business.id, week_of)
        if existing and not note and not replace:
            return self.workspace(owner_user_id)

        packages = [package_dict(p) for p in catalog_for(self.db, business.id)]
        lesson_rows = lessons_for(self.db, business.id, limit=8)
        lessons = [row.body for row in lesson_rows]
        history = self._post_history(business.id)
        ideas, source = self._ideas(business, packages, lessons, week_of, history, note)
        from core.marketing.model.marketing import StrategyWeek

        if existing:
            week = existing
            week.source = source
            week.owner_note = note
        else:
            week = StrategyWeek(
                id=new_id(),
                business_id=business.id,
                week_of=week_of,
                source=source,
                owner_note=note,
                created_at=datetime.now(timezone.utc),
            )
            self.db.add(week)
            self.db.flush()
        for idea in ideas:
            add_idea(self.db, week, idea)
        created = True
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            created = False
        if created:
            self._after_strategy(owner_user_id)
        return self.workspace(owner_user_id)

    def add_owner_strategy(self, owner_user_id: str, fields: dict) -> dict:
        business = require_business(self.db, owner_user_id)
        note = str(fields.get("note") or "").strip()
        if len(note) < 20:
            raise ValueError("Write a bit more about the strategy you want. A few sentences is enough.")
        packages = [package_dict(item) for item in catalog_for(self.db, business.id)]
        shaped = self._shape_owner_note(business, note[:8000], packages) or self._strategy_from_note(note[:8000])
        payload = shaped
        week_of = datetime.now(timezone.utc).date()
        week = week_exists(self.db, business.id, week_of)
        if week is None:
            from core.marketing.model.marketing import StrategyWeek

            week = StrategyWeek(
                id=new_id(),
                business_id=business.id,
                week_of=week_of,
                source="owner",
                owner_note="",
                created_at=datetime.now(timezone.utc),
            )
            self.db.add(week)
            self.db.flush()
        idea = add_idea(self.db, week, payload)
        idea.status = "approved"
        self.db.commit()
        self.open_task(owner_user_id, idea.id, "human", "You")
        return self.workspace(owner_user_id)

    def decide_idea(self, owner_user_id: str, idea_id: str, action: str, note: str) -> dict:
        business = require_business(self.db, owner_user_id)
        idea = find_owned_idea(self.db, business.id, idea_id)
        if action not in {"approve", "reject"}:
            raise ValueError("Choose approve or reject")
        if idea.status not in {"proposed", "approved", "rejected"}:
            raise ValueError("This idea can no longer be changed")
        idea.status = "approved" if action == "approve" else "rejected"
        idea.decision_note = (note or "").strip()
        self.db.commit()
        if action == "approve":
            self._open_configured_task(owner_user_id, idea.id)
        return self.workspace(owner_user_id)

    def delete_idea(self, owner_user_id: str, idea_id: str) -> dict:
        business = require_business(self.db, owner_user_id)
        idea = find_owned_idea(self.db, business.id, idea_id)
        tasks = (
            self.db.query(ContentTask)
            .filter(ContentTask.idea_id == idea.id, ContentTask.business_id == business.id)
            .all()
        )
        task_ids = [task.id for task in tasks]
        versions = (
            self.db.query(ContentVersion).filter(ContentVersion.task_id.in_(task_ids)).all()
            if task_ids
            else []
        )
        version_ids = [version.id for version in versions]
        jobs = (
            self.db.query(PublishJob).filter(PublishJob.version_id.in_(version_ids)).all()
            if version_ids
            else []
        )
        job_ids = [job.id for job in jobs]
        if job_ids:
            self.db.query(MetricSnapshot).filter(MetricSnapshot.job_id.in_(job_ids)).delete(synchronize_session=False)
            self.db.query(PublishJob).filter(PublishJob.id.in_(job_ids)).delete(synchronize_session=False)
        if version_ids:
            self.db.query(ContentVersion).filter(ContentVersion.id.in_(version_ids)).delete(synchronize_session=False)
        if task_ids:
            self.db.query(ContentTask).filter(ContentTask.id.in_(task_ids)).delete(synchronize_session=False)
        self.db.delete(idea)
        self.db.commit()
        return self.workspace(owner_user_id)

    def open_task(self, owner_user_id: str, idea_id: str, path: str, assignee: str) -> dict:
        business = require_business(self.db, owner_user_id)
        idea = find_owned_idea(self.db, business.id, idea_id)
        if idea.status != "approved":
            raise ValueError("Approve the idea before production")
        if path not in {"ai", "human", "remotion", "veo"}:
            raise ValueError("Choose Remotion, the video API, or a person")
        engine = path
        if path == "ai":
            engine = self._content_source(business)
        if engine == "human":
            path = "human"
        else:
            path = "ai"
            engine = engine if engine in {"remotion", "veo"} else "remotion"
        existing = (
            self.db.query(ContentTask)
            .filter(ContentTask.idea_id == idea.id, ContentTask.status.notin_(["rejected", "failed"]))
            .first()
        )
        if existing:
            raise ValueError("This idea already has a production task")
        task = ContentTask(
            id=new_id(),
            idea_id=idea.id,
            business_id=business.id,
            path=path,
            assignee=(assignee or "").strip(),
            status="assigned" if path == "human" else "in_production",
            script="",
            storyboard="",
            error="",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        self.db.add(task)
        self.db.commit()
        if path == "ai":
            self._start_ai(
                task.id,
                owner_user_id,
                business.tagline or "",
                business.restrictions or "",
                idea.storyline or "",
                idea.visual_direction or "",
                idea.caption or "",
                idea.hook or "",
                idea.title or "",
                engine,
            )
        return self.workspace(owner_user_id)

    def submit_video(self, owner_user_id: str, task_id: str, video_url: str, caption: str) -> dict:
        business = require_business(self.db, owner_user_id)
        task = find_owned_task(self.db, business.id, task_id)
        url = (video_url or "").strip()
        if not url.startswith("https://"):
            raise ValueError("The video must be a public https URL")
        idea = find_owned_idea(self.db, business.id, task.idea_id)
        version_id = new_id()
        self.db.add(
            ContentVersion(
                id=version_id,
                task_id=task.id,
                version_no=next_version_no(self.db, task.id),
                video_url=url,
                caption=(caption or idea.caption or "").strip(),
                source="human" if task.path == "human" else "ai",
                review_status="pending",
                review_note="",
                created_at=datetime.now(timezone.utc),
            )
        )
        task.status = "in_review"
        task.error = ""
        task.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self._continue_cut(owner_user_id, version_id)
        return self.workspace(owner_user_id)

    def review_version(self, owner_user_id: str, version_id: str, action: str, note: str, caption: str | None) -> dict:
        business = require_business(self.db, owner_user_id)
        version, task = find_owned_version(self.db, business.id, version_id)
        if action not in {"approve", "revision", "reject"}:
            raise ValueError("Choose approve, revision, or reject")
        if caption is not None and caption.strip():
            version.caption = caption.strip()
        version.review_note = (note or "").strip()
        if action == "approve":
            if not version.video_url.startswith("https://"):
                raise ValueError("Approve a version that has a public video URL")
            version.review_status = "approved"
            task.status = "approved"
        elif action == "revision":
            version.review_status = "revision"
            task.status = "revision_requested"
        else:
            version.review_status = "rejected"
            task.status = "rejected"
        task.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        return self.workspace(owner_user_id)

    def publish_version(self, owner_user_id: str, version_id: str, publish_now: bool) -> dict:
        business = require_business(self.db, owner_user_id)
        version, task = find_owned_version(self.db, business.id, version_id)
        if version.review_status != "approved":
            raise ValueError("Publish only an approved video")
        idea = find_owned_idea(self.db, business.id, task.idea_id)
        from core.marketing.zernio_accounts import account_map, api_keys_for

        keys = api_keys_for(business)
        content = " ".join(part for part in [version.caption, idea.hashtags] if part).strip()
        posts: list[tuple[str, list[tuple[str, str]]]] = []
        covered: set[str] = set()
        for key in keys:
            connected = account_map(key)
            targets = [(platform, connected[platform]) for platform in ZERNIO_PLATFORMS if platform in connected]
            for platform, _account in targets:
                covered.add(platform)
            if targets:
                posts.append((key, targets))
        skipped = [
            (platform, f"{platform.title()} is not connected on this agent's Zernio accounts.")
            for platform in ZERNIO_PLATFORMS
            if platform not in covered
        ]

        shared_error = ""
        if not keys:
            shared_error = "Connect a Zernio account for this agent before posting."

        video_url = version.video_url
        if posts:
            from core.marketing.video_publish import ensure_public_mp4

            video_url = ensure_public_mp4(version.id, version.video_url)

        self.db.query(PublishJob).filter(
            PublishJob.version_id == version.id,
            PublishJob.status.in_(["needs_setup", "skipped", "failed"]),
        ).delete(synchronize_session=False)

        any_posted = False
        if keys:
            for key, targets in posts:
                zernio_id, public_by_platform, error = self._zernio_post(
                    content=content,
                    video_url=video_url,
                    targets=targets,
                    publish_now=publish_now,
                    title=idea.title,
                    api_key=key,
                )
                if error and not shared_error:
                    shared_error = error
                for platform, _account in targets:
                    status = "failed"
                    job_error = error
                    url = public_by_platform.get(platform, "")
                    if not error and (url or zernio_id):
                        status = "published" if publish_now else "scheduled"
                        job_error = ""
                        any_posted = True
                    self.db.add(
                        PublishJob(
                            id=new_id(),
                            version_id=version.id,
                            business_id=business.id,
                            platform=platform,
                            status=status,
                            zernio_post_id=zernio_id,
                            public_url=url,
                            error=job_error,
                            created_at=datetime.now(timezone.utc),
                        )
                    )
        for platform, reason in skipped:
            self.db.add(
                PublishJob(
                    id=new_id(),
                    version_id=version.id,
                    business_id=business.id,
                    platform=platform[:40],
                    status="skipped",
                    zernio_post_id="",
                    public_url="",
                    error=reason if keys else shared_error,
                    created_at=datetime.now(timezone.utc),
                )
            )
        if any_posted:
            task.status = "published" if publish_now else "scheduled"
        elif not posts:
            task.status = "approved"
        task.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        return self.workspace(owner_user_id)

    def record_metrics(self, owner_user_id: str, job_id: str, fields: dict) -> dict:
        business = require_business(self.db, owner_user_id)
        job = (
            self.db.query(PublishJob)
            .filter(PublishJob.id == job_id, PublishJob.business_id == business.id)
            .one_or_none()
        )
        if job is None:
            raise LookupError("Publish job not found")
        self.db.add(
            MetricSnapshot(
                id=new_id(),
                job_id=job.id,
                views=fields.get("views"),
                likes=fields.get("likes"),
                comments=fields.get("comments"),
                shares=fields.get("shares"),
                saves=fields.get("saves"),
                clicks=fields.get("clicks"),
                enquiries=fields.get("enquiries"),
                pulled_at=datetime.now(timezone.utc),
            )
        )
        self.db.commit()
        return self.workspace(owner_user_id)

    def write_lesson(self, owner_user_id: str) -> dict:
        business = require_business(self.db, owner_user_id)
        jobs = (
            self.db.query(PublishJob)
            .filter(PublishJob.business_id == business.id)
            .all()
        )
        from core.marketing.service.records import latest_metrics

        metrics = latest_metrics(self.db, [job.id for job in jobs])
        lines = []
        for job in jobs:
            snap = metrics.get(job.id)
            if snap is None:
                continue
            lines.append(
                f"{job.platform} status {job.status}: views={snap.views} likes={snap.likes} "
                f"saves={snap.saves} clicks={snap.clicks} enquiries={snap.enquiries}"
            )
        if not lines:
            body = "No post metrics have been recorded yet. Leave the numbers blank rather than guessing."
        else:
            prompt = "\n".join(lines)
            drafted = None
            if text_provider() != "none":
                try:
                    drafted = complete(
                        "Write one short lesson for next week's GiftMo posts. Use only the numbers given. Do not invent a winner if the numbers are empty.",
                        prompt,
                        max_tokens=300,
                    )
                except Exception as exc:
                    logger.warning("[MARKETING] Lesson model failed: {}", exc)
            body = (drafted or "Recorded results:\n" + prompt).strip()
        self.db.add(
            MarketingLesson(
                id=new_id(),
                business_id=business.id,
                body=body[:2000],
                created_at=datetime.now(timezone.utc),
            )
        )
        self.db.commit()
        return self.workspace(owner_user_id)

    def _content_source(self, business: MarketingBusiness) -> str:
        source = business.content_source or "remotion"
        if source == "ai":
            return "remotion"
        if source in {"remotion", "veo", "human"}:
            return source
        return "remotion"

    def _strategy_count(self, business: MarketingBusiness) -> int:
        try:
            count = int(business.strategy_count or 3)
        except (TypeError, ValueError):
            count = 3
        return max(1, min(8, count))

    def _gate_generation(self, business: MarketingBusiness) -> bool:
        if business.gate_generation is None:
            return (business.flow_mode or "gates") != "autonomous"
        return bool(business.gate_generation)

    def _gate_posting(self, business: MarketingBusiness) -> bool:
        if business.gate_posting is None:
            return (business.flow_mode or "gates") != "autonomous"
        return bool(business.gate_posting)

    def score_idea(self, owner_user_id: str, idea_id: str, score: int, note: str = "") -> dict:
        business = require_business(self.db, owner_user_id)
        idea = find_owned_idea(self.db, business.id, idea_id)
        if score < 1 or score > 5:
            raise ValueError("Score the strategy from 1 to 5")
        idea.score = score
        idea.score_note = (note or "").strip()[:500]
        self.db.commit()
        return self.workspace(owner_user_id)

    def _strategy_library(self, business_id: str) -> str:
        from core.marketing.service.records import ideas_for_business, jobs_for, latest_metrics, tasks_for, versions_for

        ideas = ideas_for_business(self.db, business_id)
        if not ideas:
            return "No kept strategies yet. Do not invent past results."
        tasks = tasks_for(self.db, business_id)
        versions = versions_for(self.db, [task.id for task in tasks])
        jobs = jobs_for(self.db, business_id)
        metrics = latest_metrics(self.db, [job.id for job in jobs])
        tasks_by_idea: dict[str, list] = {}
        for task in tasks:
            tasks_by_idea.setdefault(task.idea_id, []).append(task)
        versions_by_task: dict[str, list[str]] = {}
        for version in versions:
            versions_by_task.setdefault(version.task_id, []).append(version.id)
        jobs_by_version: dict[str, list] = {}
        for job in jobs:
            jobs_by_version.setdefault(job.version_id, []).append(job)
        ranked = sorted(ideas, key=lambda idea: (idea.score is None, -(idea.score or 0)))
        executed: list[str] = []
        drafted: list[str] = []
        done_status = {"in_review", "approved", "published", "scheduled", "revision_requested"}
        for idea in ranked[:24]:
            views = likes = comments = 0
            posts: list[str] = []
            ran = False
            for task in tasks_by_idea.get(idea.id, []):
                if task.status in done_status or versions_by_task.get(task.id):
                    ran = True
                for version_id in versions_by_task.get(task.id, []):
                    for job in jobs_by_version.get(version_id, []):
                        snap = metrics.get(job.id)
                        if snap is not None:
                            views += snap.views or 0
                            likes += snap.likes or 0
                            comments += snap.comments or 0
                        posts.append(f"{job.platform}:{job.status}")
            score = f"{idea.score}/5" if idea.score else "unscored"
            note = f" Note: {(idea.score_note or '')[:160]}" if idea.score_note else ""
            line = (
                f"- score {score} | {idea.status} | {idea.title} | hook: {(idea.hook or '')[:140]} | "
                f"story: {(idea.storyline or idea.concept or '')[:220]} | {idea.objective} "
                f"Result: views={views} likes={likes} comments={comments} posts={', '.join(posts) or 'none'}.{note}"
            )
            (executed if ran else drafted).append(line)
        return (
            "Executed strategies. The next ideas must follow these, with a different video each time.\n"
            + ("\n".join(executed) if executed else "None have been made into a video yet.")
            + "\n\nCreated but not executed. Do not repeat these titles, hooks, or storylines.\n"
            + ("\n".join(drafted) if drafted else "None.")
        )

    def _blocked_phrases(self, business_id: str) -> list[str]:
        from core.marketing.service.records import ideas_for_business

        phrases: list[str] = []
        for idea in ideas_for_business(self.db, business_id):
            if idea.title:
                phrases.append(idea.title)
            if idea.hook:
                phrases.append(idea.hook)
        return phrases

    def _open_configured_task(self, owner_user_id: str, idea_id: str) -> None:
        business = require_business(self.db, owner_user_id)
        path = self._content_source(business)
        try:
            self.open_task(owner_user_id, idea_id, path, "Creator" if path == "human" else "")
        except ValueError as exc:
            logger.info("[MARKETING] Production not opened for {}: {}", idea_id, exc)
            return
        if path == "human":
            idea = find_owned_idea(self.db, business.id, idea_id)
            self._sms_once(
                business,
                f"human:{idea.id}",
                f"Viin needs your video. Upload it: https://viin.app/dashboard/strategies/{idea.id}",
            )

    def _after_strategy(self, owner_user_id: str) -> None:
        from core.marketing.service.records import ideas_for_week, latest_week

        business = require_business(self.db, owner_user_id)
        week = latest_week(self.db, business.id)
        if week is None:
            return
        ideas = [idea for idea in ideas_for_week(self.db, week.id) if idea.status == "proposed"]
        if not ideas:
            return
        if not self._gate_generation(business):
            for idea in ideas:
                self.decide_idea(owner_user_id, idea.id, "approve", "Generation gate is off")
            return
        self._sms_once(
            business,
            f"strategy:{week.id}:{ideas[0].id}",
            f"Viin planned {len(ideas)} strategies. Approve before they are made: https://viin.app/dashboard",
        )

    def _continue_cut(self, owner_user_id: str, version_id: str) -> None:
        business = require_business(self.db, owner_user_id)
        version, _task = find_owned_version(self.db, business.id, version_id)
        if version.review_status != "pending":
            return
        if not self._gate_posting(business):
            if not str(version.video_url).startswith("https://"):
                return
            already = (
                self.db.query(PublishJob).filter(PublishJob.version_id == version.id).count()
            )
            if already:
                return
            try:
                self.review_version(owner_user_id, version.id, "approve", "Posting gate is off", None)
                self.publish_version(owner_user_id, version.id, True)
            except Exception as exc:
                logger.warning("[MARKETING] Autonomous publish failed: {}", exc)
                task = find_owned_task(self.db, business.id, version.task_id)
                task.error = str(exc)[:500]
                task.updated_at = datetime.now(timezone.utc)
                self.db.commit()
            return
        self._sms_once(
            business,
            f"review:{version.id}",
            "A video is ready. Review it before it posts: https://viin.app/dashboard",
        )

    def _sms_once(self, business: MarketingBusiness, key: str, message: str) -> None:
        from core.marketing.service.records import notify_phone_for
        from core.moolre.service.moolreservice import MoolreSMSService

        state = dict(business.notice_state or {})
        sent = [str(item) for item in (state.get("sent") or [])]
        if key in sent:
            return
        phone = notify_phone_for(self.db, business)
        if not phone:
            logger.warning("[MARKETING] Approval SMS skipped, no phone on the account")
            return
        try:
            result = MoolreSMSService().send_sms(phone, message[:160])
        except Exception as exc:
            logger.warning("[MARKETING] Approval SMS failed: {}", exc)
            return
        if not result.get("success"):
            logger.warning("[MARKETING] Approval SMS rejected: {}", result.get("error"))
            return
        sent.append(key)
        state["sent"] = sent[-40:]
        business.notice_state = state
        business.updated_at = datetime.now(timezone.utc)
        self.db.commit()

    def _post_history(self, business_id: str) -> str:
        from core.marketing.service.records import jobs_for, latest_metrics

        jobs = jobs_for(self.db, business_id)[:12]
        if not jobs:
            return "No posts have been published yet. Do not invent results."
        metrics = latest_metrics(self.db, [job.id for job in jobs])
        versions = {
            row.id: row
            for row in self.db.query(ContentVersion).filter(ContentVersion.id.in_([job.version_id for job in jobs])).all()
        }
        lines = []
        for job in jobs:
            version = versions.get(job.version_id)
            snap = metrics.get(job.id)
            caption = (version.caption if version else "")[:180]
            if snap is None:
                numbers = "no metrics recorded"
            else:
                numbers = (
                    f"views={snap.views} likes={snap.likes} comments={snap.comments} "
                    f"saves={snap.saves} clicks={snap.clicks} enquiries={snap.enquiries}"
                )
            lines.append(
                f"{job.platform} {job.status}: {numbers}. Caption: {caption or '(none)'}."
                + (f" Error: {job.error[:120]}" if job.error else "")
            )
        return "\n".join(lines)

    def _shape_owner_note(self, business: MarketingBusiness, note: str, packages: list[dict]) -> dict | None:
        if text_provider() == "none":
            raise ValueError("Viin cannot shape a strategy until a language model is configured.")
        personal = (business.kind or "business") == "personal"
        allowed = {item["id"] for item in packages if item.get("available") and item.get("id")}
        in_stock = [
            {
                "id": item["id"],
                "name": item["name"],
                "contents": item["contents"],
                "price_ghs": item["price_ghs"],
            }
            for item in packages
            if item.get("available")
        ]
        if personal:
            system = (
                "You shape one strategy for a personal tech channel. The owner films the video. "
                "Return only a JSON array with exactly one object. "
                "Keep every fact the owner wrote. Do not replace their idea with a different one. "
                "Fill the gaps so the strategy matches the channel's usual structure: a brief, the video, "
                "the work around it, and prompts a person can film from. "
                "Do not invent a product, a sponsor, a price, a gift package, or a view count. "
                "platforms may only be instagram, tiktok, and youtube. "
                f"Restrictions: {business.restrictions}"
            )
            context = (
                f"Channel: {business.name}\n"
                f"Description: {business.description}\n"
                f"Voice: {business.voice}\n"
                f"Audience: {business.audience}\n"
                f"Objectives: {business.objectives}\n"
            )
        else:
            system = (
                "You are the marketing manager. The owner has described one strategy in their own words. "
                "Return only a JSON array with exactly one object. "
                "Keep their intent, their offer, and their facts, including a price or product they named. "
                "Do not invent a price or product they did not write. "
                "Use package_id only from the in-stock list, or null. "
                "Return the JSON array and nothing else. No introduction, no markdown. "
                "platforms may only be instagram, tiktok, and youtube. "
                f"Restrictions: {business.restrictions}"
            )
            context = (
                f"Business: {business.name}\n"
                f"Market: {business.market}\n"
                f"Voice: {business.voice}\n"
                f"Audience: {business.audience}\n"
                f"Objectives: {business.objectives}\n"
                f"In-stock packages: {in_stock}\n"
            )
        user = (
            f"{context}"
            f"What the owner wants:\n{note}\n\n"
            "Shape that into one strategy with these fields: title, objective, audience, package_id, concept, "
            "hook, storyline, visual_direction, caption, hashtags, call_to_action, platforms, suggested_day, "
            "why, brief, steps, prompts. "
            "concept is one sentence. why says why this works. brief is the full plan in their words, tightened. "
            "steps is 4 to 6 objects with kind (content or work), title, and detail. "
            "Include one content step for the video and the rest as work. "
            "prompts is one image, one video, and one resource. Each has kind, title, and prompt. "
            "A prompt must be usable on its own and must not add facts the owner did not give you."
        )
        try:
            text = complete(system, user, max_tokens=3500, timeout=90)
            parsed = parse_json_array(text or "")
        except Exception as exc:
            logger.warning("[MARKETING] Owner strategy could not be shaped: {}", exc)
            return None
        for item in parsed:
            if item.get("package_id") not in allowed:
                item["package_id"] = None
        cleaned = sanitize_model_ideas(
            parsed,
            [] if personal else packages,
            today=datetime.now(timezone.utc).date(),
            limit=1,
            fill=False,
        )
        return cleaned[0] if cleaned else None

    def _strategy_from_note(self, note: str) -> dict:
        """Use the owner's own words when the model reply cannot be read."""
        title = ""
        for line in note.splitlines():
            lowered = line.strip().lower()
            if lowered.startswith("strategy name:"):
                title = line.split(":", 1)[1].strip()
                break
        if not title:
            title = next((line.strip() for line in note.splitlines() if line.strip()), "Strategy")
        sections = _note_sections(note)
        overview = sections.get("overview") or ""
        description = sections.get("description") or ""
        visual = sections.get("setting & visual direction") or sections.get("visual direction") or ""
        video_prompt = sections.get("video generation prompt") or sections.get("video generation prompt (as used)") or ""
        caption_block = sections.get("caption") or ""
        caption = _caption_text(caption_block) or _caption_text(note)
        hashtags = " ".join(part for part in caption.split() if part.startswith("#"))
        audience = _labeled_value(note, "Target audience")
        objective = _labeled_value(note, "Goal") or "awareness"
        call = _labeled_value(note, "Order channel")
        if not call and "gift-moshop.com" in note.lower():
            call = "Order at gift-moshop.com"
        brief = "\n\n".join(
            part
            for part in (
                overview,
                description,
                sections.get("product showcase") or "",
            )
            if part
        )
        if not brief:
            brief = note
        storyline = sections.get("beats") or sections.get("script / dialogue") or description or overview
        hook = next((line.strip() for line in (storyline or "").splitlines() if line.strip()), title)
        return {
            "title": title[:160],
            "objective": objective[:500],
            "audience": audience[:500],
            "package_id": None,
            "concept": (overview or description or title)[:300],
            "hook": hook[:400],
            "storyline": (storyline or note)[:2000],
            "visual_direction": (visual or overview)[:1200],
            "caption": caption[:2000],
            "hashtags": hashtags[:500],
            "call_to_action": (call or "Order")[:200],
            "platforms": ["instagram", "tiktok", "youtube"],
            "suggested_day": "",
            "why": (overview or description or title)[:1500],
            "brief": brief[:8000],
            "steps": [
                {
                    "kind": "work",
                    "title": "Confirm the offer in the notes",
                    "detail": "Use only the product, price, and link the owner wrote.",
                    "status": "open",
                },
                {
                    "kind": "content",
                    "title": f"Make the video: {title[:120]}",
                    "detail": (video_prompt or storyline or note)[:1500],
                    "status": "open",
                },
                {
                    "kind": "work",
                    "title": "Post the caption and answer replies",
                    "detail": caption[:1500] or "Reply the same day with the offer named in the notes.",
                    "status": "open",
                },
            ],
            "prompts": [
                {
                    "kind": "video",
                    "title": "Video",
                    "prompt": (video_prompt or note)[:3000],
                },
                {
                    "kind": "image",
                    "title": "Image",
                    "prompt": (visual or overview or note)[:3000],
                },
                {
                    "kind": "resource",
                    "title": "Caption",
                    "prompt": (caption or brief)[:3000],
                },
            ],
        }

    def _ideas(
        self,
        business: MarketingBusiness,
        packages: list[dict],
        lessons: list[str],
        week_of: date,
        history: str,
        owner_note: str,
    ):
        count = self._strategy_count(business)
        blocked = self._blocked_phrases(business.id)
        if (business.kind or "business") == "personal":
            return self._personal_ideas(business, lessons, week_of, history, owner_note, count, blocked)
        fallback = deterministic_ideas(packages, today=week_of, lessons=lessons, count=count, blocked=blocked)
        if text_provider() == "none":
            return fallback, "rules"
        available = [
            {
                "id": p["id"],
                "name": p["name"],
                "level": p["level"],
                "category_code": p["category_code"],
                "contents": p["contents"],
                "audience": p["audience"],
                "description": p["description"],
                "price_ghs": p["price_ghs"],
            }
            for p in packages
            if p["available"]
        ]
        unavailable = [p["name"] for p in packages if not p["available"]]
        system = (
            "You are the marketing manager for this gift business. "
            f"Return only a JSON array of exactly {count} strategies. "
            "Each strategy must be specific enough that a person can carry it out this week "
            "and still be building a customer who orders again. "
            "Read the business, the in-stock catalog, the executed strategies, the past posts, and the lessons. "
            "Every new strategy must come from a strategy that was already created and then executed. "
            "Name that earlier strategy in why, and say which part worked. "
            "Then write a different video: a new hook, a new sequence of shots, and a new reason to watch. "
            "Do not copy a title, hook, opening line, or storyline from the lists. "
            "Do not invent a campaign that is unrelated to an executed strategy. "
            "If nothing has been executed yet, use the catalog for this first run and say that in why. "
            "Keep the offer shape of strategies scored 4 or 5. Leave behind anything scored 1 or 2. "
            "If a number is missing, say so. "
            "Use package_id only from the in-stock list. Use null when the strategy is not about one package. "
            "Never invent a product, a price, a testimonial, a delivery time, or a package that is not in stock. "
            "Prices are Ghana cedis and only when a price is given. "
            "Each item needs a brief of 280 to 450 words: who the customer is, why they buy, "
            "which real offer you will use, the work this week that is not a post, the assets to make, "
            "and how this becomes a repeat buyer or a referral over the next month. "
            "Each item needs 4 to 6 steps. "
            "At least one step has kind content: the video or post itself. "
            "At least one step has kind work: something other than making or posting the video, "
            "such as a WhatsApp follow-up, a corporate enquiry list, a diaspora note, a partner shop, "
            "or a reply script. "
            "Each item needs a prompts array with one image prompt, one video prompt, and one resource prompt. "
            "A resource is anything else the work needs: a caption pack, a reply script, a still list, or a partner note. "
            "Each prompt is 120 to 220 words and can be handed to a person or a generator on its own. "
            "Name the subject, the setting, what must be visible, what must not be invented, the tone, and the line of copy. "
            "If the owner wrote a direction, keep their intent, make it specific, and add the steps and prompts they missed. "
            "Do not replace their direction with an unrelated idea. "
            f"Restrictions: {business.restrictions}"
        )
        user = (
            f"Business: {business.name}\n"
            f"Market: {business.market}\n"
            f"Store: {business.store_url}\n"
            f"Tagline: {business.tagline}\n"
            f"Description: {business.description}\n"
            f"Voice: {business.voice}\n"
            f"Audience: {business.audience}\n"
            f"Objectives: {business.objectives}\n"
            f"In-stock packages: {available}\n"
            f"Not in stock, do not pitch: {unavailable}\n"
            f"Kept strategies:\n{self._strategy_library(business.id)}\n"
            f"Past posts:\n{history}\n"
            f"Lessons: {lessons or ['None recorded.']}\n"
            f"Today: {week_of.isoformat()}\n"
            f"Owner direction to perfect: {owner_note or 'None. Continue an executed strategy with a new video.'}\n"
            "Fields for each strategy: title, objective, audience, package_id, concept, hook, storyline, "
            "visual_direction, caption, hashtags, call_to_action, platforms, suggested_day, why, brief, steps, prompts. "
            "concept is one sentence. why is why this creates customers over time. "
            "steps is an array of objects with kind (content or work), title, and detail. "
            "prompts is an array of objects with kind (image, video, or resource), title, and prompt. "
            "platforms may only be instagram, tiktok, and youtube. Never facebook or linkedin."
        )
        try:
            text = complete(system, user, max_tokens=6000, timeout=100)
            parsed = parse_json_array(text or "")
            cleaned = sanitize_model_ideas(
                parsed, packages, today=week_of, lessons=lessons, limit=count, blocked=blocked
            )
            return cleaned, text_provider()
        except Exception as exc:
            logger.warning("[MARKETING] Strategy model failed, using catalog rules: {}", exc)
            return fallback, "rules"

    def _personal_ideas(
        self,
        business: MarketingBusiness,
        lessons: list[str],
        week_of: date,
        history: str,
        owner_note: str,
        count: int = 3,
        blocked: list[str] | None = None,
    ):
        fallback = deterministic_personal_ideas(today=week_of, lessons=lessons, count=count)
        if text_provider() == "none":
            return fallback, "rules"
        system = (
            "You plan Tech Man Fred, a practical tech channel for everyday Ghanaians. The owner shoots every video. "
            "Stay inside the channel description: phone hacks, money and jobs, practical AI, and digital safety. "
            f"Return only a JSON array of exactly {count} strategies. "
            "Each one is a video they can film this week, plus the work around it, "
            "and how the series keeps a viewer coming back. "
            "Do not invent a product, a sponsor, a price, a gift package, or a view count. "
            "Build each video from one that was already created and executed. "
            "Name that earlier video in why. The new video needs a different hook and a different sequence. "
            "Do not copy a title, hook, or storyline. "
            "If nothing has been executed yet, this is the first run. "
            "Keep the shape of anything scored 4 or 5. Do not repeat anything scored 1 or 2. "
            "platforms may only be tiktok, youtube, and instagram. "
            "Each brief is 220 to 380 words. Each strategy has 4 steps: one content step for the video they film, "
            "and work steps for the shot list, the edit, and replying to comments. "
            "prompts: one image thumbnail, one video shot list, one resource for the title and description. "
            "Each prompt is specific enough to film from. "
            f"Restrictions: {business.restrictions}"
        )
        user = (
            f"Channel: {business.name}\n"
            f"Description: {business.description}\n"
            f"Voice: {business.voice}\n"
            f"Audience: {business.audience}\n"
            f"Objectives: {business.objectives}\n"
            f"Kept strategies:\n{self._strategy_library(business.id)}\n"
            f"Past posts:\n{history}\n"
            f"Lessons: {lessons or ['None recorded.']}\n"
            f"Today: {week_of.isoformat()}\n"
            f"Owner direction to perfect: {owner_note or 'None. Propose the videos yourself.'}\n"
            "Fields: title, objective, audience, package_id, concept, hook, storyline, visual_direction, "
            "caption, hashtags, call_to_action, platforms, suggested_day, why, brief, steps, prompts. "
            "package_id is null. steps use kind content or work. prompts use kind image, video, or resource."
        )
        try:
            text = complete(system, user, max_tokens=6000, timeout=100)
            parsed = parse_json_array(text or "")
            cleaned = sanitize_model_ideas(
                parsed, [], today=week_of, lessons=lessons, limit=count, blocked=blocked
            )
            return cleaned, text_provider()
        except Exception as exc:
            logger.warning("[MARKETING] Personal strategy failed, using a filmed-video plan: {}", exc)
            return fallback, "rules"

    def update_step(self, owner_user_id: str, idea_id: str, step_id: str, status: str) -> dict:
        from sqlalchemy.orm.attributes import flag_modified

        business = require_business(self.db, owner_user_id)
        idea = find_owned_idea(self.db, business.id, idea_id)
        if status not in {"open", "done"}:
            raise ValueError("Mark the step open or done")
        steps = [dict(step) for step in (idea.steps or [])]
        found = False
        for step in steps:
            if str(step.get("id")) == step_id:
                step["status"] = status
                found = True
        if not found:
            raise LookupError("Step not found")
        idea.steps = steps
        flag_modified(idea, "steps")
        self.db.commit()
        return self.workspace(owner_user_id)

    def attach_video(self, owner_user_id: str, task_id: str, file_obj, file_name: str, content_type: str) -> dict:
        from core.cloudstorage.service.storageservice import StorageFolder, StorageService

        business = require_business(self.db, owner_user_id)
        task = find_owned_task(self.db, business.id, task_id)
        allowed = {"video/mp4", "video/quicktime", "video/webm", "video/x-m4v", "video/3gpp", "video/mpeg"}
        kind = (content_type or "").split(";")[0].strip().lower()
        name = (file_name or "").lower()
        if kind not in allowed and not kind.startswith("video/"):
            if name.endswith(".mp4") or name.endswith(".m4v"):
                kind = "video/mp4"
            elif name.endswith(".mov"):
                kind = "video/quicktime"
            elif name.endswith(".webm"):
                kind = "video/webm"
            elif name.endswith(".mkv"):
                kind = "video/x-matroska"
            else:
                raise ValueError("Upload a video file")
        safe = "".join(ch for ch in file_name if ch.isalnum() or ch in ".-")[:80] or "video.mp4"
        try:
            url = StorageService().upload_file(
                file_obj,
                f"{task.id}-{safe}",
                kind,
                timeout_seconds=100,
                folder=StorageFolder.generated_videos,
            )
        except Exception as exc:
            logger.warning("[MARKETING] Video upload failed: {}", exc)
            raise ValueError("The video could not be stored. Try again.") from exc
        if not str(url).startswith("https://"):
            raise ValueError("Stored video did not return a public link")
        task.draft_video_url = str(url)
        task.error = ""
        task.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        return self.workspace(owner_user_id, sync=False)

    def continue_task(self, owner_user_id: str, task_id: str) -> dict:
        business = require_business(self.db, owner_user_id)
        task = find_owned_task(self.db, business.id, task_id)
        latest = (
            self.db.query(ContentVersion)
            .filter(ContentVersion.task_id == task.id)
            .order_by(ContentVersion.version_no.desc())
            .first()
        )
        if latest and latest.review_status == "approved" and str(latest.video_url).startswith("https://"):
            already = (
                self.db.query(PublishJob)
                .filter(
                    PublishJob.version_id == latest.id,
                    PublishJob.status.in_(["published", "scheduled"]),
                )
                .count()
            )
            if already:
                return self.workspace(owner_user_id)
            self.publish_version(owner_user_id, latest.id, True)
            return self.workspace(owner_user_id)
        if latest and latest.review_status == "pending" and str(latest.video_url).startswith("https://"):
            version_id = latest.id
        else:
            url = (task.draft_video_url or "").strip()
            if not url.startswith("https://"):
                raise ValueError("Upload a video before continuing")
            idea = find_owned_idea(self.db, business.id, task.idea_id)
            version_id = new_id()
            self.db.add(
                ContentVersion(
                    id=version_id,
                    task_id=task.id,
                    version_no=next_version_no(self.db, task.id),
                    video_url=url,
                    caption=(idea.caption or "").strip(),
                    source="human" if task.path == "human" else "ai",
                    review_status="pending",
                    review_note="",
                    created_at=datetime.now(timezone.utc),
                )
            )
            task.status = "in_review"
            task.updated_at = datetime.now(timezone.utc)
            self.db.commit()
        self.review_version(owner_user_id, version_id, "approve", "Continued from Tasks", None)
        self.publish_version(owner_user_id, version_id, True)
        return self.workspace(owner_user_id)

    @staticmethod
    def _render_with_remotion(db: Session, task: ContentTask) -> str:
        from core.marketing.remotion_render import (
            build_giftmo_props,
            narration_script,
            render_giftmo,
            upload_bytes,
        )

        idea = db.query(StrategyIdea).filter(StrategyIdea.id == task.idea_id).one()
        business = db.query(MarketingBusiness).filter(MarketingBusiness.id == task.business_id).one()
        recent_ids = [
            row.package_id
            for row in db.query(StrategyIdea)
            .filter(StrategyIdea.business_id == business.id, StrategyIdea.id != idea.id)
            .order_by(StrategyIdea.created_at.desc())
            .limit(8)
            .all()
            if row.package_id
        ]
        catalog = (
            db.query(CatalogItem)
            .filter(CatalogItem.business_id == business.id, CatalogItem.available.is_(True))
            .all()
        )

        def as_package(row: CatalogItem) -> dict:
            return {
                "name": row.name,
                "level": row.level,
                "category_code": row.category_code,
                "price_ghs": row.price_ghs,
                "photo_url": row.photo_url,
            }

        package = None
        hero = next((row for row in catalog if row.id == idea.package_id), None)
        if hero is not None:
            package = as_package(hero)
        others = [row for row in catalog if row.id != idea.package_id]
        others.sort(key=lambda row: (row.id in recent_ids, recent_ids.index(row.id) if row.id in recent_ids else -1))
        props = build_giftmo_props(
            hook=idea.hook or "",
            call_to_action=idea.call_to_action or "",
            tagline=business.tagline or "",
            package=package,
            narration_src="",
            storyline=idea.storyline or "",
            concept=idea.concept or "",
            caption=idea.caption or "",
            also=[as_package(row) for row in others[:2]],
        )
        from core.tts.elevenlabs import elevenlabs_configured, synthesize

        if not elevenlabs_configured():
            raise RuntimeError("ElevenLabs is not configured, so the ad was not rendered without a voice.")
        audio = synthesize(narration_script(props))
        if not audio:
            raise RuntimeError("ElevenLabs did not return a voiceover, so the ad was not rendered.")
        props["narrationSrc"] = upload_bytes(audio, f"{task.id}-narration.mp3", "audio/mpeg")
        video = render_giftmo(props)
        return upload_bytes(video, f"{task.id}-ad.mp4", "video/mp4")

    def _start_ai(
        self,
        task_id: str,
        owner_user_id: str,
        tagline: str,
        restrictions: str,
        storyline: str,
        visual_direction: str,
        caption: str,
        hook: str,
        title: str,
        engine: str = "remotion",
    ) -> None:
        prompt = (
            f"Title: {title}\nHook: {hook}\nStory: {storyline}\n"
            f"Visual: {visual_direction}\nCaption: {caption}\n"
            f"Brand: {tagline}\nRestrictions: {restrictions}"
        )

        def work() -> None:
            db = SessionLocal()
            try:
                task = db.query(ContentTask).filter(ContentTask.id == task_id).one()
                script = storyline
                storyboard = visual_direction
                if text_provider() != "none":
                    try:
                        written = complete(
                            "Write a 30 to 60 second GiftMo video script and a 4-line storyboard. "
                            "Do not invent products. Reply in plain text with SCRIPT: then STORYBOARD:.",
                            prompt,
                            max_tokens=900,
                        )
                        if written and "STORYBOARD:" in written:
                            script, storyboard = written.split("STORYBOARD:", 1)
                            script = script.replace("SCRIPT:", "").strip()
                            storyboard = storyboard.strip()
                        elif written:
                            script = written.strip()
                    except Exception as exc:
                        logger.warning("[MARKETING] Script model failed: {}", exc)
                task.script = script
                task.storyboard = storyboard
                if engine == "veo":
                    if not video_ready():
                        task.status = "failed"
                        task.error = "Script is saved. The video API is not configured on the server."
                        task.updated_at = datetime.now(timezone.utc)
                        db.commit()
                        return
                    from core.agent.tools.google_veo.google_veo_service import GoogleVeoService

                    url = asyncio.run(
                        GoogleVeoService().generate_video_and_store(prompt[:2000], user_id=owner_user_id)
                    )
                else:
                    if not remotion_ready():
                        task.status = "failed"
                        task.error = "Script is saved. The Remotion render service is not configured."
                        task.updated_at = datetime.now(timezone.utc)
                        db.commit()
                        return
                    url = MarketingService._render_with_remotion(db, task)
                db.add(
                    ContentVersion(
                        id=new_id(),
                        task_id=task.id,
                        version_no=next_version_no(db, task.id),
                        video_url=url if str(url).startswith("http") else "",
                        caption=caption,
                        source="ai",
                        review_status="pending",
                        review_note="",
                        created_at=datetime.now(timezone.utc),
                    )
                )
                task.status = "in_review"
                task.error = "" if str(url).startswith("http") else "Video service did not return a URL."
                if not str(url).startswith("http"):
                    task.status = "failed"
                    task.error = f"Video service returned: {url}"
                task.updated_at = datetime.now(timezone.utc)
                db.commit()
                if task.status == "in_review":
                    version = (
                        db.query(ContentVersion)
                        .filter(ContentVersion.task_id == task.id)
                        .order_by(ContentVersion.version_no.desc())
                        .first()
                    )
                    if version is not None:
                        MarketingService(db)._continue_cut(owner_user_id, version.id)
            except Exception as exc:
                logger.exception("[MARKETING] AI production failed")
                db.rollback()
                task = db.query(ContentTask).filter(ContentTask.id == task_id).one_or_none()
                if task:
                    task.status = "failed"
                    task.error = str(exc)[:1000]
                    task.updated_at = datetime.now(timezone.utc)
                    db.commit()
            finally:
                db.close()

        threading.Thread(target=work, name=f"marketing-ai-{task_id[:8]}", daemon=True).start()

    def _zernio_post(
        self,
        *,
        content: str,
        video_url: str,
        targets: list[tuple[str, str]],
        publish_now: bool,
        title: str,
        api_key: str,
    ) -> tuple[str, dict[str, str], str]:
        base = os.getenv("ZERNIO_BASE_URL", "https://zernio.com/api/v1").rstrip("/")
        payload: dict = {
            "content": content[:2200],
            "mediaItems": [{"type": "video", "url": video_url}],
            "platforms": [{"platform": platform, "accountId": account} for platform, account in targets],
            "publishNow": publish_now,
        }
        if any(platform == "tiktok" for platform, _ in targets):
            payload["tiktokSettings"] = {
                "privacy_level": "PUBLIC_TO_EVERYONE",
                "content_preview_confirmed": True,
                "express_consent_given": True,
            }
        if any(platform == "youtube" for platform, _ in targets):
            for entry in payload["platforms"]:
                if entry["platform"] == "youtube":
                    entry["platformSpecificData"] = {
                        "title": (title or "Video")[:100],
                        "visibility": "public",
                        "madeForKids": False,
                    }
        try:
            response = httpx.post(
                f"{base}/posts",
                headers={
                    "Authorization": f"Bearer {api_key.strip()}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=90,
            )
        except httpx.HTTPError as exc:
            return "", {}, f"Zernio request failed: {exc}"
        if response.status_code >= 400:
            return "", {}, f"Zernio {response.status_code}: {response.text[:500]}"
        body = response.json()
        post = body.get("post") or body.get("data", {}).get("post") or body
        post_id = str(post.get("_id") or post.get("id") or "")
        urls: dict[str, str] = {}
        for entry in post.get("platforms") or []:
            platform = str(entry.get("platform") or "")
            url = entry.get("platformPostUrl") or ""
            if platform and url:
                urls[platform] = str(url)
        return post_id, urls, ""
