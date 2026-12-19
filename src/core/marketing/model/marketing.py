from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from utilities.dbconfig import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class MarketingBusiness(Base):
    __tablename__ = "marketing_businesses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(String(20), ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="business")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    name: Mapped[str] = mapped_column(String(120), default="GiftMo")
    market: Mapped[str] = mapped_column(Text, default="")
    store_url: Mapped[str] = mapped_column(String(500), default="")
    tagline: Mapped[str] = mapped_column(String(300), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    voice: Mapped[str] = mapped_column(Text, default="")
    audience: Mapped[str] = mapped_column(Text, default="")
    objectives: Mapped[str] = mapped_column(Text, default="")
    restrictions: Mapped[str] = mapped_column(Text, default="")
    social_accounts: Mapped[dict] = mapped_column(JSON, default=dict)
    zernio_keys: Mapped[list] = mapped_column(JSON, default=list)
    flow_mode: Mapped[str] = mapped_column(String(20), default="gates")
    gate_generation: Mapped[bool] = mapped_column(Boolean, default=True)
    gate_posting: Mapped[bool] = mapped_column(Boolean, default=True)
    content_source: Mapped[str] = mapped_column(String(20), default="remotion")
    strategy_count: Mapped[int] = mapped_column(Integer, default=3)
    dismissed_posts: Mapped[list] = mapped_column(JSON, default=list)
    trigger_weekday: Mapped[int] = mapped_column(Integer, default=5)
    trigger_hour: Mapped[int] = mapped_column(Integer, default=9)
    trigger_minute: Mapped[int] = mapped_column(Integer, default=0)
    sms_phone: Mapped[str] = mapped_column(String(30), default="")
    last_trigger_key: Mapped[str] = mapped_column(String(40), default="")
    notice_state: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class CatalogItem(Base):
    __tablename__ = "marketing_catalog_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    business_id: Mapped[str] = mapped_column(String(36), ForeignKey("marketing_businesses.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    category_code: Mapped[str] = mapped_column(String(20), default="")
    level: Mapped[str] = mapped_column(String(40), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    contents: Mapped[str] = mapped_column(Text, default="")
    audience: Mapped[str] = mapped_column(String(300), default="")
    price_ghs: Mapped[Optional[float]] = mapped_column(Numeric(12, 2), nullable=True)
    photo_url: Mapped[str] = mapped_column(String(800), default="")
    source_key: Mapped[str] = mapped_column(String(80), default="")
    available: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class StrategyWeek(Base):
    __tablename__ = "marketing_strategy_weeks"
    __table_args__ = (UniqueConstraint("business_id", "week_of", name="uq_marketing_week"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    business_id: Mapped[str] = mapped_column(String(36), ForeignKey("marketing_businesses.id"), index=True)
    week_of: Mapped[date] = mapped_column(Date, index=True)
    source: Mapped[str] = mapped_column(String(40), default="rules")
    owner_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class StrategyIdea(Base):
    __tablename__ = "marketing_strategy_ideas"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    week_id: Mapped[str] = mapped_column(String(36), ForeignKey("marketing_strategy_weeks.id"), index=True)
    business_id: Mapped[str] = mapped_column(String(36), ForeignKey("marketing_businesses.id"), index=True)
    package_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    title: Mapped[str] = mapped_column(String(180))
    objective: Mapped[str] = mapped_column(Text, default="awareness")
    audience: Mapped[str] = mapped_column(Text, default="")
    concept: Mapped[str] = mapped_column(Text, default="")
    hook: Mapped[str] = mapped_column(Text, default="")
    storyline: Mapped[str] = mapped_column(Text, default="")
    visual_direction: Mapped[str] = mapped_column(Text, default="")
    caption: Mapped[str] = mapped_column(Text, default="")
    hashtags: Mapped[str] = mapped_column(Text, default="")
    call_to_action: Mapped[str] = mapped_column(String(200), default="")
    platforms: Mapped[list] = mapped_column(JSON, default=list)
    suggested_day: Mapped[str] = mapped_column(String(80), default="")
    why: Mapped[str] = mapped_column(Text, default="")
    brief: Mapped[str] = mapped_column(Text, default="")
    steps: Mapped[list] = mapped_column(JSON, default=list)
    prompts: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(30), default="proposed")
    decision_note: Mapped[str] = mapped_column(Text, default="")
    score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    score_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ContentTask(Base):
    __tablename__ = "marketing_content_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    idea_id: Mapped[str] = mapped_column(String(36), ForeignKey("marketing_strategy_ideas.id"), index=True)
    business_id: Mapped[str] = mapped_column(String(36), ForeignKey("marketing_businesses.id"), index=True)
    path: Mapped[str] = mapped_column(String(20))
    assignee: Mapped[str] = mapped_column(String(160), default="")
    status: Mapped[str] = mapped_column(String(30), default="assigned")
    script: Mapped[str] = mapped_column(Text, default="")
    storyboard: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")
    draft_video_url: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class ContentVersion(Base):
    __tablename__ = "marketing_content_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    task_id: Mapped[str] = mapped_column(String(36), ForeignKey("marketing_content_tasks.id"), index=True)
    version_no: Mapped[int] = mapped_column(Integer, default=1)
    video_url: Mapped[str] = mapped_column(Text, default="")
    caption: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(20), default="human")
    review_status: Mapped[str] = mapped_column(String(30), default="pending")
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PublishJob(Base):
    __tablename__ = "marketing_publish_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    version_id: Mapped[str] = mapped_column(String(36), ForeignKey("marketing_content_versions.id"), index=True)
    business_id: Mapped[str] = mapped_column(String(36), ForeignKey("marketing_businesses.id"), index=True)
    platform: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(30), default="failed")
    zernio_post_id: Mapped[str] = mapped_column(String(80), default="")
    public_url: Mapped[str] = mapped_column(String(800), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class MetricSnapshot(Base):
    __tablename__ = "marketing_metric_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("marketing_publish_jobs.id"), index=True)
    views: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    likes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    comments: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    shares: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    saves: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    clicks: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    enquiries: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    pulled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class MarketingLesson(Base):
    __tablename__ = "marketing_lessons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    business_id: Mapped[str] = mapped_column(String(36), ForeignKey("marketing_businesses.id"), index=True)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
