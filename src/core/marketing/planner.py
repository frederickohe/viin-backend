"""Catalog-grounded idea planning. No database imports."""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any


# GiftMo occasions. Ghana public holidays are not auto-campaigns.
OCCASIONS: list[tuple[date, str, str]] = [
    (date(2026, 2, 14), "Valentine's Day", "GTOVAL"),
    (date(2026, 4, 5), "Easter", "GTOGEN"),
    (date(2026, 5, 10), "Mother's Day", "GTOPAR"),
    (date(2026, 6, 21), "Father's Day", "GTOPAR"),
    (date(2026, 12, 25), "Christmas", "GTOCHR"),
]


def occasions_within(today: date, days: int = 14) -> list[dict[str, str]]:
    window_end = today + timedelta(days=days)
    found: list[dict[str, str]] = []
    for when, name, code in OCCASIONS:
        if today <= when <= window_end:
            found.append({"date": when.isoformat(), "name": name, "category_code": code})
    if today.month in (6, 7):
        found.append({"date": "", "name": "Graduation season", "category_code": "GTOGEN"})
    if today.month in (11, 12):
        found.append({"date": "", "name": "End-of-year corporate gifting", "category_code": "GTOGEN"})
    return found


def _fallback_prompts(title: str, package_name: str, storyline: str, caption: str, call_to_action: str) -> list[dict[str, str]]:
    named = package_name or "the GiftMo package that is actually in stock"
    return [
        {
            "kind": "image",
            "title": f"Still of {title}",
            "prompt": (
                f"A single photograph of {named}, packed as GiftMo packs it. "
                "Show the real contents and the logo. Warm daylight, a table in a Ghanaian home, "
                "the box open enough to see what is inside. No extra products, no invented price, "
                f"no testimonial text. Leave space for the line: {caption}"
            ),
        },
        {
            "kind": "video",
            "title": f"Video of {title}",
            "prompt": (
                f"{storyline} Open on the person who is choosing the gift, then the real package, "
                "then the hand-off or the unboxing. End on the store and this call to action: "
                f"{call_to_action}. Use only catalog items. Do not show a price or a delivery time "
                "that is not written on the business record. Tone: warm, specific, unhurried."
            ),
        },
        {
            "kind": "resource",
            "title": "Reply and caption pack",
            "prompt": (
                f"Write the post caption and three short replies for comments and WhatsApp. Caption: {caption} "
                f"The replies offer only {named}, repeat the call to action ({call_to_action}), "
                "and ask what the buyer needs next. Do not invent a bulk price or a delivery promise."
            ),
        },
    ]


def _idea(
    *,
    title: str,
    objective: str,
    audience: str,
    package: dict[str, Any] | None,
    concept: str,
    hook: str,
    storyline: str,
    caption: str,
    hashtags: str,
    call_to_action: str,
    why: str,
    day: str,
) -> dict[str, Any]:
    return {
        "title": title,
        "objective": objective,
        "audience": audience,
        "package_id": package.get("id") if package else None,
        "package_name": package.get("name") if package else None,
        "concept": concept,
        "hook": hook,
        "storyline": storyline,
        "visual_direction": (
            "Use only GiftMo catalog photos and the logo. "
            "Show the real package contents. No generic gift that is not in the catalog."
        ),
        "caption": caption,
        "hashtags": hashtags,
        "call_to_action": call_to_action,
        "platforms": ["instagram", "tiktok", "youtube"],
        "suggested_day": day,
        "why": why,
        "brief": (
            f"{concept}\n\n"
            f"Who this is for: {audience}. {why} "
            "The video is one step, not the strategy. The customer is won by a real package, "
            "a clear next action, and a follow-up that makes the next order easier. "
            "Repeat buyers and people sending gifts home are the long game. "
            "Do not invent a price, a testimonial, or a delivery promise that is not on the business record.\n\n"
            "This week, prepare the offer, make the assets from the prompts below, publish one video, "
            "and answer every reply the same day. The following week, go back to the people who asked "
            "and offer the next occasion, still using only a package that is in stock."
        ),
        "prompts": _fallback_prompts(title, package.get("name") if package else "", storyline, caption, call_to_action),
        "steps": [
            {
                "kind": "work",
                "title": "Prepare the offer before any filming",
                "detail": (
                    "Confirm the package is in stock, the store link opens, and whoever answers "
                    "enquiries can name the exact contents and the call to action. "
                    "If this is a corporate ask, list the companies to contact. Do not quote a bulk price."
                ),
                "status": "open",
            },
            {
                "kind": "content",
                "title": f"Make the video: {title}",
                "detail": storyline,
                "status": "open",
            },
            {
                "kind": "work",
                "title": "Follow up everyone who replies",
                "detail": (
                    "Answer comments and WhatsApp the same day. Offer only the named package. "
                    "Note who asked, and what they need next, so the following week can sell to them again."
                ),
                "status": "open",
            },
        ],
    }


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()


