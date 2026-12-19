from datetime import date

from core.marketing.planner import deterministic_ideas, sanitize_model_ideas


def test_unavailable_packages_are_not_pitched():
    ideas = deterministic_ideas(
        [
            {
                "id": "a",
                "name": "Birthday Mini",
                "category_code": "GTOBDY",
                "contents": "Card",
                "available": False,
                "audience": "Birthday buyers",
            }
        ],
        today=date(2026, 3, 1),
    )
    assert len(ideas) == 3
    assert all(idea["package_id"] is None for idea in ideas)


def test_in_stock_package_is_used():
    ideas = deterministic_ideas(
        [
            {
                "id": "box-1",
                "name": "Birthday Mini",
                "category_code": "GTOBDY",
                "contents": "Card and chocolate",
                "available": True,
                "audience": "Birthday buyers",
            }
        ],
        today=date(2026, 3, 1),
    )
    assert ideas[0]["package_id"] == "box-1"
    assert "Birthday Mini" in ideas[0]["title"] or "Birthday Mini" in ideas[0]["concept"]


def test_model_idea_with_unknown_package_is_dropped():
    cleaned = sanitize_model_ideas(
        [
            {"title": "Fake perfume", "package_id": "not-real", "concept": "A perfume we do not sell"},
            {"title": "Real box", "package_id": "box-1", "concept": "Show the box", "why": "In stock"},
        ],
        [
            {
                "id": "box-1",
                "name": "Birthday Mini",
                "category_code": "GTOBDY",
                "contents": "Card",
                "available": True,
            }
        ],
        today=date(2026, 3, 1),
    )
    assert cleaned[0]["title"] == "Real box"
    assert all(idea["package_id"] in {None, "box-1"} for idea in cleaned)
    assert len(cleaned) == 3


def test_a_repeated_title_is_not_planned_again():
    ideas = deterministic_ideas(
        [
            {
                "id": "box-1",
                "name": "Birthday Mini",
                "category_code": "GTOBDY",
                "contents": "Card",
                "available": True,
            }
        ],
        today=date(2026, 3, 1),
        count=1,
        blocked=["Who Birthday Mini is for", "This is for someone who needs Birthday Mini."],
    )
    assert ideas[0]["title"] != "Who Birthday Mini is for"
    assert "Birthday Mini" in ideas[0]["title"]
