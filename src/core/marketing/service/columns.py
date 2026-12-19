"""Add flow settings onto businesses that were created before those columns existed."""

from __future__ import annotations

from sqlalchemy import text

from utilities.dbconfig import engine

_ready = False

_STATEMENTS = (
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS flow_mode VARCHAR(20) DEFAULT 'gates'",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS gate_generation BOOLEAN DEFAULT true",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS gate_posting BOOLEAN DEFAULT true",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS content_source VARCHAR(20) DEFAULT 'remotion'",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS strategy_count INTEGER DEFAULT 3",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS dismissed_posts JSON DEFAULT '[]'::json",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS trigger_weekday INTEGER DEFAULT 5",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS trigger_hour INTEGER DEFAULT 9",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS trigger_minute INTEGER DEFAULT 0",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS sms_phone VARCHAR(30) DEFAULT ''",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS last_trigger_key VARCHAR(40) DEFAULT ''",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS notice_state JSON DEFAULT '{}'::json",
    "ALTER TABLE marketing_strategy_weeks ADD COLUMN IF NOT EXISTS owner_note TEXT DEFAULT ''",
    "ALTER TABLE marketing_strategy_ideas ADD COLUMN IF NOT EXISTS brief TEXT DEFAULT ''",
    "ALTER TABLE marketing_strategy_ideas ADD COLUMN IF NOT EXISTS steps JSON DEFAULT '[]'::json",
    "ALTER TABLE marketing_strategy_ideas ADD COLUMN IF NOT EXISTS prompts JSON DEFAULT '[]'::json",
    "ALTER TABLE marketing_strategy_ideas ADD COLUMN IF NOT EXISTS score INTEGER",
    "ALTER TABLE marketing_strategy_ideas ADD COLUMN IF NOT EXISTS score_note TEXT DEFAULT ''",
    "ALTER TABLE marketing_content_tasks ADD COLUMN IF NOT EXISTS draft_video_url TEXT DEFAULT ''",
    "ALTER TABLE marketing_content_versions ALTER COLUMN video_url TYPE TEXT",
    "UPDATE marketing_businesses SET flow_mode = 'gates' WHERE flow_mode IS NULL",
    "UPDATE marketing_businesses SET gate_generation = true WHERE gate_generation IS NULL",
    "UPDATE marketing_businesses SET gate_posting = true WHERE gate_posting IS NULL",
    "UPDATE marketing_businesses SET gate_generation = false, gate_posting = false WHERE flow_mode = 'autonomous'",
    "UPDATE marketing_businesses SET content_source = 'remotion' WHERE content_source IS NULL OR content_source = 'ai'",
    "UPDATE marketing_businesses SET strategy_count = 3 WHERE strategy_count IS NULL",
    "UPDATE marketing_businesses SET dismissed_posts = '[]'::json WHERE dismissed_posts IS NULL",
    "UPDATE marketing_strategy_weeks SET owner_note = '' WHERE owner_note IS NULL",
    "UPDATE marketing_strategy_ideas SET brief = '' WHERE brief IS NULL",
    "UPDATE marketing_strategy_ideas SET steps = '[]'::json WHERE steps IS NULL",
    "UPDATE marketing_strategy_ideas SET prompts = '[]'::json WHERE prompts IS NULL",
    "UPDATE marketing_strategy_ideas SET score_note = '' WHERE score_note IS NULL",
    "UPDATE marketing_content_tasks SET draft_video_url = '' WHERE draft_video_url IS NULL",
    "UPDATE marketing_businesses SET trigger_weekday = 5 WHERE trigger_weekday IS NULL",
    "UPDATE marketing_businesses SET trigger_hour = 9 WHERE trigger_hour IS NULL",
    "UPDATE marketing_businesses SET trigger_minute = 0 WHERE trigger_minute IS NULL",
    "UPDATE marketing_businesses SET sms_phone = '' WHERE sms_phone IS NULL",
    "UPDATE marketing_businesses SET last_trigger_key = '' WHERE last_trigger_key IS NULL",
    "UPDATE marketing_businesses SET notice_state = '{}'::json WHERE notice_state IS NULL",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS kind VARCHAR(20) DEFAULT 'business'",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS active BOOLEAN DEFAULT true",
    "ALTER TABLE marketing_businesses ADD COLUMN IF NOT EXISTS zernio_keys JSON DEFAULT '[]'::json",
    "UPDATE marketing_businesses SET kind = 'business' WHERE kind IS NULL OR kind = ''",
    "UPDATE marketing_businesses SET active = true WHERE active IS NULL",
    "ALTER TABLE marketing_businesses DROP CONSTRAINT IF EXISTS marketing_businesses_owner_user_id_key",
    "DROP INDEX IF EXISTS marketing_businesses_owner_user_id_key",
    "DROP INDEX IF EXISTS ix_marketing_businesses_owner_user_id",
    "CREATE INDEX IF NOT EXISTS ix_marketing_businesses_owner ON marketing_businesses (owner_user_id)",
    "UPDATE marketing_businesses SET zernio_keys = '[]'::json WHERE zernio_keys IS NULL",
    "ALTER TABLE marketing_strategy_ideas ALTER COLUMN objective TYPE TEXT",
    "ALTER TABLE marketing_strategy_ideas ALTER COLUMN hashtags TYPE TEXT",
    "ALTER TABLE marketing_strategy_ideas ALTER COLUMN suggested_day TYPE VARCHAR(80)",
    "ALTER TABLE marketing_catalog_items ADD COLUMN IF NOT EXISTS source_key VARCHAR(80) DEFAULT ''",
    "UPDATE marketing_catalog_items SET source_key = '' WHERE source_key IS NULL",
)


def ensure_flow_columns() -> None:
    global _ready
    if _ready:
        return
    with engine.begin() as conn:
        for statement in _STATEMENTS:
            conn.execute(text(statement))
    _ready = True