def _blocked_set(blocked: list[str] | None) -> set[str]:
    return {item for item in (_norm(value) for value in (blocked or [])) if item}


def _near(left: str, right: str) -> bool:
    if not left or not right:
        return False
    if left == right:
        return True
    short, long = (left, right) if len(left) <= len(right) else (right, left)
    if len(short) < 12:
        return False
    return short in long and len(short) / len(long) >= 0.92


def _is_blocked(title: str, hook: str, blocked: set[str]) -> bool:
    title_n = _norm(title)
    hook_n = _norm(hook)
    return any(_near(title_n, item) or (hook_n and hook_n == item) for item in blocked)


def _package_angles(package: dict[str, Any]) -> list[tuple[str, str, str, str, str]]:
    name = package["name"]
    contents = package.get("contents") or "what the catalog lists inside it"
    return [
        (
            f"Who {name} is for",
            "sales",
            f"Name the person who would receive {name}, then show only that package.",
            f"This is for someone who needs {name}.",
            f"Open on the person it is for. Show {name}. End on the one reason to send it this week.",
        ),
        (
            f"The note inside {name}",
            "engagement",
            f"The card and one real item from {name}, not a tour of the whole shop.",
            f"The note in {name} is the part they keep.",
            f"Open on the card. Reveal one item that is actually in {name}: {contents}. End on sending it.",
        ),
        (
            f"Send {name} from abroad",
            "awareness",
            f"A buyer who is not in Ghana chooses {name} and it arrives at home.",
            f"You are away. {name} can still arrive at home.",
            f"Open on the distance. Show {name} being packed. End on the person who receives it.",
        ),
        (
            f"Open {name}",
            "sales",
            f"Unbox {name} and name only the items listed for it.",
            f"What is actually inside {name}?",
            f"Hook, then each catalog item in {name}, then the card and ribbon, then the call to action.",
        ),
    ]


def _idea_count(count: int) -> int:
    try:
        value = int(count)
    except (TypeError, ValueError):
        value = 3
    return max(1, min(8, value))


