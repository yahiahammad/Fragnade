from pathlib import Path

import pytest

from fragnade.search import best_cross_match, guess_brand, title_score
from fragnade.sources import detect, fragrantica_links, parfumo_brand, parfumo_perfume

FIX = Path(__file__).parent.parent / "fixtures"


def html(name):
    return (FIX / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("name,site", [
    ("sauvage.html", "fragrantica"), ("sauvage-edp-browser.html", "fragrantica"), ("parfumo-sauvage-edp.html", "parfumo"),
    ("parfumo-brand-dior.html", "parfumo-brand"), ("emarati-product.html", None),
])
def test_detect(name, site):
    assert detect(html(name)) == site


def test_parfumo_perfume_flat_notes():
    d = parfumo_perfume(html("parfumo-sauvage-edp.html"))
    assert (d["name"], d["brand"], d["year"], d["gender"]) == ("Sauvage Eau de Parfum", "Dior", 2018, "for men")
    assert d["url"] == "https://www.parfumo.com/Perfumes/Dior/Sauvage_Eau_de_Parfum"
    assert d["notes"] == {"notes": ["Ambroxan", "Sichuan pepper", "Bergamot", "Lavender", "Nutmeg", "Papua New Guinean vanilla", "Star anise"]}
    assert [a["name"] for a in d["accords"]][:2] == ["fresh", "spicy"] and d["accords"][0]["strength_pct"] == 100
    assert d["ratings"]["longevity"] == {"score": 8.0, "ratings": 3261}
    assert d["image"].startswith("https://media.parfumo.com/")


@pytest.mark.parametrize("gender", ["for women and men", "for men and women"])
def test_parfumo_unisex_description_preserves_both_genders(gender):
    page = html("parfumo-sauvage-edp.html").replace("for men", gender)
    assert parfumo_perfume(page)["gender"] == gender


def test_parfumo_perfume_pyramid():
    d = parfumo_perfume(html("parfumo-jadore.html"))
    assert d["name"] == "J'adore Eau de Parfum" and d["gender"] == "for women"
    assert set(d["notes"]) == {"top notes", "middle notes", "base notes"}
    assert "Comorian ylang-ylang" in d["notes"]["top notes"]


def test_parfumo_brand_page():
    page = parfumo_brand(html("parfumo-brand-dior.html"))
    assert page["last_page"] == 18 and len(page["perfumes"]) == 20
    edp = next(p for p in page["perfumes"] if p["url"].endswith("/Sauvage_Eau_de_Parfum"))
    assert (edp["name"], edp["brand"]) == ("Sauvage Eau de Parfum", "Dior")
    assert page["page_params"]["b_id"] == "28" and "current_page" not in page["page_params"]
    assert parfumo_brand(html("parfumo-brand-dior-p2.html"))["perfumes"]


def test_fragrantica_links_from_any_page():
    links = fragrantica_links(html("sauvage.html"))
    bleu = next(link for link in links if link["key"].endswith(":9099") or link["name"] == "Bleu de Chanel")
    assert bleu["brand"] == "Chanel" and bleu["url"].startswith("https://www.fragrantica.com/perfume/Chanel/")
    assert len({link["key"] for link in links}) == len(links)


def test_title_score_ranks_concentration():
    q = "dior sauvage edp"
    edp, edt, other = (title_score(q, n, "Dior") for n in ("Sauvage Eau de Parfum", "Sauvage", "J'adore"))
    assert edp == 1.0 and edp > edt > other


def test_guess_brand():
    assert guess_brand("dior sauvage edp", ["Chanel", "Dior"]) == ("Dior", "sauvage edp")
    assert guess_brand("Tom Ford tobacco vanille", ["Tom Ford", "Tom"]) == ("Tom Ford", "tobacco vanille")
    assert guess_brand("unknown thing", ["Dior"]) == (None, "unknown thing")


def test_cross_match_fragrantica_to_parfumo():
    stubs = parfumo_brand(html("parfumo-brand-dior.html"))["perfumes"]
    match, confidence = best_cross_match({"name": "Sauvage Eau de Parfum", "brand": "Dior", "year": 2018}, stubs)
    assert match["url"].endswith("/Sauvage_Eau_de_Parfum") and confidence >= 0.9
    match, confidence = best_cross_match({"name": "Something Else Entirely", "brand": "Dior", "year": 2001}, stubs)
    assert confidence < 0.75


def test_cross_match_respects_concentration():
    edt = [{"name": "Sauvage Eau de Toilette", "brand": "Dior", "year": 2018}]
    _, conf = best_cross_match({"name": "Sauvage Eau de Parfum", "brand": "Dior", "year": 2018}, edt)
    assert conf < 0.75  # different concentration: not the same perfume
    _, conf = best_cross_match({"name": "Sauvage", "brand": "Dior", "year": 2015}, edt)
    assert 0.75 <= conf < 0.9  # concentration unknown on one side: ask the user


def test_brand_card_names_with_a_year_in_brackets():
    names = [p["name"] for p in parfumo_brand(html("parfumo-brand-dior.html"))["perfumes"]]
    assert not any(n.count("(") != n.count(")") for n in names), names
