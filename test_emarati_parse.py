"""Self-check against the saved Emarati Scents homepage. Usage: python test_emarati_parse.py"""
from pathlib import Path

from emarati_parse import parse

products = parse((Path(__file__).parent / "fixtures" / "emarati-home.html").read_text(encoding="utf-8"))

assert len(products) == 300, len(products)
assert len({p["url"] for p in products}) == len(products)
assert all(p["name"] and p["brand"] and p["price_egp"] for p in products), [p for p in products if not p["price_egp"]][:3]

arrogate = next(p for p in products if p["url"].endswith("/products/the-arrogate-collection"))
assert arrogate == {
    "name": "THE ARROGATE COLLECTION",
    "brand": "ASSAF",
    "url": "https://emaratiscents.com/products/the-arrogate-collection",
    "price_egp": 2350.0,
    "regular_price_egp": 3200.0,
    "on_sale": True,
}, arrogate
assert parse("<html><body>no products</body></html>") == []

# A single product page has the full data.
from emarati_parse import parse_product

ivory = parse_product((Path(__file__).parent / "fixtures" / "emarati-product.html").read_text(encoding="utf-8"))
assert (ivory["name"], ivory["price_egp"], ivory["regular_price_egp"], ivory["available"]) == ("IVORY", 3300.0, 4000.0, True), ivory
assert ivory["notes"] == {
    "top notes": ["Neroli", "Bergamot", "Orange Blossom"],
    "heart notes": ["Lily of the Valley", "Rose", "Patchouli"],
    "base notes": ["Musk", "Vanilla", "Vetiver"],
}, ivory["notes"]
assert {k: ivory["details"][k] for k in ("size", "gender", "brand", "fragrance family", "suitable seasons")} == {
    "size": "75 ML", "gender": "Women", "brand": "Sedra Perfumes",
    "fragrance family": "Floral Woody Musk", "suitable seasons": ["Spring", "Summer", "Autumn"],
}, ivory["details"]
assert ivory["image"].startswith("https://emaratiscents.com/cdn/"), ivory["image"]
assert parse_product("<html></html>") is None
print("ok")