def deterministic_ideas(
    packages: list[dict[str, Any]],
    *,
    today: date | None = None,
    lessons: list[str] | None = None,
    count: int = 3,
    blocked: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Product ideas use in-stock packages only. count is how many to return."""
    count = _idea_count(count)
    today = today or date.today()
    available = [p for p in packages if p.get("available")]
    upcoming = occasions_within(today)
    lesson = lessons[0] if lessons else ""
    lesson_bit = f" Last lesson: {lesson}" if lesson else ""
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    taken = _blocked_set(blocked)

    ideas: list[dict[str, Any]] = []
    if upcoming and available:
        occasion = upcoming[0]
        match = next(
            (p for p in available if p.get("category_code") == occasion["category_code"]),
            available[0],
        )
        occasion_title = f"{occasion['name']} with {match['name']}"
        occasion_hook = f"{occasion['name']} is close. The gift can already be on its way."
        if not _is_blocked(occasion_title, occasion_hook, taken):
            ideas.append(
            _idea(
                title=occasion_title,
                objective="sales",
                audience="People buying a gift in Ghana, or from abroad for someone at home",
                package=match,
                concept=f"A short film for {occasion['name']} built around {match['name']}.",
                hook=f"{occasion['name']} is close. The gift can already be on its way.",
                storyline=(
                    f"Open on the occasion. Show {match['name']} as it is packed. "
                    "End on the recipient moment and the store link."
                ),
                caption=(
                    f"{occasion['name']} is coming up. {match['name']} is ready to send. "
                    "Make every moment worth celebrating."
                ),
                hashtags="#GiftMo #GhanaGifts #MakeEveryMomentWorthCelebrating",
                call_to_action="Order this package",
                why=f"{occasion['name']} falls inside the next two weeks, and {match['name']} is in stock.{lesson_bit}",
                day=days[0],
            )
            )
            taken.add(_norm(occasion_title))

    for package in available:
        if len(ideas) >= count:
            break
        if any(i.get("package_id") == package.get("id") for i in ideas):
            continue
        chosen = None
        for title, objective, concept, hook, storyline in _package_angles(package):
            if not _is_blocked(title, hook, taken):
                chosen = (title, objective, concept, hook, storyline)
                break
        if chosen is None:
            continue
        title, objective, concept, hook, storyline = chosen
        ideas.append(
            _idea(
                title=title,
                objective=objective,
                audience=package.get("audience") or "Someone choosing a ready-made gift",
                package=package,
                concept=concept,
                hook=hook,
                storyline=storyline,
                caption=(
                    f"{package['name']} is packed and ready. "
                    + (package.get("contents") or "See the package for what is inside.")
                ),
                hashtags="#GiftMo #GiftBox #Ghana",
                call_to_action="View the package",
                why=f"{package['name']} is marked in stock.{lesson_bit}",
                day=days[len(ideas) % len(days)],
            )
        )
        taken.add(_norm(title))

    fillers = [
        (
            "How a GiftMo box is packed",
            "awareness",
            "Behind the scenes of assembly and packaging. No product that is not on the shelf.",
            "Watch a GiftMo box come together.",
        ),
        (
            "Sending a gift home",
            "awareness",
            "A buyer abroad sending a gift to someone in Ghana. Promise only delivery options that are marked available.",
            "You can send the gift. They receive it.",
        ),
        (
            "Gifts for the office",
            "corporate leads",
            "A quiet pitch for staff and client gifts. Ask for an enquiry, do not invent a bulk price.",
            "Need gifts for a team or a client list?",
        ),
    ]
    extra = 0
    while len(ideas) < count and extra < 40:
        title, objective, concept, hook = fillers[extra % len(fillers)]
        if extra >= len(fillers) or _is_blocked(title, hook, taken):
            title = f"{title} {extra + 1}"
        if _is_blocked(title, hook, taken):
            extra += 1
            continue
        extra += 1
        ideas.append(
            _idea(
                title=title,
                objective=objective,
                audience="GiftMo buyers and corporate enquirers",
                package=None,
                concept=concept,
                hook=hook,
                storyline="One idea, three beats, one call to action. No unnamed products.",
                caption="GiftMo. Make every moment worth celebrating.",
                hashtags="#GiftMo #Ghana",
                call_to_action="Visit GiftMo" if objective != "corporate leads" else "Enquire for corporate gifts",
                why="No further in-stock package was available for a product post." + lesson_bit,
                day=days[len(ideas) % len(days)],
            )
        )
    return ideas[:count]


def deterministic_personal_ideas(
    *,
    today: date | None = None,
    lessons: list[str] | None = None,
    count: int = 3,
) -> list[dict[str, Any]]:
    """Video plans for a person who films their own tech videos."""
    count = _idea_count(count)
    today = today or date.today()
    lesson = lessons[0] if lessons else ""
    lesson_bit = f" Last lesson: {lesson}" if lesson else ""
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    topics = [
        (
            "One Android setting to turn on before you need it",
            "Film the phone screen. Show the setting, why it matters in Ghana, and the one tap that turns it on.",
            "Open on the problem. Show the setting. End on the viewer doing it on their own phone.",
        ),
        (
            "Check the real wallet, not the SMS",
            "A MoMo or airtime alert can be fake. Show how to confirm the balance or the transaction in the real app or USSD menu.",
            "Show the alert. Do not tap a link in it. Open the wallet yourself and check whether the money is really there.",
        ),
        (
            "One AI tool for a school or work task",
            "Pick one real task. Show the prompt, the result, and what the viewer should still check themselves.",
            "Name the task. Do it once on screen. Say what the tool got wrong, if anything.",
        ),
    ]
    ideas = []
    while len(ideas) < count:
        index = len(ideas)
        title, concept, storyline = topics[index % len(topics)]
        if index >= len(topics):
            title = f"{title} {index + 1}"
        ideas.append(
            _idea(
                title=title,
                objective="audience",
                audience="Everyday Ghanaians who want one practical phone tip",
                package=None,
                concept=concept,
                hook=title,
                storyline=storyline,
                caption=f"{title}. Filmed as it happened.",
                hashtags="#TechManFred #Ghana #TechTips",
                call_to_action="Follow for the next one",
                why=f"The owner shoots this. The audience comes back when the next video continues the same thread.{lesson_bit}",
                day=days[index % len(days)],
            )
        )
        ideas[-1]["visual_direction"] = (
            "Use the owner's footage only. Thumbnail is their face or the screen, with a short title. "
            "No stock gift, no invented product shot."
        )
        ideas[-1]["brief"] = (
            f"{concept}\n\n{storyline}\n\n"
            "This is a personal tech video. The owner films it. The work before the camera is a one-line topic, "
            "a shot list of three beats, and a title that says what the viewer will be able to do. "
            "After it is posted, reply to the first comments and note which question should become the next video. "
            f"Do not invent a sponsor, a product, or a view count.{lesson_bit}"
        )
        ideas[-1]["prompts"] = [
            {
                "kind": "image",
                "title": "Thumbnail",
                "prompt": f"A thumbnail for “{title}”. The owner's face or a clear screen capture, three or four words, high contrast. No logos that are not in the footage.",
            },
            {
                "kind": "video",
                "title": "What to film",
                "prompt": storyline + " The owner holds the camera or records the screen. Keep it under a few minutes. No b-roll of a product they do not use.",
            },
            {
                "kind": "resource",
                "title": "Title and description",
                "prompt": f"Write a title and a five-line description for “{title}”. Say what the viewer will see. Do not invent a result, a sponsor, or a number of views.",
            },
        ]
        ideas[-1]["platforms"] = ["tiktok", "youtube", "instagram"]
    return ideas[:count]


def _steps(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    steps: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        kind = "content" if str(item.get("kind") or "").lower() == "content" else "work"
        status = "done" if str(item.get("status") or "").lower() == "done" else "open"
        steps.append(
            {
                "kind": kind,
                "title": title[:160],
                "detail": str(item.get("detail") or "")[:1500],
                "status": status,
            }
        )
        if len(steps) == 6:
            break
    return steps


def _ensure_step_kinds(steps: list[dict[str, str]], title: str, item: dict[str, Any]) -> list[dict[str, str]]:
    if not any(step["kind"] == "content" for step in steps):
        steps.append(
            {
                "kind": "content",
                "title": f"Make the video: {title[:120]}",
                "detail": str(item.get("storyline") or item.get("concept") or "")[:1500],
                "status": "open",
            }
        )
    if not any(step["kind"] == "work" for step in steps):
        steps.append(
            {
                "kind": "work",
                "title": "Follow up the people who reply",
                "detail": (
                    "Answer the same day. Offer only the package named in this strategy. "
                    "Note who asked, so the next week can sell to them again."
                ),
                "status": "open",
            }
        )
    return steps[:6]


def _prompts(raw: Any, title: str, item: dict[str, Any]) -> list[dict[str, str]]:
    prompts: list[dict[str, str]] = []
    if isinstance(raw, list):
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            kind = str(entry.get("kind") or "resource").lower()
            if kind not in {"image", "video", "resource"}:
                kind = "resource"
            text = str(entry.get("prompt") or entry.get("detail") or "").strip()
            label = str(entry.get("title") or "").strip()
            if not text:
                continue
            prompts.append({"kind": kind, "title": (label or kind.title())[:160], "prompt": text[:3000]})
            if len(prompts) == 6:
                break
    have = {prompt["kind"] for prompt in prompts}
    for fallback in _fallback_prompts(
        title,
        str(item.get("package_name") or ""),
        str(item.get("storyline") or item.get("concept") or ""),
        str(item.get("caption") or ""),
        str(item.get("call_to_action") or "Visit GiftMo"),
    ):
        if fallback["kind"] not in have:
            prompts.append(fallback)
            have.add(fallback["kind"])
    return prompts[:6]


def _hashtag_text(raw: Any) -> str:
    if isinstance(raw, list):
        return " ".join(str(tag).strip() for tag in raw if str(tag).strip())
    return str(raw or "").strip()


def sanitize_model_ideas(
    raw: list[dict[str, Any]],
    packages: list[dict[str, Any]],
    *,
    today: date | None = None,
    lessons: list[str] | None = None,
    limit: int = 3,
    fill: bool = True,
    blocked: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Keep model ideas that cite an in-stock package id, and fill up to limit."""
    allowed = {p["id"]: p for p in packages if p.get("available") and p.get("id")}
    kept: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        package_id = item.get("package_id") or None
        package = allowed.get(package_id) if package_id else None
        if package_id and package is None:
            continue
        title = str(item.get("title") or "").strip()
        hook = str(item.get("hook") or "").strip()
        if not title or _is_blocked(title, hook, _blocked_set(blocked)):
            continue
        raw_platforms = item.get("platforms") or ["instagram", "tiktok", "youtube"]
        if not isinstance(raw_platforms, list):
            raw_platforms = ["instagram", "tiktok", "youtube"]
        platforms = []
        for name in raw_platforms:
            key = str(name).strip().lower()
            if key == "youtube shorts":
                key = "youtube"
            if key in {"instagram", "tiktok", "youtube"} and key not in platforms:
                platforms.append(key)
        if not platforms:
            platforms = ["instagram", "tiktok", "youtube"]
        brief = str(item.get("brief") or "").strip()
        if not brief:
            parts = [
                item.get("thesis"),
                item.get("insight"),
                item.get("offer"),
                item.get("concept"),
                item.get("why"),
            ]
            brief = "\n\n".join(str(part).strip() for part in parts if str(part or "").strip())
        kept.append(
            {
                "title": title[:160],
                "objective": str(item.get("objective") or "awareness")[:500],
                "audience": str(item.get("audience") or "")[:500],
                "package_id": package["id"] if package else None,
                "package_name": package["name"] if package else None,
                "concept": str(item.get("concept") or "")[:1200],
                "hook": hook[:400],
                "storyline": str(item.get("storyline") or "")[:2000],
                "visual_direction": str(
                    item.get("visual_direction")
                    or "Use only GiftMo catalog photos and the logo."
                )[:1200],
                "caption": str(item.get("caption") or "")[:2000],
                "hashtags": (_hashtag_text(item.get("hashtags")) or "#GiftMo")[:500],
                "call_to_action": str(item.get("call_to_action") or "Visit GiftMo")[:200],
                "platforms": [str(p)[:40] for p in platforms][:5],
                "suggested_day": str(item.get("suggested_day") or "Monday")[:80],
                "why": str(item.get("why") or "")[:1500],
                "brief": brief[:8000],
                "steps": _ensure_step_kinds(_steps(item.get("steps")), title, item),
                "prompts": _prompts(item.get("prompts"), title, item),
            }
        )
        if len(kept) == limit:
            break

    if fill and len(kept) < limit:
        filler = deterministic_ideas(
            packages,
            today=today,
            lessons=lessons,
            count=limit,
            blocked=[*(blocked or []), *(idea["title"] for idea in kept), *(idea["hook"] for idea in kept)],
        )
        used = {i["title"] for i in kept}
        for idea in filler:
            if len(kept) >= limit:
                break
            if idea["title"] in used:
                continue
            kept.append(idea)
    return kept[:limit]
