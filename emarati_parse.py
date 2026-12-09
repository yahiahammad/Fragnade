"""Extract the product list from a saved Emarati Scents (emaratiscents.com) page.

Usage: python emarati_parse.py page.html   -> prints JSON list of products
Works on any of the store's pages that show product cards (homepage, collection pages).
Only parses HTML you already have; the store rate-limits automated requests (HTTP 429).
"""
import json
import re
import sys

from scrapling.parser import Selector

SITE = "https://emaratiscents.com"


def _egp(text):
    """'EGP 2,350' -> 2350.0"""
    num = re.sub(r"[^\d.]", "", text or "")
    return float(num) if num else None


def parse(html):
    products = {}
    for card in Selector(html).css(".product-item"):
        link = card.css("a.product-item__name")
        if not link:
            continue
        url = SITE + link[0].attrib["href"].split("?")[0]
        if url in products:  # the same product appears in several carousels
            continue
        price = _egp(card.css(".price-regular .price::text").get())
        compare = _egp(card.css(".compare-price::text").get())
        products[url] = {
            "name": link[0].text.strip(),
            "brand": (card.css(".product-item__vendor::text").get() or "").strip(),
            "url": url,
            "price_egp": price,
            "regular_price_egp": compare,
            "on_sale": bool(price and compare and compare > price),
        }
    return list(products.values())


def _bullets(text):
    """'Spring • Summer • Autumn' -> ['Spring', 'Summer', 'Autumn']"""
    return [part.strip() for part in text.split("•") if part.strip()]


def parse_product(html):
    """Full data from a single product page: price/stock from Shopify's product JSON, notes and
    details from the store's description template ("Top Notes:" lists, then "Label: value" lines)."""
    s = Selector(html)
    raw = s.css("script[data-product-json]::text").get()
    if not raw:
        return None
    data = json.loads(raw)
    cents = lambda v: v / 100 if v else None  # Shopify stores prices in piastres: 330000 -> 3300.0

    notes, details, current_list = {}, {}, None
    for p in Selector(data.get("description") or "").css("p"):
        label = " ".join(t.strip() for t in p.css("strong ::text").getall()).strip()
        rest = " ".join(t.strip() for t in p.xpath("./node()[not(self::strong)]//text() | ./text()").getall()).strip()
        if label.endswith(":") and not rest:  # "Top Notes:" -> the next <p> holds the bullet list
            current_list = notes.setdefault(label[:-1].lower(), [])
        elif label.endswith(":"):  # "Size:" + " 75 ML"
            value = rest.lstrip(": ").strip()
            details[label[:-1].lower()] = _bullets(value) if "•" in value else value
            current_list = None
        elif current_list is not None and "•" in rest:
            current_list.extend(_bullets(rest))
            current_list = None

    return {
        "id": data["id"],
        "name": data["title"],
        "url": f"{SITE}/products/{data['handle']}",
        "price_egp": cents(data.get("price")),
        "regular_price_egp": cents(data.get("compare_at_price")),
        "available": data.get("available"),
        "tags": data.get("tags", []),
        "variants": [
            {"title": v["title"], "price_egp": cents(v.get("price")), "available": v.get("available")}
            for v in data.get("variants", [])
        ],
        "notes": notes,
        "details": details,  # e.g. type, size, gender, brand, collection, fragrance family, longevity, seasons
        "image": next(("https:" + i if i.startswith("//") else i for i in data.get("images") or []), None),
    }


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        html = f.read()
    print(json.dumps(parse_product(html) or parse(html), ensure_ascii=False, indent=2))
