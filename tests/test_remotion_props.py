from core.marketing.remotion_render import build_giftmo_props, narration_script, price_label


def test_price_label_drops_empty_cents():
    assert price_label(80) == "GHC 80"
    assert price_label("160.50") == "GHC 160.50"
    assert price_label(None) == ""


def test_package_without_photo_is_refused():
    try:
        build_giftmo_props(
            hook="Birthday is close.",
            call_to_action="Order this package",
            tagline="Make every moment worth celebrating.",
            package={"name": "Birthday Mini", "photo_url": "", "price_ghs": 80},
            narration_src="",
        )
    except ValueError as exc:
        assert "Birthday Mini" in str(exc)
    else:
        raise AssertionError("expected a missing photo to stop the render")


def test_public_photo_becomes_one_product_card():
    props = build_giftmo_props(
        hook="Birthday is close. The gift can already be on its way.",
        call_to_action="Order this package",
        tagline="Make every moment worth celebrating.",
        package={
            "name": "Birthday Mini",
            "level": "Mini",
            "photo_url": "https://cdn.example/birthday.jpg",
            "price_ghs": 80,
        },
        narration_src="https://cdn.example/voice.mp3",
    )
    assert props["hook"] == "Birthday is close"
    assert props["products"][0]["image"].startswith("https://")
    assert props["products"][0]["price"] == "GHC 80"
    assert "Birthday Mini" in narration_script(props)
    assert "cedis 80" in narration_script(props)


def test_storyline_changes_the_scenes():
    props = build_giftmo_props(
        hook="The note is the gift.",
        call_to_action="Send the Ladies Box",
        tagline="Make every moment worth celebrating.",
        storyline="Open on the card. Then the ribbon. Then the person who receives it.",
        concept="A card, not another unboxing.",
        caption="Write it before you send it.",
        package={
            "name": "Ladies Box",
            "level": "Box",
            "photo_url": "https://cdn.example/ladies.jpg",
            "price_ghs": 160,
        },
        narration_src="",
    )
    assert props["hook"] == "The note is the gift"
    assert props["brandLine"] != "already packed it."
    assert "Ready-made." not in {props.get("promiseA"), props.get("promiseB"), props.get("promiseC")}
    assert "Ladies Box" in narration_script(props)
