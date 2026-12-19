"""Turn an approved GiftMo idea into a Remotion render request."""

from __future__ import annotations

import os
import re
from io import BytesIO
from typing import Any


def remotion_ready() -> bool:
    return bool(os.getenv("REMOTION_RENDER_URL", "").strip())


def price_label(price: Any) -> str:
    if price is None or price == "":
        return ""
    amount = float(price)
    if abs(amount - round(amount)) < 0.001:
        return f"GHC {int(round(amount))}"
    return f"GHC {amount:.2f}"


def _scene_lines(*chunks: str) -> list[str]:
    seen: set[str] = set()
    lines: list[str] = []
    for chunk in chunks:
        for part in re.split(r"[\n.!?]+", chunk or ""):
            line = " ".join(part.split()).strip(" -")
            key = line.lower()
            if len(line) < 3 or key in seen:
                continue
            seen.add(key)
            lines.append(line[:72])
    return lines


def _product_card(package: dict[str, Any]) -> dict[str, str] | None:
    photo = str(package.get("photo_url") or "").strip()
    name = str(package.get("name") or "This package")
    if not photo.startswith("https://"):
        return None
    return {
        "image": photo,
        "kicker": str(package.get("level") or package.get("category_code") or "Gift")[:24],
        "title": name[:40],
        "price": price_label(package.get("price_ghs")),
    }


def build_giftmo_props(
    *,
    hook: str,
    call_to_action: str,
    tagline: str,
    package: dict[str, Any] | None,
    narration_src: str,
    storyline: str = "",
    concept: str = "",
    caption: str = "",
    also: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    lines = _scene_lines(hook, storyline, concept, caption, call_to_action)
    hook_line = (lines[0] if lines else "Need a gift?")[:72]
    hook_sub = (lines[1] if len(lines) > 1 else (call_to_action or "and no time to shop?"))[:72]
    end_price = "Gift boxes from GHC 80"
    products: list[dict[str, str]] = []
    if package:
        name = str(package.get("name") or "This package")
        card = _product_card(package)
        if card is None:
            raise ValueError(f"{name} has no public photo, so the ad was not rendered.")
        products.append(card)
        if card["price"]:
            end_price = f"From {card['price']}"
    for extra in also or []:
        if len(products) >= 3:
            break
        card = _product_card(extra)
        if card is None:
            continue
        if any(existing["image"] == card["image"] for existing in products):
            continue
        products.append(card)
    props: dict[str, Any] = {
        "hook": hook_line,
        "hookSub": hook_sub,
        "endTagline": (call_to_action or "Make every moment worth celebrating.")[:72],
        "endPrice": end_price,
        "narrationSrc": narration_src,
    }
    if len(lines) > 2:
        props["brandLine"] = lines[2]
    if len(lines) > 3:
        props["promiseA"] = lines[3]
    if len(lines) > 4:
        props["promiseB"] = lines[4]
    if len(lines) > 5:
        props["promiseC"] = lines[5]
    if products:
        props["products"] = products
    support = (tagline or "").strip()
    if support and support.lower() not in {hook_line.lower(), hook_sub.lower()}:
        props["brandSupport"] = support[:80]
    return props


def narration_script(props: dict[str, Any]) -> str:
    product = (props.get("products") or [{}])[0]
    name = product.get("title") or "GiftMo"
    price = str(product.get("price") or "")
    price_bit = f", {price.replace('GHC', 'cedis')}" if price else ""
    spoken = [
        props.get("hook") or "Need a gift",
        props.get("hookSub") or "",
        props.get("brandLine") or "",
        f"{name}{price_bit}",
        props.get("promiseA") or "Ready-made",
        props.get("promiseB") or "Beautifully packed",
        props.get("promiseC") or "Delivered in Ghana",
        "GiftMo",
        props.get("endTagline") or "Make every moment worth celebrating",
    ]
    return ". ".join(part.strip(" .") for part in spoken if str(part).strip(" .")) + "."


def render_giftmo(props: dict[str, Any]) -> bytes:
    import httpx

    base = os.environ["REMOTION_RENDER_URL"].strip().rstrip("/")
    headers = {"Content-Type": "application/json"}
    token = os.getenv("REMOTION_RENDER_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = httpx.post(
        f"{base}/render",
        headers=headers,
        json={"compositionId": "GiftMoAd", "inputProps": props},
        timeout=900,
    )
    if response.status_code >= 400:
        raise RuntimeError(f"Remotion render failed ({response.status_code}): {response.text[:500]}")
    if b"ftyp" not in response.content[:32]:
        raise RuntimeError("Remotion did not return an mp4")
    return response.content


def upload_bytes(payload: bytes, file_name: str, content_type: str) -> str:
    from core.cloudstorage.service.storageservice import StorageFolder, StorageService

    url = StorageService().upload_file(
        BytesIO(payload),
        file_name,
        content_type,
        timeout_seconds=180,
        folder=StorageFolder.generated_videos,
    )
    if not str(url).startswith("https://"):
        raise RuntimeError("Stored media did not return a public link")
    return str(url)
