from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

from loguru import logger

from core.marketing.service.marketing_service import MarketingService
from utilities.dbconfig import SessionLocal


class MarketingScheduler:
    _thread: threading.Thread | None = None
    _stop = threading.Event()

    @classmethod
    def start(cls) -> None:
        if cls._thread and cls._thread.is_alive():
            return
        cls._stop.clear()
        cls._thread = threading.Thread(target=cls._loop, name="marketing-saturday", daemon=True)
        cls._thread.start()
        logger.info("[MARKETING] Saturday strategy scheduler started")

    @classmethod
    def shutdown(cls) -> None:
        cls._stop.set()

    @classmethod
    def _loop(cls) -> None:
        while not cls._stop.is_set():
            now = datetime.now(timezone.utc)
            if now.weekday() == 5:
                cls._run_all(now.date())
            cls._stop.wait(3600)

    @classmethod
    def _run_all(cls, week_of) -> None:
        from core.marketing.model.marketing import MarketingBusiness

        db = SessionLocal()
        try:
            owners = [row.owner_user_id for row in db.query(MarketingBusiness).all()]
        except Exception as exc:
            logger.warning("[MARKETING] Saturday scan skipped: {}", exc)
            db.close()
            return
        db.close()
        for owner in owners:
            session = SessionLocal()
            try:
                MarketingService(session).run_strategy(owner, week_of=week_of)
                logger.info("[MARKETING] Saturday strategy stored for {}", owner)
            except Exception as exc:
                logger.warning("[MARKETING] Saturday strategy failed for {}: {}", owner, exc)
                session.rollback()
            finally:
                session.close()
