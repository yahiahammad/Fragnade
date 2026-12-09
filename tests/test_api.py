from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fragnade import fetch
from fragnade.api import app

FIX = Path(__file__).parent.parent / "fixtures"
EDT = "https://www.fragrantica.com/perfume/Dior/Sauvage-31861.html"
EDP = "https://www.fragrantica.com/perfume/Dior/Sauvage-Eau-de-Parfum-48100.html"


@pytest.fixture
def client():
    return TestClient(app, base_url="http://localhost", headers={"X-Fragnade": "1"}, client=("127.0.0.1", 50000))


def add(client, url, status="owned"):
    job = client.post("/api/add", json={"url": url, "status": status}).json()
    assert job["state"] == "done", job
    return job["result"]["key"]


def test_add_by_link_stores_data_and_links_parfumo(client, offline):
    key = add(client, EDP)
    assert key == "fra:48100"
    p = client.get(f"/api/perfumes/{key}").json()
    assert p["name"] == "Sauvage Eau de Parfum" and p["status"] == "owned" and p["origin"] == "fetch"
    assert "longevity" not in p["data"]["votes"]  # never taken from an automated fetch
    assert p["parfumo"]["longevity"]["score"] == 8.0  # ...Parfumo's average fills in instead
    assert p["longevity"] == 0.8
    assert offline.count(EDP) == 1
    add(client, EDP)  # second add: served from the cache, not fetched again
    assert offline.count(EDP) == 1


def test_import_saved_file_keeps_browser_votes(client):
    page = (FIX / "sauvage-edp-browser.html").read_bytes()
    r = client.post("/api/import", files={"file": ("page.html", page, "text/html")}, data={"status": "wishlist"}).json()
    p = client.get(f"/api/perfumes/{r['key']}").json()
    assert p["origin"] == "saved file" and p["status"] == "wishlist"
    assert p["data"]["votes"]["longevity"]["long lasting"] == "6.4k"


def test_import_rejects_files_over_the_limit(client):
    r = client.post("/api/import", files={"file": ("big.html", b"x" * 20_000_001)})
    assert r.status_code == 400 and "too big" in r.json()["detail"]


def test_import_rejects_other_pages(client):
    page = (FIX / "emarati-product.html").read_bytes()
    assert client.post("/api/import", files={"file": ("x.html", page)}).status_code == 400


def test_add_parfumo_link(client):
    key = add(client, "https://www.parfumo.com/Perfumes/Dior/J_Adore")
    p = client.get(f"/api/perfumes/{key}").json()
    assert key == "pmo:Dior/J_Adore" and p["name"] == "J'adore Eau de Parfum" and p["accords"]


def test_foreign_links_are_rejected(client):
    assert client.post("/api/add", json={"url": "https://example.com/x"}).status_code == 400
    assert client.post("/api/add", json={"url": EDT, "status": "stolen"}).status_code == 422


def test_find_by_name_and_online(client):
    add(client, EDT)
    found = client.get("/api/find", params={"q": "dior sauvage elixir"}).json()
    assert found["brand"] == "Dior" and found["matches"][0]["name"] == "Sauvage Elixir"  # known from Sauvage's links
    job = client.post("/api/find/online", json={"query": "jadore", "brand": "Dior"}).json()
    assert job["state"] == "done", job
    names = [m["name"] for m in job["result"]["matches"]]
    assert "J'adore Eau de Parfum" in names, names


def test_buy_check_recommendations_and_insights(client):
    add(client, EDT)
    add(client, EDP, status=None)  # fetched for a buy check, not owned
    v = client.get("/api/perfumes/fra:48100/check").json()
    assert v["verdict"] in ("redundant", "adds variety", "fills a gap") and v["matches"][0]["key"] == "fra:31861"
    assert v["matches"][0]["reasons"]
    recs = client.get("/api/recommendations").json()
    assert recs and recs[0]["reasons"] and all(r["key"] != "fra:31861" for r in recs)
    assert any(r["key"] == "fra:48100" and r["fetched"] for r in recs)
    assert client.get("/api/recommendations", params={"mode": "different", "seed": "fra:31861"}).json()
    ins = client.get("/api/insights").json()
    assert ins["count"] == 1 and ins["accords"][0]["name"] == "fresh spicy"
    assert {c["slot"] for c in ins["coverage"]} == {"winter", "spring", "summer", "fall", "day", "night"}


