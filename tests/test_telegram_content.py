from core.webhooks.service.telegram_content import (
    command_parts,
    format_queue,
    format_review,
    format_week,
    review_keyboard,
    week_keyboard,
)
from core.webhooks.service.telegram_content import CONTENT_BOT_COMMANDS as VIIN_BOT_COMMANDS


def _workspace():
    return {
        "business": {"name": "GiftMo"},
        "week": {
            "week_of": "2026-12-19",
            "source": "rules",
            "ideas": [
                {
                    "id": "11111111-1111-1111-1111-111111111111",
                    "title": "Birthday surprise",
                    "objective": "sales",
                    "suggested_day": "Monday",
                    "status": "proposed",
                    "concept": "A recipient opens a GiftMo birthday box.",
                    "why": "Birthday packages are in stock.",
                    "platforms": ["Instagram", "TikTok"],
                },
                {
                    "id": "22222222-2222-2222-2222-222222222222",
                    "title": "What to get him",
                    "objective": "engagement",
                    "suggested_day": "Wednesday",
                    "status": "approved",
                    "concept": "Close shots of a men's box.",
                    "why": "Men packages have not been posted.",
                    "platforms": ["Facebook"],
                },
            ],
        },
        "tasks": [
            {
                "id": "task-1",
                "idea_id": "22222222-2222-2222-2222-222222222222",
                "path": "ai",
                "status": "in_review",
                "assignee": "",
                "script": "Open on the ribbon.",
                "error": "",
                "versions": [
                    {
                        "id": "33333333-3333-3333-3333-333333333333",
                        "version_no": 1,
                        "review_status": "pending",
                        "video_url": "https://example.com/cut.mp4",
                        "caption": "Send something he will actually open.",
                    }
                ],
            }
        ],
        "lessons": [],
    }


def test_menu_is_the_content_agent():
    commands = {item["command"] for item in VIIN_BOT_COMMANDS}
    assert {"week", "plan", "queue", "review", "lesson"} <= commands
    assert "briefing" not in commands
    assert "addtask" not in commands


def test_week_summary_lists_ideas_and_approval_buttons():
    workspace = _workspace()
    text = format_week(workspace)
    assert "GiftMo content" in text
    assert "1. Birthday surprise" in text
    assert "2. What to get him" in text
    keyboard = week_keyboard(workspace)
    labels = [button["text"] for row in keyboard["inline_keyboard"] for button in row]
    assert "Approve 1" in labels
    assert "Reject 1" in labels
    assert "Make 2" not in labels


def test_queue_and_review_follow_production():
    workspace = _workspace()
    assert "What to get him" in format_queue(workspace)
    assert "https://example.com/cut.mp4" in format_review(workspace)
    labels = [button["text"] for row in review_keyboard(workspace)["inline_keyboard"] for button in row]
    assert "Approve cut 1" in labels
    assert "Publish 1" not in labels


def test_command_parser_keeps_a_planning_note():
    assert command_parts("/plan@viintaskbot birthday boxes for people abroad") == (
        "/plan",
        "birthday boxes for people abroad",
    )
