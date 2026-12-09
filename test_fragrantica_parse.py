"""Self-check against saved Fragrantica pages in fixtures/. Usage: python test_fragrantica_parse.py"""
from pathlib import Path

from fragrantica_parse import parse

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return parse((FIXTURES / name).read_text(encoding="utf-8"))


def check_common(d):
    assert d["brand"] == "Dior" and d["gender"] == "for men", d
    assert d["accords"][0] == {"name": "fresh spicy", "strength_pct": 100.0}, d["accords"][:2]
    assert {"top notes", "middle notes", "base notes"} <= d["notes"].keys(), d["notes"].keys()
    assert [p["name"] for p in d["perfumers"]] == ["François Demachy"], d["perfumers"]
    assert d["image"].endswith(f"/perfume/o.{d['id']}.jpg") and len(d["description"]) > 100, d["image"]
    assert set(d["votes"]["rating"]) == {"love", "like", "ok", "dislike", "hate"}, d["votes"]
    assert {"winter", "spring", "summer", "fall", "day", "night"} <= d["votes"]["when to wear"].keys(), d["votes"]
    related = d["same_collection"] + d["people_also_like"]
    assert related and all(p["name"] and p["brand"] and p["id"] for p in related), related[:2]


d = load("sauvage.html")
check_common(d)
assert (d["id"], d["name"], d["year"], d["family"]) == (31861, "Sauvage", 2015, "Aromatic Fougere"), d
assert d["rating_count"] > 30000 and d["review_count"] == "4.3K", (d["rating_count"], d["review_count"])
assert "Calabrian bergamot" in d["notes"]["top notes"] and "Ambroxan" in d["notes"]["base notes"], d["notes"]
assert any(p["id"] == 68415 for p in d["same_collection"]), d["same_collection"][:2]
assert {"name": "Bleu de Chanel", "brand": "Chanel"}.items() <= d["people_also_like"][0].items(), d["people_also_like"][0]

# Expected values copied from the page as seen in a browser.
d = load("sauvage-edp.html")
check_common(d)
assert (d["id"], d["name"], d["year"], d["family"]) == (48100, "Sauvage Eau de Parfum", 2018, "Oriental Fougere"), d
assert (d["rating"], d["rating_count"], d["review_count"]) == (4.21, 15453, "1.6K"), d
assert d["notes"] == {
    "top notes": ["Bergamot"],
    "middle notes": ["Sichuan Pepper", "Lavender", "Star Anise", "Nutmeg"],
    "base notes": ["Ambroxan", "Vanilla"],
}, d["notes"]
assert [a["name"] for a in d["accords"]] == [
    "fresh spicy", "citrus", "amber", "lavender", "musky", "aromatic", "herbal", "anis", "soft spicy", "floral"
], d["accords"]
assert d["votes"]["rating"] == {"love": "8k", "like": "4.6k", "ok": "1.3k", "dislike": "1.1k", "hate": "423"}, d["votes"]
assert len(d["same_collection"]) == 10 and len(d["people_also_like"]) == 20
assert {"name": "Versace Pour Homme", "brand": "Versace"}.items() <= d["people_also_like"][1].items(), d["people_also_like"][1]

assert "longevity" not in d["votes"]  # raw HTML: these votes are encrypted, not rendered

# Same perfume saved from a browser with Ctrl+S, "Webpage, Complete": the rendered vote cards are present.
d = load("sauvage-edp-browser.html")
check_common(d)
assert (d["id"], d["rating_count"]) == (48100, 15453), d
assert d["votes"]["longevity"] == {
    "very weak": "153", "weak": "309", "moderate": "2.7k", "long lasting": "6.4k", "eternal": "1k"
}, d["votes"]["longevity"]
assert d["votes"]["sillage"] == {"intimate": "470", "moderate": "3.7k", "strong": "5.6k", "enormous": "845"}, d["votes"]
assert list(d["votes"]["gender"]) == ["female", "more female", "unisex", "more male", "male"], d["votes"]["gender"]
assert list(d["votes"]["price value"]) == ["way overpriced", "overpriced", "ok", "good value", "great value"], d["votes"]

print("ok")
