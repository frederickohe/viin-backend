from __future__ import annotations

import asyncio
import os
import threading
from datetime import date, datetime, timezone

import httpx
from loguru import logger
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.marketing.llm import complete, parse_json_array, text_provider, video_ready, zernio_ready
from core.marketing.model.marketing import (
    CatalogItem,
    ContentTask,
    ContentVersion,
    MarketingBusiness,
    MarketingLesson,
    MetricSnapshot,
    PublishJob,
)
from core.marketing.planner import deterministic_ideas, sanitize_model_ideas
from core.marketing.seed import GIFTMO_PROFILE, STARTER_PACKAGES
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

ZERNIO_PLATFORMS = {
    "instagram": "instagram",
    "facebook": "facebook",
    "tiktok": "tiktok",
    "youtube": "youtube",
    "youtube shorts": "youtube",
}


class MarketingService:
    def __init__(self, db: Session):
        self.db = db

    def ensure(self, owner_user_id: str) -> MarketingBusiness:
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
        self.db.flush()
        for package in STARTER_PACKAGES:
            self.db.add(
                CatalogItem(
                    id=new_id(),
                    business_id=business.id,
                    available=False,
                    price_ghs=None,
                    photo_url="",
                    created_at=datetime.now(timezone.utc),
                    updated_at=datetime.now(timezone.utc),
                    **package,
                )
            )
        self.db.commit()
        self.db.refresh(business)
        return business

    def workspace(self, owner_user_id: str) -> dict:
        business = self.ensure(owner_user_id)
        return workspace_payload(self.db, business)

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

    def run_strategy(self, owner_user_id: str, *, week_of: date | None = None) -> dict:
        business = require_business(self.db, owner_user_id)
        week_of = week_of or datetime.now(timezone.utc).date()
        existing = week_exists(self.db, business.id, week_of)
        if existing:
            return self.workspace(owner_user_id)

        packages = [package_dict(p) for p in catalog_for(self.db, business.id)]
        lesson_rows = lessons_for(self.db, business.id, limit=3)
        lessons = [row.body for row in lesson_rows]
        ideas, source = self._ideas(business, packages, lessons, week_of)
        from core.marketing.model.marketing import StrategyWeek

        week = StrategyWeek(
            id=new_id(),
            business_id=business.id,
            week_of=week_of,
            source=source,
            created_at=datetime.now(timezone.utc),
        )
        self.db.add(week)
        self.db.flush()
        for idea in ideas:
            add_idea(self.db, week, idea)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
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
        return self.workspace(owner_user_id)

    def open_task(self, owner_user_id: str, idea_id: str, path: str, assignee: str) -> dict:
        business = require_business(self.db, owner_user_id)
        idea = find_owned_idea(self.db, business.id, idea_id)
        if idea.status != "approved":
            raise ValueError("Approve the idea before production")
        if path not in {"ai", "human"}:
            raise ValueError("Path must be ai or human")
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
            )
        return self.workspace(owner_user_id)

    def submit_video(self, owner_user_id: str, task_id: str, video_url: str, caption: str) -> dict:
        business = require_business(self.db, owner_user_id)
        task = find_owned_task(self.db, business.id, task_id)
        url = (video_url or "").strip()
        if not url.startswith("https://"):
            raise ValueError("The video must be a public https URL")
        idea = find_owned_idea(self.db, business.id, task.idea_id)
        self.db.add(
            ContentVersion(
                id=new_id(),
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
        platforms = idea.platforms or ["instagram"]
        accounts = business.social_accounts or {}
        content = " ".join(part for part in [version.caption, idea.hashtags] if part).strip()
        targets: list[tuple[str, str]] = []
        skipped: list[tuple[str, str]] = []
        for raw in platforms:
            key = ZERNIO_PLATFORMS.get(str(raw).strip().lower())
            if key is None:
                skipped.append((str(raw), "This platform is not published through Zernio."))
                continue
            account_id = str(accounts.get(key) or "").strip()
            if not account_id:
                skipped.append((key, f"Save the Zernio account id for {key}."))
                continue
            targets.append((key, account_id))

        zernio_id = ""
        public_by_platform: dict[str, str] = {}
        shared_error = ""
        if targets and not zernio_ready():
            shared_error = "ZERNIO_API_KEY is not set on the server."
        elif targets:
            zernio_id, public_by_platform, shared_error = self._zernio_post(
                content=content,
                video_url=version.video_url,
                targets=targets,
                publish_now=publish_now,
                title=idea.title,
            )

        for platform, _account in targets:
            status = "failed"
            error = shared_error
            url = public_by_platform.get(platform, "")
            if not shared_error and (url or zernio_id):
                status = "published" if publish_now else "scheduled"
                error = ""
            self.db.add(
                PublishJob(
                    id=new_id(),
                    version_id=version.id,
                    business_id=business.id,
                    platform=platform,
                    status=status,
                    zernio_post_id=zernio_id,
                    public_url=url,
                    error=error,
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
                    status="needs_setup",
                    zernio_post_id="",
                    public_url="",
                    error=reason,
                    created_at=datetime.now(timezone.utc),
                )
            )
        if targets and not shared_error:
            task.status = "published" if publish_now else "scheduled"
        elif not targets:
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

    def _ideas(self, business: MarketingBusiness, packages: list[dict], lessons: list[str], week_of: date):
        fallback = deterministic_ideas(packages, today=week_of, lessons=lessons)
        if text_provider() == "none":
            return fallback, "rules"
        available = [
            {
                "id": p["id"],
                "name": p["name"],
                "category_code": p["category_code"],
                "contents": p["contents"],
                "price_ghs": p["price_ghs"],
            }
            for p in packages
            if p["available"]
        ]
        system = (
            "You are Viin's marketing manager for GiftMo, a gift shop in Ghana. "
            "Return only a JSON array of exactly 3 ideas. "
            "Use package_id only from the in-stock list. Use null when the idea is not about a package. "
            "Never invent a product, price, testimonial, or delivery promise. "
            f"Restrictions: {business.restrictions}"
        )
        user = (
            f"Business: {business.name}. {business.description}\n"
            f"Voice: {business.voice}\nAudience: {business.audience}\n"
            f"Objectives: {business.objectives}\n"
            f"In-stock packages: {available}\n"
            f"Recent lessons: {lessons}\n"
            f"Today: {week_of.isoformat()}\n"
            "Fields: title, objective, audience, package_id, concept, hook, storyline, "
            "visual_direction, caption, hashtags, call_to_action, platforms, suggested_day, why."
        )
        try:
            text = complete(system, user)
            parsed = parse_json_array(text or "")
            cleaned = sanitize_model_ideas(parsed, packages, today=week_of, lessons=lessons)
            return cleaned, text_provider()
        except Exception as exc:
            logger.warning("[MARKETING] Strategy model failed, using catalog rules: {}", exc)
            return fallback, "rules"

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
                if not video_ready():
                    task.status = "failed"
                    task.error = (
                        "Script is saved. Video was not generated because GOOGLE_API_KEY or VEO_MODEL "
                        "is not set. Assign a creator, or set those keys and start a new AI task."
                    )
                    task.updated_at = datetime.now(timezone.utc)
                    db.commit()
                    return
                from core.agent.tools.google_veo.google_veo_service import GoogleVeoService

                url = asyncio.run(
                    GoogleVeoService().generate_video_and_store(prompt[:2000], user_id=owner_user_id)
                )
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
                    entry["platformSpecificData"] = {"title": title[:100]}
        try:
            response = httpx.post(
                f"{base}/posts",
                headers={
                    "Authorization": f"Bearer {os.environ['ZERNIO_API_KEY'].strip()}",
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
