import os
import tempfile
from pathlib import Path

import pytest

os.environ["FRAGNADE_DATA"] = tempfile.mkdtemp(prefix="fragnade-test-")  # before the app module creates its database

from fragnade import fetch  # noqa: E402

FIX = Path(__file__).parent.parent / "fixtures"
PAGES = {
    "https://www.fragrantica.com/perfume/Dior/Sauvage-31861.html": "sauvage.html",
    "https://www.fragrantica.com/perfume/Dior/Sauvage-Eau-de-Parfum-48100.html": "sauvage-edp-browser.html",
    "https://www.fragrantica.com/designers/Dior.html": "sauvage.html",  # any page with perfume links will do
    "https://www.parfumo.com/Perfumes/Dior": "parfumo-brand-dior.html",
    "https://www.parfumo.com/Perfumes/Dior/Sauvage_Eau_de_Parfum": "parfumo-sauvage-edp.html",
    "https://www.parfumo.com/Perfumes/Dior/J_Adore": "parfumo-jadore.html",
}


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    """The saved third-party pages in fixtures/ aren't in the public repository: a failure caused by their absence is a skip."""
    report = yield
    if report.failed and not FIX.exists() and "fixtures" in report.longreprtext:
        report.outcome, report.longrepr = "skipped", (str(item.path), item.location[1], "needs the saved pages in fixtures/")
    return report


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    """No network in tests: fetchers serve fixtures, jobs run inline, each test gets a fresh database."""
    calls = []

    def fake(url):
        calls.append(url)
        if url not in PAGES:
            raise RuntimeError(f"HTTP 404 for {url}")
        if not FIX.exists():
            pytest.skip("needs the saved pages in fixtures/")  # BaseException: the app's error handling can't swallow it
        return (FIX / PAGES[url]).read_text(encoding="utf-8")

    monkeypatch.setenv("FRAGNADE_DATA", str(tmp_path))
    monkeypatch.setenv("BRAVE_SEARCH_API_KEY", "")
    monkeypatch.setenv("TAVILY_API_KEY", "")
    monkeypatch.setattr(fetch, "FETCHERS", {"fragrantica": fake, "parfumo": fake})
    monkeypatch.setattr(fetch, "SYNC", True)
    monkeypatch.setattr(fetch, "DELAY", 0)
    from fragnade import db, discovery
    db.init()
    discovery.set_api_key("")  # Existing source tests stay offline; discovery tests explicitly opt in.
    return calls
