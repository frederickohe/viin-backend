from core.assistant.content_assistant import action_command, parse_decision, workspace_brief


def test_workspace_brief_names_the_week():
    text = workspace_brief(
        {
            "business": {"name": "GiftMo", "market": "Ghana", "objectives": "birthday sales"},
            "server_today": "2026-12-19",
            "catalog": [{"name": "Birthday Mini", "available": True}, {"name": "Hidden", "available": False}],
            "week": {
                "week_of": "2026-12-19",
                "ideas": [
                    {"id": "idea-1", "title": "Birthday surprise", "status": "proposed", "suggested_day": "Monday", "concept": "Open the box"}
                ],
            },
            "tasks": [{"idea_id": "idea-1", "path": "ai", "status": "in_production", "error": "", "versions": []}],
            "jobs": [],
            "lessons": [],
            "keys": {"video": False, "zernio": True},
        }
    )
    assert "GiftMo" in text
    assert "Birthday Mini" in text
    assert "Hidden" not in text
    assert "1. Birthday surprise" in text
    assert "Birthday surprise is in_production" in text


def test_action_command_maps_a_spoken_decision():
    assert action_command({"name": "plan", "note": "birthday boxes"}) == "/plan birthday boxes"
    assert action_command({"name": "approve", "index": 2}) == "/approve 2"
    assert action_command({"name": "make", "index": "1"}) == "/make 1"
    assert action_command({"name": "publish", "index": 0}) is None
    assert action_command({"name": "invent"}) is None


def test_parse_decision_accepts_fenced_json():
    decision = parse_decision('```json\n{"say": "Planning now.", "action": {"name": "plan", "note": "birthdays"}}\n```')
    assert decision["say"] == "Planning now."
    assert action_command(decision["action"]) == "/plan birthdays"


def test_voice_runs_the_work_and_can_name_a_niche():
    from core.assistant.content_assistant import interpret_speech

    assert interpret_speech("Approve the first idea") == (None, "/approve 1")
    assert interpret_speech("Reject number two") == (None, "/reject 2")
    assert interpret_speech("Plan a video about password managers for the tech channel")[0] == "tech"
    assert "password managers" in interpret_speech("Plan a video about password managers for the tech channel")[1]
    assert interpret_speech("Switch to GiftMo") == ("giftmo", None)
    assert interpret_speech("What is happening this week?") == (None, None)
    assert interpret_speech("Set strategies to five") == (None, "/count 5")
    assert interpret_speech("Use Remotion") == (None, "/video remotion")
    assert interpret_speech("Switch to the video API") == (None, "/video veo")
    assert interpret_speech("Render the first idea") == (None, "/render 1")
    assert interpret_speech("Generate the second with Veo") == (None, "/veo 2")
    assert interpret_speech("Clear the first analytics post") == (None, "/clear 1")
    assert interpret_speech("Turn off the gates") == (None, "/gate both off")
    assert action_command({"name": "count", "count": 4}) == "/count 4"
    assert action_command({"name": "video", "source": "human"}) == "/video human"
    assert action_command({"name": "schedule", "weekday": 5, "hour": 9, "minute": 0}) == "/schedule 5 9 0"
