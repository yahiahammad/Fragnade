from datetime import date

from fragnade.recommend import layering, recommend, season_for, wear_today
from test_similarity import FRESH, WARM, make


def link(i, name=None):
    return {"id": i, "name": name or f"P{i}", "brand": "B", "url": f"https://www.fragrantica.com/perfume/B/P-{i}.html"}


def owned_with_links(key, also=(), line=(), **kw):
    return make(key, people_also_like=[link(i) for i in also], same_collection=[link(i) for i in line], **kw)


def test_shared_links_rank_first_and_explain():
    a = owned_with_links("fra:1", also=[10, 11])
    b = owned_with_links("fra:2", also=[10, 12])
    recs = recommend([a, b], {}, {})
    assert recs[0]["key"] == "fra:10", recs
    assert "fra:1" not in {r["key"] for r in recs}
    assert recs[0]["reasons"][0] == "People who like fra:1 and fra:2 also like it."


def test_owned_perfumes_are_never_recommended():
    a = owned_with_links("fra:1", also=[2, 10])
    b = owned_with_links("fra:2", also=[1])
    assert {r["key"] for r in recommend([a, b], {}, {})} == {"fra:10"}


def test_ratings_weight_the_sources():
    a = owned_with_links("fra:1", also=[11])
    b = owned_with_links("fra:2", also=[12])
    recs = recommend([a, b], {"fra:1": 1, "fra:2": 5}, {})
    assert [r["key"] for r in recs] == ["fra:12", "fra:11"]


def test_same_line_reason():
    a = owned_with_links("fra:1", line=[20])
    assert recommend([a], {}, {})[0]["reasons"] == ["Same line as fra:1."]


def test_fetched_candidates_get_similarity_and_modes_differ():
    owned = [owned_with_links("fra:1", also=[30, 31], **FRESH)]
    known = {"fra:30": make("fra:30", **FRESH), "fra:31": make("fra:31", **WARM)}
    like = recommend(owned, {}, known, mode="like")
    different = recommend(owned, {}, known, mode="different")
    assert like[0]["key"] == "fra:30" and different[0]["key"] == "fra:31", (like, different)
    assert like[0]["best_match"]["score"] == 100
    assert any("Adds" in r for r in different[0]["reasons"]), different[0]["reasons"]


def test_seed_mode_only_follows_that_perfume():
    a = owned_with_links("fra:1", also=[10])
    b = owned_with_links("fra:2", also=[11, 12])
    assert {r["key"] for r in recommend([a, b], {}, {}, seed="fra:2")} == {"fra:11", "fra:12"}


def test_layering_prefers_complementary_pairs():
    fresh = make("fra:1", **FRESH)
    fresh2 = make("fra:2", **FRESH)
    warm = make("fra:3", **WARM)
    pairs = layering([fresh, fresh2, warm])
    top = pairs[0]
    assert {top["a"]["key"], top["b"]["key"]} & {"fra:3"} and top["why"], top
    assert all({p["a"]["key"], p["b"]["key"]} != {"fra:1", "fra:2"} for p in pairs)  # near-duplicates don't layer


def test_wear_today_follows_season_time_and_weather():
    fresh, warm = make("fra:1", **FRESH), make("fra:2", **WARM)
    assert wear_today([fresh, warm], {}, "winter", "night")[0]["key"] == "fra:2"
    picks = wear_today([fresh, warm], {}, "summer", "day", temp=31)
    assert picks[0]["key"] == "fra:1" and any("31" in r for r in picks[0]["reasons"]), picks[0]


def test_wear_today_rests_what_you_just_wore():
    fresh, fresh2 = make("fra:1", **FRESH), make("fra:2", **FRESH)
    picks = wear_today([fresh, fresh2], {"fra:1": 0}, "summer", "day")
    assert picks[0]["key"] == "fra:2"


def test_wear_today_occasion():
    office = make("fra:1", **FRESH)
    date_night = make("fra:2", **WARM)
    assert wear_today([office, date_night], {}, "spring", "day", occasion="office")[0]["key"] == "fra:1"
    assert wear_today([office, date_night], {}, "spring", "day", occasion="date")[0]["key"] == "fra:2"


def test_season_for_hemispheres():
    assert season_for(date(2026, 12, 5), 30.0) == "winter"
    assert season_for(date(2026, 12, 5), -33.9) == "summer"
    assert season_for(date(2026, 4, 1), None) == "spring"
