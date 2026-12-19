"""Starter GiftMo knowledge. Prices stay empty until the owner sets them."""

from __future__ import annotations

GIFTMO_PROFILE = {
    "name": "GiftMo",
    "market": "Ghana, including people abroad who send gifts home",
    "store_url": "https://giftmoshop.com/shop",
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

OLD_PERSONAL_DESCRIPTION = (
    "A personal tech channel. The owner shoots the videos. "
    "Each strategy is a topic to film, how to shoot it, and how to post it."
)

PERSONAL_PROFILE = {
    "name": "Tech Man Fred",
    "market": "Everyday Ghanaians",
    "store_url": "https://www.youtube.com/@techmanfred",
    "tagline": "Tech made practical. Tech made Ghanaian.",
    "description": (
        "Tech Man Fred, youtube.com/@techmanfred, makes short practical tech videos for everyday Ghanaians. "
        "Technology does not have to be complicated. The channel breaks down tech, AI, phones, online money, jobs, "
        "and digital safety in plain language. "
        "Phone hacks: hidden features, useful tricks, apps, and tips to get more from a phone. "
        "Tech for money and jobs: AI tools, online opportunities, digital skills, and practical ways technology helps someone work. "
        "Practical AI: real tools and simple ways to use AI for work, business, school, and everyday life. "
        "Digital safety: how to protect a phone, accounts, money, and personal information from scams. "
        "Recent videos include finding a lost Android phone, checking whether a MoMo notification is real or fake, "
        "keeping WhatsApp chats when changing phones, stopping MTN airtime from disappearing, "
        "and using one AI tool instead of paying for several apps. "
        "Each video shows one thing the viewer can do on their own phone. The owner films it."
    ),
    "voice": (
        "Plain Ghanaian English. Talk to one person holding a phone. Short sentences. "
        "Show the tap or the setting. No hype, and no lecture."
    ),
    "audience": (
        "Everyday Ghanaians using Android phones, MoMo, WhatsApp, airtime, and AI apps "
        "for work, school, money, and daily life."
    ),
    "objectives": "A steady audience that comes back for the next practical tip.",
    "restrictions": (
        "The owner films the video. Stay on phone tips, money safety, practical AI, and digital safety for Ghana. "
        "Do not invent a product, a sponsor, a price, a scam method, or a viewer count. "
        "Do not pitch gift packages. Do not claim a result that was not recorded. "
        "Do not tell a viewer to confront someone over a lost phone or a scam."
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