def test_shelf_wears_today_layering(client):
    key = add(client, EDT)
    p = client.patch(f"/api/shelf/{key}", json={"rating": 4.5, "bottle_ml": 100, "fill_pct": 60, "tags": ["signature"]}).json()
    assert p["rating"] == 4.5 and p["shelf"]["tags"] == ["signature"]
    assert client.post("/api/wears", json={"key": key, "occasion": "office"}).status_code == 200
    assert client.post("/api/wears", json={"key": key, "worn_on": "not-a-date"}).status_code == 400
    assert client.get("/api/wears").json()[0]["name"] == "Sauvage"
    today = client.get("/api/today", params={"temp": 30, "occasion": "office"}).json()
    assert today["picks"][0]["key"] == key and "Worn today: give it a rest." in today["picks"][0]["reasons"]
    assert client.get("/api/layering").json() == []  # one perfume: nothing to pair
    assert client.get("/api/collection").json()[0]["wear_count"] == 1
    client.delete(f"/api/shelf/{key}")
    assert client.get("/api/collection").json() == []


def test_uncertain_parfumo_match_waits_for_user(client, monkeypatch):
    from fragnade import service
    monkeypatch.setattr(service, "SURE", 1.01)  # force the "ask the user" path
    key = add(client, EDP)
    p = client.get(f"/api/perfumes/{key}").json()
    assert p["parfumo"] is None and p["parfumo_suggest"]["url"].endswith("/Sauvage_Eau_de_Parfum")
    job = client.post(f"/api/perfumes/{key}/parfumo", json={"accept": True}).json()
    assert job["state"] == "done", job
    assert client.get(f"/api/perfumes/{key}").json()["parfumo"]["sillage"]["score"] == 7.8


def test_unknown_perfume_is_404(client):
    assert client.get("/api/perfumes/fra:1").status_code == 404
    assert client.get("/api/perfumes/fra:1/check").status_code == 404


def test_writes_need_the_app_header_and_localhost():
    bare = TestClient(app, base_url="http://localhost")
    assert bare.get("/api/collection").status_code == 200
    assert bare.post("/api/add", json={"url": EDT}).status_code == 403  # a cross-site form can't add this header
    assert bare.get("/api/collection", headers={"host": "evil.example"}).status_code == 403
    assert bare.get("/api/collection", headers={"host": "127.0.0.1:8000"}).status_code == 200


def test_lan_accepts_only_the_configured_host_and_keeps_write_guard(monkeypatch):
    monkeypatch.setenv("FRAGNADE_LAN_HOST", "192.168.1.20")
    bare = TestClient(app, base_url="http://192.168.1.20:8000")
    assert bare.get("/api/collection").status_code == 200
    assert bare.post("/api/add", json={"url": EDT}).status_code == 403
    assert bare.get("/api/collection", headers={"host": "192.168.1.21:8000"}).status_code == 403
    assert bare.get("/api/collection", headers={"host": "evil.example"}).status_code == 403


def test_lan_devices_cannot_change_settings(monkeypatch):
    monkeypatch.setenv("FRAGNADE_LAN_HOST", "192.168.1.20")
    lan = dict(base_url="http://192.168.1.20:8000", headers={"X-Fragnade": "1"})
    phone = TestClient(app, client=("192.168.1.30", 50000), **lan)
    assert phone.get("/api/sources").status_code == 200
    assert phone.patch("/api/sources", json={"fragrantica_enabled": True}).status_code == 403
    assert phone.patch("/api/sources", json={"tavily_api_key": "stolen"}).status_code == 403
    assert TestClient(app, client=("192.168.1.20", 50000), **lan).patch("/api/sources", json={}).status_code == 200  # this computer
    assert TestClient(app, client=("testclient", 50000), base_url="http://localhost",
                      headers={"X-Fragnade": "1"}).patch("/api/sources", json={}).status_code == 403  # unknown peer


@pytest.mark.parametrize("url", ["http://www.fragrantica.com/perfume/Dior/Sauvage-31861.html", "https://fragrantica.com.evil.io/x",
                                 "https://user@www.parfumo.com/Perfumes/Dior", "https://www.parfumo.com:8080/Perfumes/Dior"])
def test_only_exact_https_hosts(url):
    with pytest.raises(ValueError):
        fetch.site(url)


def test_fragrantica_fetch_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("FRAGNADE_NO_FRAGRANTICA_FETCH", "1")
    with pytest.raises(RuntimeError, match="switched off"):
        fetch._fragrantica(EDT)


