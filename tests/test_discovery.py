"""Global search uses real perfume URLs, stays separate from detail fetching, and caches safely."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from fragnade import db, discovery, service
from fragnade.api import app

FRA = "https://www.fragrantica.com/perfume/Ajmal/Qasida-137638.html"
PMO = "https://www.parfumo.com/Perfumes/Ajmal/qasida"
HITS = [{"url": FRA, "title": "Qasida Ajmal perfume - a fragrance for women and men"},
        {"url": PMO, "title": "Qasida by Ajmal » Reviews & Perfume Facts"}]


def provider(monkeypatch, status=200, hits=None, keyless=False):
    calls = []
    discovery.set_api_key("" if keyless else "test-key", keyless=keyless)

    def post(url, **kwargs):
        calls.append((url, kwargs))
        return httpx.Response(status, json={"results": HITS if hits is None else hits})

    monkeypatch.setattr(discovery.httpx, "post", post)
    return calls


def test_name_only_discovery_remembers_links_without_fetching_details(monkeypatch, offline):
    calls = provider(monkeypatch)
    result = service.find_online({}, "Qasida")
    assert {m["url"] for m in result["matches"]} == {FRA, PMO}
    assert all(m["name"] == "Qasida" and m["brand"] == "Ajmal" and not m["fetched"] for m in result["matches"])
    assert result["discovery_used"] and not result["warnings"]
    assert offline == []
    assert len(calls) == 1
    assert calls[0][1]["json"]["query"] == "Qasida perfume"
    assert calls[0][1]["headers"]["Authorization"] == "Bearer test-key"
    assert calls[0][1]["json"]["include_domains"] == ["fragrantica.com", "parfumo.com"]
    assert calls[0][1]["json"]["search_depth"] == "basic"
    assert calls[0][1]["json"]["auto_parameters"] is False
    assert calls[0][1]["json"]["include_answer"] is False
    assert discovery.usage()["used"] == 1
    with db.connect() as c:
        assert db.get(c, "fra:137638")["data"] is None


def test_search_cache_survives_repeated_queries_but_explicit_refresh_reloads(monkeypatch):
    calls = provider(monkeypatch)
    first = discovery.lookup("Qasida")
    assert discovery.lookup("  qasida ") == first
    assert len(calls) == 1
    discovery.lookup("Qasida", refresh=True)
    assert len(calls) == 2
    for path in (db.data_dir() / "cache").glob("search-*.json"):
        assert "test-key" not in path.read_text(encoding="utf-8")


def test_expired_search_cache_is_reloaded(monkeypatch):
    calls = provider(monkeypatch)
    discovery.lookup("Qasida")
    path = next((db.data_dir() / "cache").glob("search-*.json"))
    value = json.loads(path.read_text(encoding="utf-8"))
    value["created_at"] = 0
    path.write_text(json.dumps(value), encoding="utf-8")
    discovery.lookup("Qasida")
    assert len(calls) == 2


@pytest.mark.parametrize("url", [
    "https://www.fragrantica.com/designers/Ajmal.html", "https://www.fragrantica.com/board/viewtopic.php?id=1",
    "https://www.parfumo.com/Perfumes/Ajmal", "https://www.parfumo.com/search?q=Qasida",
    "https://www.fragrantica.com.evil.test/perfume/Ajmal/Qasida-137638.html",
    "http://www.parfumo.com/Perfumes/Ajmal/qasida", "https://user@www.parfumo.com/Perfumes/Ajmal/qasida",
    "https://www.parfumo.com:443/Perfumes/Ajmal/qasida", "https://example.com/Perfumes/Ajmal/qasida",
    "https://www.fragrantica.com/other/perfume/Ajmal/Qasida-137638.html",
])
def test_discovery_rejects_non_perfume_links(url):
    assert discovery.perfume_link({"url": url}) is None


def test_discovery_normalizes_duplicates_and_uses_url_when_title_is_missing(monkeypatch):
    provider(monkeypatch, hits=[*HITS, {"url": FRA + "?tracking=1#votes"},
                               {"url": "https://www.parfumo.com/Perfumes/Ajmal"}, None])
    links = discovery.lookup("Qasida")
    assert len(links) == 2
    assert discovery.perfume_link({"url": FRA})["name"] == "Qasida"
    assert discovery.perfume_link({"url": "https://www.parfumo.com/Perfumes/Dior/J_Adore",
                                   "title": "J&#39;adore (Eau de Parfum) by Dior » Reviews"})["name"] == "J'adore (Eau de Parfum)"


@pytest.mark.parametrize("status,message", [(401, "API key"), (403, "API key"), (429, "limit"),
                                          (432, "allowance"), (433, "allowance"), (503, "unavailable")])
def test_provider_errors_keep_local_matches_and_do_not_leak_the_key(monkeypatch, status, message):
    provider(monkeypatch, status=status)
    with db.connect() as c:
        db.add_stub(c, {"key": "fra:137638", "source": "fragrantica", "url": FRA, "name": "Qasida", "brand": "Ajmal"})
    result = service.find_online({}, "Qasida")
    assert result["matches"][0]["name"] == "Qasida"
    assert message in result["warnings"][0]
    assert "test-key" not in json.dumps(result)


def test_failed_global_search_falls_back_to_brand_lookup(monkeypatch):
    provider(monkeypatch, status=503)
    result = service.find_online({}, "Sauvage EDP", "Dior")
    assert result["matches"] and result["warnings"]


def test_disconnected_search_explains_setup_without_guessing_a_brand(offline):
    result = service.find_online({}, "Qasida")
    assert not result["matches"] and "Search settings" in result["warnings"][0]
    assert not offline


def test_credential_is_persisted_but_never_returned_and_can_be_disconnected(monkeypatch):
    client = TestClient(app, base_url="http://localhost", headers={"X-Fragnade": "1"}, client=("127.0.0.1", 50000))
    assert not client.get("/api/sources").json()["discovery_enabled"]
    saved = client.patch("/api/sources", json={"tavily_api_key": "test-secret-key"})
    assert saved.status_code == 200 and saved.json()["discovery_enabled"]
    assert "test-secret-key" not in saved.text + client.get("/api/sources").text
    monkeypatch.setenv("TAVILY_API_KEY", "different-env-key")
    assert discovery.api_key() == "test-secret-key"
    assert client.patch("/api/sources", json={"tavily_api_key": ""}).json()["discovery_enabled"] is False


def test_keyless_search_is_the_default_and_sends_no_account_credentials(monkeypatch):
    calls = provider(monkeypatch, keyless=True)
    discovery._settings_path().unlink()  # A fresh installation has no saved settings.
    assert discovery.enabled() and not discovery.api_key()
    assert discovery.lookup("Qasida")
    headers = calls[0][1]["headers"]
    assert headers["X-Tavily-Access-Mode"] == "keyless" and "Authorization" not in headers


def test_old_brave_key_is_never_sent_to_tavily(monkeypatch):
    calls = provider(monkeypatch, keyless=True)
    discovery._settings_path().write_text(json.dumps({"brave_search_key": "old-brave-secret"}), encoding="utf-8")
    discovery.lookup("Qasida")
    assert "old-brave-secret" not in json.dumps(calls)
    assert calls[0][1]["headers"]["X-Tavily-Access-Mode"] == "keyless"


def test_keyless_can_be_enabled_from_settings_without_an_api_key():
    client = TestClient(app, base_url="http://localhost", headers={"X-Fragnade": "1"}, client=("127.0.0.1", 50000))
    data = client.patch("/api/sources", json={"tavily_keyless": True}).json()
    assert data["discovery_enabled"] and data["discovery_mode"] == "keyless"
    assert client.patch("/api/sources", json={"tavily_keyless": True, "tavily_api_key": "test"}).status_code == 400


def test_monthly_cap_survives_repeated_requests_but_does_not_block_cache(monkeypatch):
    calls = provider(monkeypatch)
    monkeypatch.setattr(discovery, "MONTHLY_REQUEST_LIMIT", 2)
    discovery.lookup("Qasida")
    discovery.lookup("Qasida", refresh=True)
    assert discovery.usage() == {"used": 2, "limit": 2}
    assert discovery.lookup("Qasida")  # Cached lookups still work at the limit.
    with pytest.raises(RuntimeError, match="monthly limit"):
        discovery.lookup("Another fragrance")
    assert len(calls) == 2


def test_monthly_counter_resets_and_failed_requests_count_conservatively(monkeypatch):
    calls = provider(monkeypatch, status=429)
    monkeypatch.setattr(discovery, "_month", lambda: "2026-01")
    with pytest.raises(RuntimeError, match="limit"):
        discovery.lookup("Qasida")
    assert discovery.usage()["used"] == 1 and len(calls) == 1  # No automatic retry.
    monkeypatch.setattr(discovery, "_month", lambda: "2026-02")
    assert discovery.usage()["used"] == 0


def test_missing_proxy_support_keeps_local_results_available(monkeypatch):
    provider(monkeypatch)

    def missing_proxy(*args, **kwargs):
        raise ImportError("Missing optional SOCKS dependency")

    monkeypatch.setattr(discovery.httpx, "post", missing_proxy)
    result = service.find_online({}, "Qasida")
    assert "proxy" in result["warnings"][0]
    assert "test-key" not in json.dumps(result)


def test_api_accepts_name_only_search_and_requires_explicit_selection(monkeypatch, offline):
    provider(monkeypatch)
    client = TestClient(app, base_url="http://localhost", headers={"X-Fragnade": "1"}, client=("127.0.0.1", 50000))
    job = client.post("/api/find/online", json={"query": "Qasida"}).json()
    assert job["state"] == "done" and len(job["result"]["matches"]) == 2
    assert not client.get("/api/collection").json() and not offline


def test_explicit_brand_filter_does_not_include_other_houses():
    with db.connect() as c:
        for n, brand in enumerate(("Ajmal", "Faan")):
            db.add_stub(c, {"key": f"fra:{n}", "source": "fragrantica", "name": "Qasida", "brand": brand})
    assert {m["brand"] for m in service.find("Qasida", "Ajmal")["matches"]} == {"Ajmal"}


