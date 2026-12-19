"""Live GiftMo packages from the public shop, instead of a fixed starter list."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from core.marketing.model.marketing import MarketingBusiness

SHOP_PAGE = "https://giftmoshop.com/shop"
PRODUCTS_URL = "https://giftmoshop.com/api/v1/storefront/giftmoshop/products"
_STARTER_NAMES = {"Birthday Mini", "Groom Kit Men", "Ladies Gift Box"}


def fetch_shop_products() -> list[dict]:
    import httpx

    items: list[dict] = []
    page = 1
    pages = 1
    while page <= pages and page <= 10:
        response = httpx.get(PRODUCTS_URL, params={"page_size": 50, "page": page}, timeout=20)
        response.raise_for_status()
        payload = response.json()
        items.extend(payload.get("items") or [])
        pages = int(payload.get("pages") or 1)
        page += 1
    return items


def catalog_fields(product: dict, *, name: str | None = None) -> dict:
    meta = product.get("gift_meta") or {}
    category = product.get("category") or {}
    images = product.get("images") or []
    contents = product.get("gift_contents") or []
    price = product.get("min_price")
    return {
        "name": (name or str(product.get("name") or "Package")).strip()[:160],
        "category_code": str(product.get("sku") or "")[:20],
        "level": str(meta.get("level") or "")[:40],
        "description": str(product.get("description") or "").strip(),
        "contents": ", ".join(str(part).strip() for part in contents if str(part).strip()),
        "audience": str(category.get("name") or "").strip()[:300],
        "price_ghs": float(price) if price is not None else None,
        "photo_url": str(images[0] if images else "")[:800],
        "available": bool(product.get("in_stock")),
        "source_key": f"giftmo:{product.get('id')}"[:80],
    }


def display_names(products: list[dict]) -> list[tuple[dict, str]]:
    counts: dict[str, int] = {}
    for product in products:
        label = str(product.get("name") or "Package").strip()
        counts[label] = counts.get(label, 0) + 1
    named: list[tuple[dict, str]] = []
    for product in products:
        label = str(product.get("name") or "Package").strip()
        if counts.get(label, 0) > 1 and product.get("min_price") is not None:
            price = float(product["min_price"])
            label = f"{label} · GHS {price:g}"
        named.append((product, label[:160]))
    return named


def sync_giftmo_catalog(db: "Session", business: "MarketingBusiness") -> int:
    """Replace the fixed starter list with whatever the shop is selling."""
    from core.marketing.model.marketing import CatalogItem
    from core.marketing.service.records import new_id

    if (business.kind or "business") == "personal":
        return 0
    products = fetch_shop_products()
    if not products:
        return 0
    rows = (
        db.query(CatalogItem)
        .filter(CatalogItem.business_id == business.id)
        .all()
    )
    by_key = {row.source_key: row for row in rows if row.source_key}
    seen: set[str] = set()
    now = datetime.now(timezone.utc)
    for product, name in display_names(products):
        fields = catalog_fields(product, name=name)
        key = fields["source_key"]
        if not key or key in seen:
            continue
        seen.add(key)
        row = by_key.get(key)
        if row is None:
            row = CatalogItem(
                id=new_id(),
                business_id=business.id,
                created_at=now,
                updated_at=now,
                **fields,
            )
            db.add(row)
        else:
            for field, value in fields.items():
                setattr(row, field, value)
            row.updated_at = now
    for row in rows:
        if row.source_key and row.source_key.startswith("giftmo:") and row.source_key not in seen:
            row.available = False
            row.updated_at = now
        elif not row.source_key and row.name in _STARTER_NAMES:
            db.delete(row)
    if not (business.store_url or "").strip():
        business.store_url = SHOP_PAGE
    db.commit()
    return len(seen)
