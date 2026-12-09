from pathlib import Path

import pytest

import fragrantica_parse
from fragnade.similarity import buy_check, profile, similarity, to_number

FIX = Path(__file__).parent.parent / "fixtures"


def fra(name, **over):
    d = fragrantica_parse.parse((FIX / name).read_text(encoding="utf-8"))
    return profile({"key": f"fra:{d['id']}", "source": "fragrantica", "data": d, **over})


def make(key, accords=(), top=(), mid=(), base=(), wear=None, family=None, perfumers=(), line=(), **extra):
    """A hand-built Fragrantica-style record."""
    data = {
        "id": int(key.split(":")[1]), "name": key, "brand": "Test", "family": family,
        "accords": [{"name": n, "strength_pct": s} for n, s in accords],
        "notes": {"top notes": list(top), "middle notes": list(mid), "base notes": list(base)},
        "perfumers": [{"name": p} for p in perfumers],
        "votes": {"when to wear": wear or {}},
        "same_collection": [{"id": i} for i in line],
        "people_also_like": [],
        **extra,
    }
    return profile({"key": key, "source": "fragrantica", "data": data})


@pytest.mark.parametrize("text,expected", [
    ("13.5k", 13500), ("1.6K", 1600), ("423", 423), ("8k", 8000), ("", 0), (None, 0), ("1,234", 1234), ("2.1M", 2100000),
    ("1.2.3", 0),
])
def test_to_number(text, expected):
    assert to_number(text) == expected


def test_profile_from_fixture():
    p = fra("sauvage-edp-browser.html")
    assert p["accords"]["fresh spicy"] == 1.0
    assert p["notes"]["ambroxan"] == 3 and p["notes"]["bergamot"] == 1  # base x3, top x1
    assert set(p["wear"]) == {"winter", "spring", "summer", "fall", "day", "night"}
    assert max(p["wear"][s] for s in ("winter", "spring", "summer", "fall")) == 1.0  # seasons scaled to the top season
    assert 0.6 < p["longevity"] < 0.8 and 0.5 < p["sillage"] < 0.8  # from the browser-saved vote cards
    assert 31861 in p["line"]


def test_parfumo_ratings_fill_longevity_when_votes_missing():
    p = fra("sauvage-edp.html", parfumo={"longevity": {"score": 8.0, "ratings": 3261}, "sillage": {"score": 7.8, "ratings": 3255}})
    assert (p["longevity"], p["sillage"]) == (0.8, 0.78)


def test_identical_perfume_scores_100():
    p = fra("sauvage-edp.html")
    assert similarity(p, p)["score"] == 100


def test_sauvage_edt_vs_edp_is_close_and_explained():
    r = similarity(fra("sauvage.html"), fra("sauvage-edp.html"))
    assert 60 <= r["score"] < 100, r
    text = " ".join(r["reasons"])
    assert "fresh spicy" in text and "Ambroxan" in text and "François Demachy" in text and "Same line" in text, text
    assert {p["name"] for p in r["parts"]} == {"accords", "notes", "wear", "family", "perfumer", "line"}
    assert "Both fougere (Aromatic Fougere vs Oriental Fougere)." in r["reasons"], r["reasons"]


def test_unrelated_perfumes_score_low():
    a = make("fra:1", accords=[("citrus", 100), ("aquatic", 80)], top=["Lemon"], base=["Musk"], wear={"summer": "900", "day": "800", "winter": "10", "night": "50"})
    b = make("fra:2", accords=[("vanilla", 100), ("amber", 90)], top=["Rum"], base=["Vanilla", "Tonka Bean"], wear={"winter": "900", "night": "800", "summer": "20", "day": "100"})
    assert similarity(a, b)["score"] < 25


def test_missing_parts_are_dropped_not_zeroed():
    a = make("fra:1", accords=[("woody", 100)])
    b = make("fra:2", accords=[("woody", 100)])
    r = similarity(a, b)
    assert r["score"] >= 90  # only accords comparable, and they match
    assert "notes" in r["missing"]


def test_note_variants_match():
    a = make("fra:1", top=["Calabrian bergamot"], base=["Papua New Guinean vanilla"])
    b = make("fra:2", top=["Bergamot"], base=["Vanilla"])
    assert similarity(a, b)["parts_by_name"]["notes"]["score"] == 1.0


FRESH = dict(accords=[("citrus", 100), ("fresh spicy", 80)], top=["Bergamot"], base=["Ambroxan"],
             wear={"summer": "900", "spring": "800", "day": "900", "winter": "50", "fall": "200", "night": "100"})
WARM = dict(accords=[("vanilla", 100), ("amber", 90), ("warm spicy", 60)], base=["Vanilla", "Tonka Bean"],
            wear={"winter": "900", "fall": "800", "night": "900", "summer": "20", "spring": "100", "day": "100"})


def test_buy_check_redundant():
    owned = [make("fra:1", **FRESH), make("fra:2", **WARM)]
    v = buy_check(make("fra:3", **FRESH), owned)
    assert v["verdict"] == "redundant" and v["matches"][0]["key"] == "fra:1", v
    assert "1 close match" in v["headline"]


def test_buy_check_fills_gap():
    owned = [make("fra:1", **FRESH), make("fra:4", accords=[("aquatic", 100), ("citrus", 70)], wear=FRESH["wear"])]
    v = buy_check(make("fra:3", **WARM), owned)
    assert v["verdict"] == "fills a gap", v
    assert "winter" in v["adds"]["slots"] and "vanilla" in v["adds"]["accords"], v["adds"]


def test_buy_check_adds_variety():
    owned = [make("fra:1", **FRESH), make("fra:2", **WARM)]
    middle = make("fra:3", accords=[("citrus", 100), ("woody", 80), ("amber", 40)], top=["Bergamot"], base=["Cedar"],
                  wear={"spring": "900", "fall": "800", "day": "700", "night": "600", "summer": "500", "winter": "500"})
    assert buy_check(middle, owned)["verdict"] == "adds variety"


def test_buy_check_empty_collection():
    assert buy_check(make("fra:3", **WARM), [])["verdict"] == "fills a gap"


def test_accords_credit_shared_character_across_site_vocabularies():
    fra_style = make("fra:1", accords=[("fresh spicy", 100), ("citrus", 80)])
    pmo_style = make("fra:2", accords=[("fresh", 100), ("spicy", 85)])
    unrelated = make("fra:3", accords=[("vanilla", 100), ("amber", 85)])
    assert similarity(fra_style, pmo_style)["parts_by_name"]["accords"]["score"] > similarity(fra_style, unrelated)["parts_by_name"]["accords"]["score"]


def test_wear_reason_without_season_votes():
    a = make("fra:1", accords=[("woody", 100)])
    b = make("fra:2", accords=[("woody", 100)])
    a["longevity"], a["sillage"], b["longevity"], b["sillage"] = 0.8, 0.7, 0.78, 0.72
    assert similarity(a, b)["parts_by_name"]["wear"]["why"] == "Similar longevity and sillage."


def test_missing_line_data_on_one_side_is_not_different():
    a = make("fra:1", accords=[("woody", 100)], line=[5])
    b = make("fra:2", accords=[("woody", 100)])
    assert "line" in similarity(a, b)["missing"]
