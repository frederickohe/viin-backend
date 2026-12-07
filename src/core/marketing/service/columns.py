"""Add flow settings onto businesses that were created before those columns existed."""

from __future__ import annotations

from sqlalchemy import text

from utilities.dbconfig import engine

_ready = False

_STATEMENTS = (
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS flow_mode VARCHAR(20) DEFAULT 'gates'",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS content_source VARCHAR(20) DEFAULT 'ai'",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS trigger_weekday INTEGER DEFAULT 5",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS trigger_hour INTEGER DEFAULT 9",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS trigger_minute INTEGER DEFAULT 0",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS sms_phone VARCHAR(30) DEFAULT ''",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS last_trigger_key VARCHAR(40) DEFAULT ''",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS notice_state JSON DEFAULT '{}'::json",
    "UPDATE marketing_businesses SET flow_mode = 'gates' WHERE flow_mode IS NULL",
    "UPDATE marketing_businesses SET content_source = 'ai' WHERE content_source IS NULL",
    "UPDATE marketing_businesses SET trigger_weekday = 5 WHERE trigger_weekday IS NULL",
    "UPDATE marketing_businesses SET trigger_hour = 9 WHERE trigger_hour IS NULL",
    "UPDATE marketing_businesses SET trigger_minute = 0 WHERE trigger_minute IS NULL",
    "UPDATE marketing_businesses SET sms_phone = '' WHERE sms_phone IS NULL",
    "UPDATE marketing_businesses SET last_trigger_key = '' WHERE last_trigger_key IS NULL",
    "UPDATE marketing_businesses SET notice_state = '{}'::json WHERE notice_state IS NULL",
)


def ensure_flow_columns() -> None:
    global _ready
    if _ready:
        return
    with engine.begin() as conn:
        for statement in _STATEMENTS:
            conn.execute(text(statement))
    _ready = True
