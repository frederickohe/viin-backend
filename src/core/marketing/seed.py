"""Starter GiftMo knowledge. Prices stay empty until the owner sets them."""

from __future__ import annotations

GIFTMO_PROFILE = {
    "name": "GiftMo",
    "market": "Ghana, including people abroad who send gifts home",
    "store_url": "",
    "tagline": "Make Every Moment Worth Celebrating.",
    "description": (
        "GiftMo is an online gift shop. Customers choose a curated package, "
        "personalize it, and have it delivered to someone else, including as a surprise."
    ),
    "voice": (
        "Warm, plain, and specific. Talk about the occasion and the person receiving the gift. "
        "Do not sound like a luxury brand from another country. English only unless the owner adds a local-language line here."
    ),
    "audience": (
        "People buying for a partner, friend, family member, or colleague. "
        "Young professionals, couples, parents, and Ghanaians abroad. "
        "Companies buying staff or client gifts."
    ),
    "objectives": "Sales of ready-made packages, plus corporate enquiries.",
    "restrictions": (
        "Do not name a product, price, or package content that is not on the catalog record. "
        "Prices are in Ghana cedis and only when the owner has entered them. "
        "Do not promise same-day delivery, anonymity, or a delivery window unless the owner has marked it available. "
        "Do not invent testimonials or best-seller claims. "
        "Apology gifts are gifts, not promises that a relationship will be repaired."
    ),
}

PERSONAL_PROFILE = {
    "name": "Tech",
    "market": "People who watch practical tech videos",
    "store_url": "",
    "tagline": "",
    "description": (
        "A personal tech channel. The owner shoots the videos. "
        "Each strategy is a topic to film, how to shoot it, and how to post it."
    ),
    "voice": "Direct and practical. Talk like someone who filmed the thing and is showing how it works.",
    "audience": "People learning a tool, a build, or a workflow.",
    "objectives": "A steady audience that comes back for the next video.",
    "restrictions": (
        "The owner films the video. Do not invent a product, a sponsor, a price, or a viewer count. "
        "Do not pitch gift packages. Do not claim a result that was not recorded."
    ),
}

# Contents below are the business examples. They stay unavailable until a person confirms stock.
STARTER_PACKAGES = [
    {
        "name": "Birthday Mini",
        "category_code": "GTOBDY",
        "level": "Mini",
        "description": "A small birthday package.",
        "contents": "Bath gel, body lotion, chocolate, a small perfume, a greeting card, decorative packaging.",
        "audience": "Someone buying a birthday gift",
    },
    {
        "name": "Groom Kit Men",
        "category_code": "GTOGMN",
        "level": "Box",
        "description": "A men's grooming package.",
        "contents": "Men's perfume, shaving razor, bath gel, body lotion, deodorant, grooming accessories.",
        "audience": "Someone buying for a man",
    },
    {
        "name": "Ladies Gift Box",
        "category_code": "GTOLAD",
        "level": "Box",
        "description": "A package designed for women.",
        "contents": "Body lotion, bath gel, perfume, skincare accessories, chocolate, a greeting card.",
        "audience": "Someone buying for a woman",
    },
]
