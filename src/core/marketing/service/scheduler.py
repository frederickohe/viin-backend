from __future__ import annotations

import threading
from datetime import datetime
from zoneinfo import ZoneInfo

from loguru import logger

from core.marketing.service.columns import ensure_flow_columns
from core.marketing.service.marketing_service import MarketingService
from utilities.dbconfig import SessionLocal

ACCRA = ZoneInfo("Africa/Accra")


class MarketingScheduler:
    _thread: threading.Thread | None = None
    _stop = threading.Event()

    @classmethod
    def start(cls) -> None:
        if cls._thread and cls._thread.is_alive():
            return
        cls._stop.clear()
        cls._thread = threading.Thread(target=cls._loop, name="marketing-schedule", daemon=True)
        cls._thread.start()
        logger.info("[MARKETING] Flow scheduler started")

    @classmethod
    def shutdown(cls) -> None:
        cls._stop.set()

    @classmethod
    def _loop(cls) -> None:
        while not cls._stop.is_set():
            try:
                cls._run_due()
            except Exception as exc:
                logger.warning("[MARKETING] Schedule scan skipped: {}", exc)
            cls._stop.wait(20)

    @classmethod
    def _run_due(cls) -> None:
        from core.marketing.model.marketing import MarketingBusiness

        ensure_flow_columns()
        now = datetime.now(ACCRA)
        slot = now.strftime("%Y-%m-%dT%H:%M")
        db = SessionLocal()
        try:
            due = [
                (row.id, row.owner_user_id)
                for row in db.query(MarketingBusiness).all()
                if int(row.trigger_weekday if row.trigger_weekday is not None else 5) == now.weekday()
                and int(row.trigger_hour if row.trigger_hour is not None else 9) == now.hour
                and int(row.trigger_minute or 0) == now.minute
                and (row.last_trigger_key or "") != slot
            ]
        finally:
            db.close()
        for business_id, owner in due:
            session = SessionLocal()
            try:
                from core.marketing.service.records import pinned_business_id

                business = session.query(MarketingBusiness).filter(MarketingBusiness.id == business_id).one()
                business.last_trigger_key = slot
                session.commit()
                token = pinned_business_id.set(business_id)
                try:
                    MarketingService(session).run_strategy(owner, week_of=now.date())
                finally:
                    pinned_business_id.reset(token)
                logger.info("[MARKETING] Flow triggered for {} at {}", business_id, slot)
            except Exception as exc:
                logger.warning("[MARKETING] Flow trigger failed for {}: {}", business_id, exc)
                session.rollback()
            finally:
                session.close()
