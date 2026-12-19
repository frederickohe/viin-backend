"""One content assistant for the web and Telegram.

It reads the live marketing workspace, can start the next piece of work,
and returns a short reply that can be spoken.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Optional

from core.tts.speech_text import briefing_text_for_speech
from core.webhooks.service.telegram_content import ContentTelegram, command_parts

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

_ACTIONS = {
    "week": "/week",
    "queue": "/queue",
    "review": "/review",
    "lesson": "/lesson",
    "plan": "/plan",
    "approve": "/approve",
    "reject": "/reject",
    "make": "/make",
    "render": "/render",
    "veo": "/veo",
    "creator": "/creator",
    "publish": "/publish",
    "settings": "/settings",
    "analytics": "/analytics",
}

_VIDEO_WORDS = {
    "remotion": "remotion",
    "animation": "remotion",
    "animate": "remotion",
    "veo": "veo",
    "api": "veo",
    "video": "veo",
    "human": "human",
    "person": "human",
    "creator": "human",
}

_WEEKDAYS = {
    "monday": 0,
    "mon": 0,
    "tuesday": 1,
    "tue": 1,
    "wednesday": 2,
    "wed": 2,
    "thursday": 3,
    "thu": 3,
    "friday": 4,
    "fri": 4,
    "saturday": 5,
    "sat": 5,
    "sunday": 6,
    "sun": 6,
}

_SYSTEM = """You are Viin, one content assistant for every niche this owner runs.
The active niche is marked in the workspace. GiftMo is the shop. Tech Man Fred is the owner's own channel for everyday Ghanaians, filmed by them.
Use only the facts below. Do not invent packages, prices, metrics, posts, or viewer counts.
You can start work by choosing one action. If the person is only asking what is happening, leave action null and answer from the workspace.
Reply with JSON only, no markdown:
{"say": "a short spoken reply, two or three sentences", "action": null}
or
{"say": "what you are doing, in one or two sentences", "action": {"name": "plan", "index": null, "note": ""}}
Action names: week, queue, review, lesson, plan, approve, reject, make, render, veo, creator, publish, settings, count, video, analytics, clear, gate, schedule.
approve, reject, make, render, veo, creator, publish, and clear need index, the number from the list.
plan may include a note. make uses the saved video setting. render forces a Remotion animation. veo forces the video generation API. creator assigns a person.
count sets how many strategies each run writes, from 1 to 8, and it is saved. video sets the saved engine to remotion, veo, or human.
gate sets which to generation, posting, or both, and on to true or false. schedule sets weekday 0-6 (Monday is 0), hour, and minute.
clear hides one analytics row. The live post stays up. settings and analytics only read.
If the person names another niche, set "niche" to that niche's name and still include the action to run there.
A request to plan, approve, reject, generate, assign, or publish must include that action. Do not only describe it.
"""

_INDEX_WORDS = {
    "first": 1,
    "one": 1,
    "1": 1,
    "second": 2,
    "two": 2,
    "2": 2,
    "third": 3,
    "three": 3,
    "3": 3,
    "fourth": 4,
    "four": 4,
    "4": 4,
    "fifth": 5,
    "five": 5,
    "5": 5,
    "sixth": 6,
    "six": 6,
    "6": 6,
    "seventh": 7,
    "seven": 7,
    "7": 7,
    "eighth": 8,
    "eight": 8,
    "8": 8,
}

_NICHE_HINTS = (
    (r"\btech channel\b|\bpersonal channel\b|\bfor tech\b|\bon tech\b|\bswitch to tech\b|\btech\b", "tech"),
    (r"\bgiftmo\b|\bgift shop\b|\bshop channel\b|\bon giftmo\b|\bswitch to giftmo\b", "giftmo"),
)


@dataclass
class AssistantTurn:
    text: str
    speech: str
    markup: Optional[dict]
    audio: Optional[bytes]


def workspace_brief(workspace: dict) -> str:
    business = workspace.get("business") or {}
    lines = [
        "Niches: "
        + (
            "; ".join(
                f"{agent.get('name')} ({'active' if agent.get('active') else agent.get('kind') or 'available'})"
                for agent in (workspace.get("agents") or [])
            )
            or "only the active one"
        ),
        f"Active niche: {business.get('name') or 'This business'} ({business.get('kind') or 'business'})",
        f"Market: {business.get('market') or ''}".rstrip(),
        f"Objective: {business.get('objectives') or ''}".rstrip(),
        f"Today: {workspace.get('server_today') or ''}".rstrip(),
        (
            f"Saved settings: {business.get('strategy_count') or 3} strategies per run, "
            f"video is {business.get('content_source') or 'remotion'}, "
            f"generation gate {'on' if business.get('gate_generation', True) else 'off'}, "
            f"posting gate {'on' if business.get('gate_posting', True) else 'off'}, "
            f"plan runs {_weekday_name(business.get('trigger_weekday', 5))} "
            f"{int(business.get('trigger_hour') or 0):02d}:{int(business.get('trigger_minute') or 0):02d}."
        ),
    ]
    if (business.get("kind") or "") == "personal":
        lines.append("Channel: " + (business.get("description") or "No channel description yet."))
    else:
        stock = [item.get("name") for item in workspace.get("catalog") or [] if item.get("available") and item.get("name")]
        lines.append("In stock: " + (", ".join(stock[:12]) if stock else "nothing marked in stock"))
    week = workspace.get("week") or {}
    ideas = week.get("ideas") or []
    if not ideas:
        lines.append("No content ideas for this week.")
    else:
        lines.append(f"Week of {week.get('week_of')}:")
        for index, idea in enumerate(ideas, start=1):
            lines.append(
                f"{index}. {idea.get('title')} [{idea.get('status')}] {idea.get('suggested_day') or ''} {str(idea.get('concept') or '')[:140]}".strip()
            )
    ideas_by_id = {idea.get("id"): idea for idea in ((workspace.get("week") or {}).get("ideas") or [])}
    for task in (workspace.get("tasks") or [])[:6]:
        title = (ideas_by_id.get(task.get("idea_id")) or {}).get("title") or "a task"
        lines.append(f"Production: {title} is {task.get('status')} via {task.get('path') or 'a creator'}")
        if task.get("error"):
            lines.append(f"Production note: {str(task.get('error'))[:160]}")
    pending = 0
    approved = 0
    for task in workspace.get("tasks") or []:
        for version in task.get("versions") or []:
            if version.get("review_status") == "pending":
                pending += 1
            elif version.get("review_status") == "approved":
                approved += 1
    lines.append(f"Cuts waiting for review: {pending}. Approved and not yet the publish list: {approved}.")
    jobs = workspace.get("jobs") or []
    if jobs:
        latest = jobs[0]
        lines.append(
            f"Latest publish: {latest.get('platform') or 'channel'} is {latest.get('status')}"
            + (f" at {latest.get('public_url')}" if latest.get("public_url") else "")
        )
    lessons = workspace.get("lessons") or []
    if lessons and lessons[0].get("body"):
        lines.append("Latest lesson: " + str(lessons[0]["body"])[:240])
    keys = workspace.get("keys") or {}
    lines.append(
        "Remotion is "
        + ("ready" if keys.get("remotion") else "not configured")
        + ". The video API is "
        + ("ready" if keys.get("video") else "not configured")
        + ". Publishing is "
        + ("connected" if keys.get("zernio") else "not connected")
        + "."
    )
    return "\n".join(line for line in lines if line)


def parse_decision(raw: str) -> dict:
    cleaned = (raw or "").strip()
    cleaned = re.sub(r"^```(?:json)?", "", cleaned).strip()
    cleaned = re.sub(r"```$", "", cleaned).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start < 0 or end <= start:
            return {"say": "", "action": None}
        try:
            parsed = json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError:
            return {"say": "", "action": None}
    if not isinstance(parsed, dict):
        return {"say": "", "action": None}
    action = parsed.get("action")
    if not isinstance(action, dict):
        action = None
    return {"say": str(parsed.get("say") or "").strip(), "action": action}


def _weekday_name(value) -> str:
    names = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    try:
        index = int(value)
    except (TypeError, ValueError):
        index = 5
    if index < 0 or index > 6:
        index = 5
    return names[index]


def _action_index(action: dict) -> Optional[int]:
    try:
        index = int(action.get("index"))
    except (TypeError, ValueError):
        return None
    if index < 1:
        return None
    return index


def action_command(action: Optional[dict]) -> Optional[str]:
    if not action:
        return None
    name = str(action.get("name") or "").strip().lower()
    if name == "switch":
        return None
    if name == "count":
        try:
            count = int(action.get("count") if action.get("count") is not None else action.get("index"))
        except (TypeError, ValueError):
            return None
        if count < 1 or count > 8:
            return None
        return f"/count {count}"
    if name == "video":
        source = _VIDEO_WORDS.get(str(action.get("source") or action.get("note") or "").strip().lower())
        return f"/video {source}" if source else None
    if name == "clear":
        index = _action_index(action)
        return f"/clear {index}" if index else None
    if name == "gate":
        which = str(action.get("which") or "both").strip().lower()
        if which not in {"generation", "posting", "both"}:
            return None
        enabled = action.get("on")
        if isinstance(enabled, str):
            enabled = enabled.strip().lower() in {"1", "true", "on", "yes"}
        return f"/gate {which} {'on' if enabled else 'off'}"
    if name == "schedule":
        try:
            weekday = int(action.get("weekday"))
            hour = int(action.get("hour") if action.get("hour") is not None else 9)
            minute = int(action.get("minute") if action.get("minute") is not None else 0)
        except (TypeError, ValueError):
            return None
        if weekday < 0 or weekday > 6 or hour < 0 or hour > 23 or minute < 0 or minute > 59:
            return None
        return f"/schedule {weekday} {hour} {minute}"
    base = _ACTIONS.get(name)
    if not base:
        return None
    if name == "plan":
        note = str(action.get("note") or "").strip()
        return f"{base} {note}".strip()
    if name in {"approve", "reject", "make", "render", "veo", "creator", "publish"}:
        index = _action_index(action)
        if index is None:
            return None
        return f"{base} {index}"
    return base


def _spoken_index(text: str) -> Optional[int]:
    match = re.search(
        r"\b(first|second|third|fourth|fifth|sixth|seventh|eighth|one|two|three|four|five|six|seven|eight|[1-8])\b",
        text,
    )
    if not match:
        return None
    return _INDEX_WORDS.get(match.group(1))


def interpret_speech(text: str) -> tuple[Optional[str], Optional[str]]:
    """Pull a niche and an executable command out of typed or spoken text."""
    lowered = " ".join((text or "").lower().split())
    if not lowered or lowered.startswith("/"):
        return None, None
    hint = None
    for pattern, name in _NICHE_HINTS:
        if re.search(pattern, lowered):
            hint = name
            lowered = re.sub(pattern, " ", lowered)
            break
    if hint is None:
        switch = re.search(
            r"\b(?:switch|change|move|work)(?: over)? to (?:the |my )?([a-z0-9][a-z0-9 &'-]{1,40})",
            lowered,
        )
        if switch:
            target = switch.group(1).strip(" .")
            if target.split()[0] not in {"remotion", "animation", "veo", "video", "human", "person", "api"}:
                hint = target
                lowered = lowered.replace(switch.group(0), " ")
    lowered = re.sub(r"\s+", " ", lowered).strip(" .,")
    if re.search(r"\bsettings\b", lowered):
        return hint, "/settings"
    count_request = re.search(r"\bstrateg", lowered) and re.search(r"\b(set|change|use|write|want|make it|give me)\b", lowered)
    spoken_count = _spoken_index(lowered)
    if count_request and spoken_count:
        return hint, f"/count {spoken_count}"
    if re.search(r"\b(use|switch to|set|default to)\b", lowered):
        if re.search(r"\b(remotion|animation)\b", lowered):
            return hint, "/video remotion"
        if re.search(r"\b(video api|veo|video generation)\b", lowered):
            return hint, "/video veo"
        if re.search(r"\b(a person|human creator|a creator)\b", lowered):
            return hint, "/video human"
    if re.search(r"\b(automatic|autonomous)\b", lowered) or re.search(r"\bturn off (the |both )?gates\b", lowered):
        return hint, "/gate both off"
    if re.search(r"\b(require approval|turn on (the |both )?gates|human gates)\b", lowered):
        return hint, "/gate both on"
    if re.search(r"\b(generation gate|strategy approval)\b", lowered):
        state = "off" if re.search(r"\b(off|skip|disable|without)\b", lowered) else "on"
        return hint, f"/gate generation {state}"
    if re.search(r"\b(posting gate|publish approval)\b", lowered):
        state = "off" if re.search(r"\b(off|skip|disable|without)\b", lowered) else "on"
        return hint, f"/gate posting {state}"
    schedule = re.search(
        r"\b(?:schedule|plan runs|run every|planning day)\b.*\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b(?: at | )(\d{1,2})(?::(\d{2}))?\b",
        lowered,
    )
    if schedule:
        weekday = _WEEKDAYS[schedule.group(1)]
        hour = int(schedule.group(2))
        minute = int(schedule.group(3) or 0)
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return hint, f"/schedule {weekday} {hour} {minute}"
    if re.search(r"\b(analytics|metrics)\b", lowered) and re.search(r"\b(clear|remove|hide|drop)\b", lowered):
        return hint, f"/clear {spoken_count or 1}"
    if re.search(r"\b(show|open|check) (me )?(the )?(analytics|metrics)\b", lowered):
        return hint, "/analytics"
    if re.match(r"^(what|which|how|why|when|who)\b", lowered):
        return hint, None
    index = spoken_count or 1
    if re.search(r"\bapprov", lowered):
        return hint, f"/approve {index if _spoken_index(lowered) else 1}"
    if re.search(r"\breject", lowered):
        return hint, f"/reject {index if _spoken_index(lowered) else 1}"
    if re.search(r"\bpublish", lowered):
        return hint, f"/publish {index if _spoken_index(lowered) else 1}"
    if re.search(r"\brender\b|\banimat", lowered):
        return hint, f"/render {index if spoken_count else 1}"
    if re.search(r"\b(video api|veo)\b", lowered):
        return hint, f"/veo {index if spoken_count else 1}"
    if re.search(r"\b(generate|make)( the| this| an| a)? (video|cut|idea|one)?\b", lowered) or re.search(
        r"\bmake (it|this|one|[1-8])\b", lowered
    ):
        return hint, f"/make {index if spoken_count else 1}"
    if re.search(r"\bassign\b|\bcreator\b", lowered):
        return hint, f"/creator {index if _spoken_index(lowered) else 1}"
    if re.search(r"\b(plan|draft)\b", lowered):
        note = re.sub(
            r"^(please |can you |could you )*(plan|draft)( this week| the week| a video| a post| me something)?",
            "",
            lowered,
        ).strip(" .")
        note = re.sub(r"^(about|on|for|around)\s+", "", note)
        return hint, f"/plan {note}".strip()
    if re.fullmatch(r"(show( me)? (the )?week|this week|week)", lowered):
        return hint, "/week"
    if re.search(r"\breview\b", lowered) and re.search(r"\b(cut|video|open|waiting|needs)\b", lowered):
        return hint, "/review"
    return hint, None


class ContentAssistant:
    def __init__(self, db: "Session"):
        self.db = db
        self.content = ContentTelegram(db)

    def turn(self, owner_user_id: str, text: str) -> AssistantTurn:
        incoming = (text or "").strip()
        if not incoming:
            return self._pack("Send a question, or ask me to plan the week.", None)
        command, _rest = command_parts(incoming)
        if command or incoming.startswith("m:"):
            shown, markup = self.content.reply(owner_user_id, incoming)
            return self._pack(shown, markup)
        hint, spoken = interpret_speech(incoming)
        switched = self._use_niche(owner_user_id, hint)
        if spoken:
            shown, markup = self.content.reply(owner_user_id, spoken)
            return self._pack(self._with_switch(switched, shown), markup, speech=self._with_switch(switched, shown))
        if switched:
            shown, markup = self.content.reply(owner_user_id, "/week")
            return self._pack(self._with_switch(switched, shown), markup)
        decision = self._decide(owner_user_id, incoming)
        if decision is None:
            shown, markup = self.content.reply(owner_user_id, incoming)
            return self._pack(shown, markup)
        self._use_niche(owner_user_id, str((decision.get("action") or {}).get("niche") or ""))
        command_text = action_command(decision.get("action"))
        if not command_text:
            say = decision.get("say") or "I can plan the week, approve an idea, or check what is in production."
            return self._pack(say, None)
        shown, markup = self.content.reply(owner_user_id, command_text)
        say = decision.get("say") or ""
        spoken = say or shown
        return self._pack(shown if shown else say, markup, speech=spoken)

    def _agent_rows(self, owner_user_id: str) -> list:
        from core.marketing.service.records import businesses_for

        self.content.marketing.ensure(owner_user_id)
        return businesses_for(self.db, owner_user_id)

    def _use_niche(self, owner_user_id: str, hint: str) -> str:
        wanted = (hint or "").strip()
        if not wanted:
            return ""
        rows = self._agent_rows(owner_user_id)
        target = self._match_niche(rows, wanted)
        if target is None and wanted.lower() in {"tech", "personal"}:
            self.content.marketing.open_personal(owner_user_id)
            return "Tech"
        if target is None or target.active:
            return ""
        self.content.marketing.activate_agent(owner_user_id, target.id)
        return target.name or wanted

    @staticmethod
    def _match_niche(rows: list, hint: str):
        lowered = hint.lower()
        if lowered in {"tech", "personal"}:
            return next((row for row in rows if (row.kind or "") == "personal"), None)
        if lowered in {"giftmo", "shop", "business"}:
            return next((row for row in rows if (row.kind or "") != "personal"), None)
        for row in rows:
            name = (row.name or "").lower()
            if name and (name == lowered or lowered in name or name in lowered):
                return row
        return None

    @staticmethod
    def _with_switch(name: str, text: str) -> str:
        if not name:
            return text
        return f"Switched to {name}.\n\n{text}"

    def turn_from_audio(self, owner_user_id: str, audio_bytes: bytes, filename: str) -> AssistantTurn:
        transcript = transcribe(audio_bytes, filename)
        if not transcript:
            return self._pack("I couldn't catch that. Try again, or type it.", None)
        result = self.turn(owner_user_id, transcript)
        result.transcript = transcript
        return result

    def _decide(self, owner_user_id: str, text: str) -> dict:
        try:
            workspace = self.content.marketing.workspace(owner_user_id, sync=False)
        except (LookupError, ValueError) as exc:
            return {"say": str(exc), "action": None}
        from core.marketing.llm import complete

        raw = complete(_SYSTEM, f"Workspace:\n{workspace_brief(workspace)}\n\nPerson said:\n{text[:2000]}", max_tokens=400)
        if not raw:
            return None
        return parse_decision(raw)

    def _pack(self, text: str, markup: Optional[dict], *, speech: Optional[str] = None) -> AssistantTurn:
        shown = (text or "").strip() or "I don't have a reply for that yet."
        spoken = briefing_text_for_speech(speech or shown)[:700]
        audio = None
        if spoken:
            from core.tts.elevenlabs import synthesize

            audio = synthesize(spoken)
        turn = AssistantTurn(text=shown, speech=spoken, markup=markup, audio=audio)
        turn.transcript = ""
        return turn


def transcribe(audio_bytes: bytes, filename: str) -> str:
    if not audio_bytes:
        return ""
    try:
        from core.nlu.service.llmclient import LLMClient

        text = LLMClient().transcribe_audio_from_bytes(audio_bytes, filename or "audio.ogg")
    except Exception as exc:
        logger.warning("Content assistant transcription failed: %s", exc)
        return ""
    return (text or "").strip()
