import pytest

from fragnade.search import guess_brand, search, title_score


@pytest.mark.parametrize("query,name,brand", [
    ("oud wo", "Oud Wood", "Tom Ford"), ("wood oud", "Oud Wood", "Tom Ford"),
    ("savuage", "Sauvage", "Dior"), ("jadore", "J'adore Eau de Parfum", "Dior"),
    ("hermes terre", "Terre d’Hermès", "Hermès"), ("MFK baccarat", "Baccarat Rouge 540", "Maison Francis Kurkdjian"),
    ("قصيدة", "قصيدة", "أجمل"),
])
def test_partial_names_typos_accents_abbreviations_and_arabic(query, name, brand):
    assert title_score(query, name, brand) >= 0.8


def test_exact_results_outrank_flankers_and_concentrations_remain_distinct():
    rows = [{"name": n, "brand": "Dior"} for n in ("Sauvage Elixir", "Sauvage Eau de Parfum", "Sauvage")]
    assert search("Sauvage", rows)[0]["name"] == "Sauvage"
    assert search("Dior Sauvage EDP", rows)[0]["name"] == "Sauvage Eau de Parfum"
    assert title_score("Sauvage EDP", "Sauvage EDT", "Dior") <= 0.7
    assert title_score("!!!", "Sauvage", "Dior") == 0


def test_brand_abbreviations_are_recognized_for_fallback_lookup():
    assert guess_brand("MFK Baccarat Rouge", ["Maison Francis Kurkdjian"])[0] == "Maison Francis Kurkdjian"
    assert guess_brand("قصيدة أجمل", ["أجمل"])[0] == "أجمل"
