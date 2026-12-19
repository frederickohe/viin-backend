from core.marketing.shop_catalog import catalog_fields, display_names


def test_shop_product_becomes_a_catalog_row():
    fields = catalog_fields(
        {
            "id": "abc",
            "name": "Valentine Box",
            "sku": "GFT0075",
            "description": "Bath gel and chocolate.",
            "images": ["https://example.com/box.jpg"],
            "gift_contents": ["Bath gel", "Chocolate"],
            "gift_meta": {"level": "Box"},
            "category": {"name": "Valentine"},
            "min_price": 180,
            "in_stock": True,
        }
    )
    assert fields["name"] == "Valentine Box"
    assert fields["level"] == "Box"
    assert fields["price_ghs"] == 180
    assert fields["available"] is True
    assert fields["source_key"] == "giftmo:abc"
    assert "Bath gel" in fields["contents"]
    assert fields["photo_url"].endswith("box.jpg")


def test_same_name_at_two_prices_stays_distinct():
    products = [
        {"name": "Birthday Box", "min_price": 160, "id": "a"},
        {"name": "Birthday Box", "min_price": 220, "id": "b"},
        {"name": "Men Mini", "min_price": 80, "id": "c"},
    ]
    names = [name for _product, name in display_names(products)]
    assert names == ["Birthday Box · GHS 160", "Birthday Box · GHS 220", "Men Mini"]
