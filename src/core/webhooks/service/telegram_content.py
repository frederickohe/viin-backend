"""Telegram control surface for the marketing content agent."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

START_MESSAGE = (
    "Hi, I'm Viin — your content agent.\n\n"
    "I plan the week's posts, wait for your approval, then follow each idea through "
    "production and review. Nothing goes live from this chat until you approve the cut.\n\n"
    "First time here?\n"
    "1. Create your account on the Viin website\n"
    "2. Verify your phone via OTP\n"
    "3. Connect this chat:\n"
    "link 0247291736\n\n"
    "Then try:\n"
    "• /week — this week's ideas\n"
    "• /plan — draft ideas\n"
    "• /queue — videos in production\n"
    "• /review — cuts waiting on you\n"
    "• /help — every command"
)

HELP_MESSAGE = (
    "Content agent\n\n"
    "Plan\n"
    "• /week — ideas for this week\n"
    "• /plan — draft ideas from the catalog\n"
    "• /plan birthday boxes for people abroad — draft with that direction\n"
    "• /approve 1 — approve idea 1\n"
    "• /reject 2 — reject idea 2\n\n"
    "Production\n"
    "• /queue — tasks and scripts\n"
    "• /make 1 — produce idea 1 with the saved video setting\n"
    "• /render 1 — render idea 1 as a Remotion animation\n"
    "• /veo 1 — generate idea 1 with the video API\n"
    "• /creator 1 — assign idea 1 to a person\n\n"
    "Review\n"
    "• /review — cuts waiting for a decision\n"
    "• /publish 1 — publish approved cut 1\n"
    "• /lesson — write what this week taught us\n"
    "• /analytics — post results\n"
    "• /clear 1 — hide analytics row 1; the live post stays up\n\n"
    "Saved settings\n"
    "• /settings — strategy count, video engine, gates, and schedule\n"
    "• /count 5 — save how many strategies each run writes (1 to 8)\n"
    "• /video remotion — save Remotion, or veo, or human\n"
    "• /gate both off — turn both approval gates off\n"
    "• /schedule 5 9 0 — plan every Saturday at 09:00 (Monday is 0)\n\n"
    "Account\n"
    "• /link — connect this chat\n"
    "• /unlink — disconnect this chat\n\n"
    "You can also send a direction in plain text, or a voice note.\n"
    "Focus on birthday boxes for people sending gifts home."
)

LINK_MESSAGE = (
    "To connect this chat to your content agent, send:\n"
    "link 0247291736\n\n"
    "Replace 0247291736 with the phone number on your Viin account."
)

CONTENT_BOT_COMMANDS: list[dict[str, str]] = [
    {"command": "start", "description": "Open the content agent"},
    {"command": "help", "description": "Content commands"},
    {"command": "link", "description": "Connect your Viin phone number"},
    {"command": "unlink", "description": "Disconnect this chat"},
    {"command": "week", "description": "This week's content ideas"},
    {"command": "plan", "description": "Draft this week's ideas"},
    {"command": "queue", "description": "Videos in production"},
    {"command": "review", "description": "Cuts waiting for approval"},
    {"command": "lesson", "description": "Write this week's lesson"},
    {"command": "settings", "description": "Saved flow settings"},
    {"command": "analytics", "description": "Post results"},
]

SHORT_NOTE_MESSAGE = (
    "Send /week, /plan, /queue, or /review.\n\n"
    "A longer note becomes the planning direction, for example:\n"
    "Focus on birthday boxes for people sending gifts home."
)

_NUMBERED = {
    "/approve": "approve",
    "/reject": "reject",
    "/make": "make",
    "/render": "render",
    "/veo": "veo",
    "/creator": "creator",
    "/publish": "publish",
    "/clear": "clear",
}

_WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_VIDEO_LABELS = {"remotion": "Remotion animation", "veo": "video generation API", "human": "a person"}

_VIEWS = {"/week": "week", "/queue": "queue", "/review": "review", "/lesson": "lesson"}


def command_parts(text: str) -> tuple[str, str]:
    raw = (text or "").strip()
    if not raw.startswith("/"):
        return "", raw
    head, _, rest = raw.partition(" ")
    return head.split("@", 1)[0].lower(), rest.strip()


def _clip(text: str, limit: int) -> str:
    compact = " ".join((text or "").split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 1].rstrip() + "…"


def _idea_line(index: int, idea: dict) -> str:
    platforms = ", ".join(idea.get("platforms") or [])
    bits = [
        f"{index}. {idea.get('title') or 'Untitled'}",
        " · ".join(
            part
            for part in (idea.get("objective") or "", idea.get("suggested_day") or "", idea.get("status") or "")
            if part
        ),
    ]
    if idea.get("concept"):
        bits.append(_clip(idea["concept"], 220))
    if idea.get("why"):
        bits.append("Why: " + _clip(idea["why"], 160))
    if platforms:
        bits.append(platforms)
    return "\n".join(bits)


def format_week(workspace: dict, *, prefix: str = "") -> str:
    business = workspace.get("business") or {}
    week = workspace.get("week")
    name = business.get("name") or "Your business"
    lines = [prefix.strip(), f"{name} content"] if prefix.strip() else [f"{name} content"]
    if not week or not week.get("ideas"):
        count = (workspace.get("business") or {}).get("strategy_count") or 3
        lines.append(f"No ideas yet for this week. Send /plan to draft {count} from what is in stock.")
        return "\n\n".join(line for line in lines if line)
    lines.append(f"Week of {week.get('week_of')} · {week.get('source') or 'plan'}")
    lines.extend(_idea_line(index, idea) for index, idea in enumerate(week["ideas"], start=1))
    lines.append("Use the buttons, or /approve 1 and /reject 2.")
    return "\n\n".join(lines)


def format_queue(workspace: dict, *, prefix: str = "") -> str:
    ideas = {idea["id"]: idea for idea in ((workspace.get("week") or {}).get("ideas") or [])}
    tasks = workspace.get("tasks") or []
    lines = [prefix.strip()] if prefix.strip() else []
    lines.append("Production")
    if not tasks:
        lines.append("Approved ideas show up here once you send /make or /creator.")
        return "\n\n".join(lines)
    for index, task in enumerate(tasks, start=1):
        idea = ideas.get(task.get("idea_id")) or {}
        title = idea.get("title") or "Task"
        detail = " · ".join(part for part in (task.get("path") or "", task.get("status") or "", task.get("assignee") or "") if part)
        bits = [f"{index}. {title}", detail]
        if task.get("script"):
            bits.append(_clip(task["script"], 280))
        if task.get("error"):
            bits.append(_clip(task["error"], 180))
        lines.append("\n".join(bit for bit in bits if bit))
    return "\n\n".join(lines)


def format_review(workspace: dict, *, prefix: str = "") -> str:
    ideas = {idea["id"]: idea for idea in ((workspace.get("week") or {}).get("ideas") or [])}
    lines = [prefix.strip()] if prefix.strip() else []
    lines.append("Review")
    shown = 0
    for task in workspace.get("tasks") or []:
        title = (ideas.get(task.get("idea_id")) or {}).get("title") or "Cut"
        for version in task.get("versions") or []:
            shown += 1
            bits = [f"{shown}. {title} · v{version.get('version_no')} · {version.get('review_status')}"]
            if version.get("video_url"):
                bits.append(version["video_url"])
            if version.get("caption"):
                bits.append(_clip(version["caption"], 220))
            lines.append("\n".join(bits))
    if shown == 0:
        lines.append("No cuts are in review yet.")
    else:
        lines.append("Approve a cut from the buttons, then /publish 1.")
    return "\n\n".join(lines)


def _pending_versions(workspace: dict) -> list[dict]:
    rows = []
    for task in workspace.get("tasks") or []:
        for version in task.get("versions") or []:
            if version.get("review_status") == "pending":
                rows.append(version)
    return rows


def _approved_versions(workspace: dict) -> list[dict]:
    rows = []
    for task in workspace.get("tasks") or []:
        for version in task.get("versions") or []:
            if version.get("review_status") == "approved":
                rows.append(version)
    return rows


def _button(text: str, data: str) -> dict[str, str]:
    return {"text": text[:32], "callback_data": data[:64]}


def week_keyboard(workspace: dict) -> Optional[dict]:
    ideas = ((workspace.get("week") or {}).get("ideas") or [])
    task_ids = {task.get("idea_id") for task in (workspace.get("tasks") or []) if task.get("status") not in {"rejected", "failed"}}
    rows = []
    for index, idea in enumerate(ideas, start=1):
        idea_id = str(idea.get("id") or "")
        if not idea_id:
            continue
        if idea.get("status") == "proposed":
            rows.append([_button(f"Approve {index}", f"m:a:{idea_id}"), _button(f"Reject {index}", f"m:r:{idea_id}")])
        elif idea.get("status") == "approved" and idea_id not in task_ids:
            rows.append(
                [
                    _button(f"Animate {index}", f"m:rm:{idea_id}"),
                    _button(f"Video {index}", f"m:vo:{idea_id}"),
                    _button(f"Person {index}", f"m:hu:{idea_id}"),
                ]
            )
    if not rows:
        return None
    return {"inline_keyboard": rows[:8]}


def review_keyboard(workspace: dict) -> Optional[dict]:
    rows = []
    for index, version in enumerate(_pending_versions(workspace), start=1):
        version_id = str(version.get("id") or "")
        if version_id:
            rows.append(
                [
                    _button(f"Approve cut {index}", f"m:va:{version_id}"),
                    _button(f"Changes {index}", f"m:vr:{version_id}"),
                ]
            )
    for index, version in enumerate(_approved_versions(workspace), start=1):
        version_id = str(version.get("id") or "")
        if version_id:
            rows.append([_button(f"Publish {index}", f"m:vp:{version_id}")])
    if not rows:
        return None
    return {"inline_keyboard": rows[:8]}


class ContentTelegram:
    def __init__(self, db: "Session"):
        from core.marketing.service.marketing_service import MarketingService

        self.db = db
        self.marketing = MarketingService(db)

    def reply(self, owner_user_id: str, text: str) -> tuple[str, Optional[dict]]:
        command, rest = command_parts(text)
        if command == "/plan":
            return self._plan(owner_user_id, rest)
        if command == "/settings":
            return self._settings(owner_user_id)
        if command == "/count":
            return self._count(owner_user_id, rest)
        if command == "/video":
            return self._video(owner_user_id, rest)
        if command == "/gate":
            return self._gate(owner_user_id, rest)
        if command == "/schedule":
            return self._schedule(owner_user_id, rest)
        if command == "/analytics":
            return self._analytics(owner_user_id)
        if command in _VIEWS:
            return self._view(owner_user_id, _VIEWS[command])
        if command in _NUMBERED:
            return self._numbered(owner_user_id, _NUMBERED[command], rest)
        if text.startswith("m:"):
            return self._callback(owner_user_id, text)
        note = (text or "").strip()
        if len(note) < 20:
            return SHORT_NOTE_MESSAGE, None
        return self._plan(owner_user_id, note, prefix="Using that as this week's direction.")

    def _workspace(self, owner_user_id: str) -> dict:
        return self.marketing.workspace(owner_user_id, sync=False)

    def _view(self, owner_user_id: str, kind: str, *, prefix: str = "", workspace: Optional[dict] = None):
        try:
            workspace = workspace or self._workspace(owner_user_id)
        except (LookupError, ValueError) as exc:
            return str(exc), None
        if kind == "lesson":
            try:
                workspace = self.marketing.write_lesson(owner_user_id)
            except (LookupError, ValueError) as exc:
                return str(exc), None
            lesson = (workspace.get("lessons") or [{}])[0].get("body") or "Lesson saved."
            return _clip(lesson, 3500), None
        if kind == "queue":
            return format_queue(workspace, prefix=prefix), None
        if kind == "review":
            return format_review(workspace, prefix=prefix), review_keyboard(workspace)
        return format_week(workspace, prefix=prefix), week_keyboard(workspace)

    def _plan(self, owner_user_id: str, note: str, *, prefix: str = "") -> tuple[str, Optional[dict]]:
        note = (note or "").strip()
        if not note:
            current = self._workspace(owner_user_id)
            week = current.get("week") or {}
            if week.get("ideas"):
                return self._view(
                    owner_user_id,
                    "week",
                    prefix="This week already has ideas. Send /plan plus a direction to add more.",
                    workspace=current,
                )
        try:
            workspace = self.marketing.run_strategy(owner_user_id, owner_note=note, replace=False)
        except (LookupError, ValueError) as exc:
            return str(exc), None
        return self._view(owner_user_id, "week", prefix=prefix or "Drafted this week's ideas.", workspace=workspace)

    def _numbered(self, owner_user_id: str, action: str, rest: str) -> tuple[str, Optional[dict]]:
        try:
            index = int(rest.split()[0])
        except (IndexError, ValueError):
            return f"Send /{action} and the number from the list, for example /{action} 1.", None
        workspace = self._workspace(owner_user_id)
        if action in {"approve", "reject", "make", "render", "veo", "creator"}:
            ideas = ((workspace.get("week") or {}).get("ideas") or [])
            if index < 1 or index > len(ideas):
                return "That number is not on this week's list. Send /week to see it.", None
            idea = ideas[index - 1]
            if action == "approve":
                return self._mutate(owner_user_id, "week", lambda: self.marketing.decide_idea(owner_user_id, idea["id"], "approve", ""), f"Approved {index}.")
            if action == "reject":
                return self._mutate(owner_user_id, "week", lambda: self.marketing.decide_idea(owner_user_id, idea["id"], "reject", ""), f"Rejected {index}.")
            if action == "make":
                return self._mutate(owner_user_id, "queue", lambda: self.marketing.open_task(owner_user_id, idea["id"], "ai", ""), f"Production started for {index} with the saved video setting.")
            if action == "render":
                return self._mutate(owner_user_id, "queue", lambda: self.marketing.open_task(owner_user_id, idea["id"], "remotion", ""), f"Remotion render started for {index}.")
            if action == "veo":
                return self._mutate(owner_user_id, "queue", lambda: self.marketing.open_task(owner_user_id, idea["id"], "veo", ""), f"Video generation started for {index}.")
            return self._mutate(owner_user_id, "queue", lambda: self.marketing.open_task(owner_user_id, idea["id"], "human", "Creator"), f"Assigned {index} to a creator.")
        if action == "clear":
            return self._clear(owner_user_id, index)
        versions = _approved_versions(workspace)
        if index < 1 or index > len(versions):
            return "That cut is not approved yet. Send /review.", None
        version = versions[index - 1]
        return self._mutate(owner_user_id, "review", lambda: self.marketing.publish_version(owner_user_id, version["id"], True), f"Publishing cut {index}.")

    def _callback(self, owner_user_id: str, data: str) -> tuple[str, Optional[dict]]:
        parts = data.split(":", 2)
        if len(parts) < 2:
            return SHORT_NOTE_MESSAGE, None
        kind = parts[1]
        target = parts[2] if len(parts) > 2 else ""
        if kind == "plan":
            return self._plan(owner_user_id, "")
        if kind in {"week", "queue", "review"}:
            return self._view(owner_user_id, kind)
        if kind == "a":
            return self._mutate(owner_user_id, "week", lambda: self.marketing.decide_idea(owner_user_id, target, "approve", ""), "Approved.")
        if kind == "r":
            return self._mutate(owner_user_id, "week", lambda: self.marketing.decide_idea(owner_user_id, target, "reject", ""), "Rejected.")
        if kind == "ai":
            return self._mutate(owner_user_id, "queue", lambda: self.marketing.open_task(owner_user_id, target, "ai", ""), "Production started with the saved video setting.")
        if kind == "rm":
            return self._mutate(owner_user_id, "queue", lambda: self.marketing.open_task(owner_user_id, target, "remotion", ""), "Remotion render started.")
        if kind == "vo":
            return self._mutate(owner_user_id, "queue", lambda: self.marketing.open_task(owner_user_id, target, "veo", ""), "Video generation started.")
        if kind == "hu":
            return self._mutate(owner_user_id, "queue", lambda: self.marketing.open_task(owner_user_id, target, "human", "Creator"), "Assigned to a creator.")
        if kind == "va":
            return self._mutate(owner_user_id, "review", lambda: self.marketing.review_version(owner_user_id, target, "approve", "", None), "Cut approved.")
        if kind == "vr":
            return self._mutate(owner_user_id, "review", lambda: self.marketing.review_version(owner_user_id, target, "revision", "Please revise", None), "Sent back for changes.")
        if kind == "vp":
            return self._mutate(owner_user_id, "review", lambda: self.marketing.publish_version(owner_user_id, target, True), "Publishing.")
        return SHORT_NOTE_MESSAGE, None

    def _settings(self, owner_user_id: str) -> tuple[str, Optional[dict]]:
        try:
            workspace = self._workspace(owner_user_id)
        except (LookupError, ValueError) as exc:
            return str(exc), None
        business = workspace.get("business") or {}
        source = business.get("content_source") or "remotion"
        weekday = int(business.get("trigger_weekday") if business.get("trigger_weekday") is not None else 5)
        hour = int(business.get("trigger_hour") or 0)
        minute = int(business.get("trigger_minute") or 0)
        day = _WEEKDAY_NAMES[weekday] if 0 <= weekday <= 6 else "Saturday"
        text = "\n".join(
            [
                "Saved settings",
                f"Strategies per run: {business.get('strategy_count') or 3}",
                f"Video: {_VIDEO_LABELS.get(source, source)}",
                f"Strategy approval: {'on' if business.get('gate_generation', True) else 'off'}",
                f"Post approval: {'on' if business.get('gate_posting', True) else 'off'}",
                f"Plan runs: {day} {hour:02d}:{minute:02d}",
                "Change them with /count, /video, /gate, or /schedule.",
            ]
        )
        return text, None

    def _count(self, owner_user_id: str, rest: str) -> tuple[str, Optional[dict]]:
        try:
            count = int(rest.split()[0])
        except (IndexError, ValueError):
            return "Send /count and a number from 1 to 8, for example /count 5.", None
        return self._save(owner_user_id, {"strategy_count": count}, f"Each run now writes {count} strategies.")

    def _video(self, owner_user_id: str, rest: str) -> tuple[str, Optional[dict]]:
        word = (rest.split()[0] if rest.split() else "").lower()
        source = {"remotion": "remotion", "animation": "remotion", "veo": "veo", "api": "veo", "human": "human", "person": "human"}.get(word)
        if not source:
            return "Send /video remotion, /video veo, or /video human.", None
        return self._save(owner_user_id, {"content_source": source}, f"Video is now {_VIDEO_LABELS[source]}.")

    def _gate(self, owner_user_id: str, rest: str) -> tuple[str, Optional[dict]]:
        parts = rest.lower().split()
        if len(parts) < 2 or parts[0] not in {"generation", "posting", "both"} or parts[1] not in {"on", "off"}:
            return "Send /gate generation on, /gate posting off, or /gate both off.", None
        enabled = parts[1] == "on"
        if parts[0] == "both":
            fields = {"gate_generation": enabled, "gate_posting": enabled}
        elif parts[0] == "generation":
            fields = {"gate_generation": enabled}
        else:
            fields = {"gate_posting": enabled}
        state = "on" if enabled else "off"
        return self._save(owner_user_id, fields, f"{parts[0].capitalize()} approval is {state}.")

    def _schedule(self, owner_user_id: str, rest: str) -> tuple[str, Optional[dict]]:
        parts = rest.split()
        if len(parts) < 2:
            return "Send /schedule, the weekday 0-6, and the hour, for example /schedule 5 9 0.", None
        try:
            weekday = int(parts[0])
            hour = int(parts[1])
            minute = int(parts[2]) if len(parts) > 2 else 0
        except ValueError:
            return "Send /schedule, the weekday 0-6, and the hour, for example /schedule 5 9 0.", None
        day = _WEEKDAY_NAMES[weekday] if 0 <= weekday <= 6 else ""
        return self._save(
            owner_user_id,
            {"trigger_weekday": weekday, "trigger_hour": hour, "trigger_minute": minute},
            f"Planning now runs {day} at {hour:02d}:{minute:02d}.",
        )

    def _save(self, owner_user_id: str, fields: dict, prefix: str) -> tuple[str, Optional[dict]]:
        try:
            self.marketing.update_business(owner_user_id, fields)
        except (LookupError, ValueError) as exc:
            return str(exc), None
        text, _markup = self._settings(owner_user_id)
        return f"{prefix}\n\n{text}", None

    def _analytics(self, owner_user_id: str, *, prefix: str = "") -> tuple[str, Optional[dict]]:
        try:
            payload = self.marketing.analytics(owner_user_id)
        except (LookupError, ValueError) as exc:
            return str(exc), None
        posts = payload.get("posts") or []
        lines = [prefix.strip()] if prefix.strip() else []
        lines.append("Analytics")
        if not posts:
            lines.append("No posts are in analytics.")
            return "\n\n".join(line for line in lines if line), None
        for index, post in enumerate(posts[:12], start=1):
            label = post.get("url") or post.get("platform") or "Post"
            counts = " · ".join(
                part
                for part in (
                    post.get("platform") or "",
                    f"{post.get('views')} views" if post.get("views") is not None else "",
                    f"{post.get('likes')} likes" if post.get("likes") is not None else "",
                )
                if part
            )
            lines.append(f"{index}. {_clip(str(label), 120)}\n{counts}".strip())
        lines.append("Send /clear 1 to hide a row. The live post stays up.")
        return "\n\n".join(lines), None

    def _clear(self, owner_user_id: str, index: int) -> tuple[str, Optional[dict]]:
        try:
            payload = self.marketing.analytics(owner_user_id)
        except (LookupError, ValueError) as exc:
            return str(exc), None
        posts = payload.get("posts") or []
        if index < 1 or index > len(posts):
            return "That number is not on the analytics list. Send /analytics.", None
        post_id = str(posts[index - 1].get("id") or "")
        if not post_id:
            return "That row cannot be cleared.", None
        try:
            self.marketing.clear_analytics_post(owner_user_id, post_id)
        except (LookupError, ValueError) as exc:
            return str(exc), None
        return self._analytics(owner_user_id, prefix=f"Cleared analytics row {index}. The live post stays up.")

    def _mutate(self, owner_user_id: str, view: str, action, prefix: str) -> tuple[str, Optional[dict]]:
        try:
            workspace = action()
        except (LookupError, ValueError) as exc:
            return str(exc), None
        return self._view(owner_user_id, view, prefix=prefix, workspace=workspace)