def test_refetch_keeps_votes_from_a_saved_page(client, offline):
    page = (FIX / "sauvage-edp-browser.html").read_bytes()
    key = client.post("/api/import", files={"file": ("p.html", page)}, data={"status": "owned"}).json()["key"]
    add(client, EDP)  # re-pasting the link: already stored, so nothing is fetched
    assert EDP not in offline
    job = client.post(f"/api/perfumes/{key}/refresh").json()  # an explicit refresh does fetch...
    assert job["state"] == "done" and offline.count(EDP) == 1
    p = client.get(f"/api/perfumes/{key}").json()
    assert p["data"]["votes"]["longevity"]["long lasting"] == "6.4k"  # ...but keeps the saved votes
    assert p["origin"] == "saved file"


def test_unrecognised_pages_are_not_cached(client, monkeypatch):
    import conftest
    url = "https://www.parfumo.com/Perfumes/Dior/Not_A_Perfume"
    monkeypatch.setitem(conftest.PAGES, url, "emarati-product.html")  # a 200 that isn't a perfume page
    job = client.post("/api/add", json={"url": url}).json()
    assert job["state"] == "error" and "perfume page" in job["error"]
    assert not fetch.cache_path(url).exists()


def test_parfumo_link_of_an_owned_perfume_is_recognised(client):
    key = add(client, EDP)  # auto-linked to Parfumo's Sauvage EDP
    pmo = "https://www.parfumo.com/Perfumes/Dior/Sauvage_Eau_de_Parfum"
    assert add(client, pmo, status=None) == key  # no duplicate entry
    assert [p["key"] for p in client.get("/api/collection").json()] == [key]


@pytest.mark.parametrize("url", ["https://www.parfumo.com/Users/someone", "https://www.parfumo.com/s_perfumes.php?q=x",
                                 "https://www.parfumo.com/API/x", "https://www.fragrantica.com/board/viewtopic.php?id=1",
                                 "https://www.fragrantica.com/search/?query=x"])
def test_only_perfume_and_brand_pages_are_fetched(url):
    with pytest.raises(ValueError):
        fetch.site(url)


def test_requests_to_a_site_are_spaced(monkeypatch, tmp_path):
    clock = {"t": 1000.0}
    slept = []
    monkeypatch.setattr(fetch, "DELAY", 3.0)
    monkeypatch.setattr(fetch, "_last", {})
    monkeypatch.setattr(fetch.time, "monotonic", lambda: clock["t"])
    monkeypatch.setattr(fetch.time, "sleep", lambda s: (slept.append(s), clock.__setitem__("t", clock["t"] + s)))
    fetch.get("https://www.parfumo.com/Perfumes/Dior")
    fetch.get("https://www.parfumo.com/Perfumes/Dior/J_Adore")
    fetch.get("https://www.parfumo.com/Perfumes/Dior/J_Adore")  # cached: no request, no wait
    assert slept == [3.0]


def test_shelf_validation(client):
    key = add(client, EDT, status=None)
    assert client.patch(f"/api/shelf/{key}", json={"rating": 4}).status_code == 400  # not on the shelf yet
    add(client, EDT)
    assert client.patch(f"/api/shelf/{key}", json={"rating": 9}).status_code == 422
    assert client.patch(f"/api/shelf/{key}", json={"status": None, "rating": 3}).status_code == 200
    assert client.post("/api/wears", json={"key": key, "worn_on": "2999-01-01"}).status_code == 400


@pytest.mark.parametrize("status", ["owned", "wishlist", None])
def test_buy_check_preserves_candidate_shelf_status(client, status):
    key = add(client, EDT, status=status)
    candidate = client.get(f"/api/perfumes/{key}/check").json()["candidate"]
    assert candidate["status"] == status


def test_buy_check_recognises_the_owned_candidate(client):
    key = add(client, EDT)
    result = client.get(f"/api/perfumes/{key}/check").json()
    assert result["verdict"] == "redundant"
    assert "already own" in result["headline"].lower()


def test_wear_log_rejects_nonpositive_limits(client):
    assert client.get("/api/wears?limit=-1").status_code == 422
    assert client.get("/api/wears?limit=0").status_code == 422


def test_most_worn_filters_removed_bottles_before_ranking(client):
    from fragnade import db
    key = add(client, EDT)
    client.post("/api/wears", json={"key": key})
    with db.connect() as c:
        for n in range(5):
            old_key = f"fra:old{n}"
            db.add_stub(c, {"key": old_key, "name": f"Old bottle {n}"})
            for _ in range(2):
                c.execute("INSERT INTO wears(key, worn_on) VALUES(?,?)", (old_key, "2026-01-01"))
    result = client.get("/api/insights").json()
    assert result["most_worn"] == [{"key": key, "name": "Sauvage", "count": 1}]
