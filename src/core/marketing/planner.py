"""Catalog-grounded idea planning. No database imports."""

from __future__ import annotations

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
        "platforms": ["instagram", "tiktok", "facebook"],
        "suggested_day": day,
        "why": why,
    }


def deterministic_ideas(
    packages: list[dict[str, Any]],
    *,
    today: date | None = None,
    lessons: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Three ideas. Product ideas use in-stock packages only."""
    today = today or date.today()
    available = [p for p in packages if p.get("available")]
    upcoming = occasions_within(today)
    lesson = lessons[0] if lessons else ""
    lesson_bit = f" Last lesson: {lesson}" if lesson else ""
    days = ["Monday", "Wednesday", "Friday"]

    ideas: list[dict[str, Any]] = []
    if upcoming and available:
        occasion = upcoming[0]
        match = next(
            (p for p in available if p.get("category_code") == occasion["category_code"]),
            available[0],
        )
        ideas.append(
            _idea(
                title=f"{occasion['name']} with {match['name']}",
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

    for package in available:
        if len(ideas) >= 3:
            break
        if any(i.get("package_id") == package.get("id") for i in ideas):
            continue
        ideas.append(
            _idea(
                title=f"Open {package['name']}",
                objective="sales" if len(ideas) == 0 else "engagement",
                audience=package.get("audience") or "Someone choosing a ready-made gift",
                package=package,
                concept=f"Unbox {package['name']} and name only the items listed for it.",
                hook=f"What is actually inside {package['name']}?",
                storyline=(
                    f"Hook, then each catalog item in {package['name']}, then the card and ribbon, then the call to action."
                ),
                caption=(
                    f"{package['name']} is packed and ready. "
                    + (package.get("contents") or "See the package for what is inside.")
                ),
                hashtags="#GiftMo #GiftBox #Ghana",
                call_to_action="View the package",
                why=f"{package['name']} is marked in stock.{lesson_bit}",
                day=days[len(ideas) % 3],
            )
        )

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
    for title, objective, concept, hook in fillers:
        if len(ideas) >= 3:
            break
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
                day=days[len(ideas) % 3],
            )
        )
    return ideas[:3]


def sanitize_model_ideas(
    raw: list[dict[str, Any]],
    packages: list[dict[str, Any]],
    *,
    today: date | None = None,
    lessons: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Keep model ideas that cite an in-stock package id, and fill up to three."""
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
        if not title:
            continue
        platforms = item.get("platforms") or ["instagram", "tiktok", "facebook"]
        if not isinstance(platforms, list):
            platforms = ["instagram", "tiktok", "facebook"]
        kept.append(
            {
                "title": title[:160],
                "objective": str(item.get("objective") or "awareness")[:40],
                "audience": str(item.get("audience") or "")[:300],
                "package_id": package["id"] if package else None,
                "package_name": package["name"] if package else None,
                "concept": str(item.get("concept") or "")[:800],
                "hook": str(item.get("hook") or "")[:300],
                "storyline": str(item.get("storyline") or "")[:1200],
                "visual_direction": str(
                    item.get("visual_direction")
                    or "Use only GiftMo catalog photos and the logo."
                )[:800],
                "caption": str(item.get("caption") or "")[:2000],
                "hashtags": str(item.get("hashtags") or "#GiftMo")[:300],
                "call_to_action": str(item.get("call_to_action") or "Visit GiftMo")[:200],
                "platforms": [str(p)[:40] for p in platforms][:5],
                "suggested_day": str(item.get("suggested_day") or "Monday")[:20],
                "why": str(item.get("why") or "")[:500],
            }
        )
        if len(kept) == 3:
            break

    if len(kept) < 3:
        filler = deterministic_ideas(packages, today=today, lessons=lessons)
        used = {i["title"] for i in kept}
        for idea in filler:
            if len(kept) >= 3:
                break
            if idea["title"] in used:
                continue
            kept.append(idea)
    return kept[:3]
