"""Find perfume links through Tavily's documented search API, without fetching pages.

The credential stays on the server. Only validated perfume links are remembered;
page details continue through the existing importer after the user selects a result.
"""
import hashlib
import html
import json
import os
import re
import time
from datetime import datetime, timezone
from urllib.parse import unquote, urlparse

import httpx

from fragnade import db, fetch
from fragnade.sources import FRA_PERFUME, fra_key, pmo_key

ENDPOINT = "https://api.tavily.com/search"
CACHE_SECONDS = 24 * 60 * 60
MONTHLY_REQUEST_LIMIT = 900  # Leave room within the account's 1,000 free basic-search credits.


def _settings_path():
    return db.data_dir() / "search-settings.json"


def _settings():
    path = _settings_path()
    if path.exists():
        try:
            settings = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(settings, dict):
                return settings
        except (OSError, ValueError, AttributeError):
            pass
        return {"discovery_enabled": False}
    return {}


def api_key():
    settings = _settings()
    if "tavily_api_key" in settings:
        return str(settings["tavily_api_key"] or "").strip()
    return os.environ.get("TAVILY_API_KEY", "").strip()


def enabled():
    return _settings().get("discovery_enabled", True) is True


def set_api_key(value, keyless=False):
    value = value.strip()
    if len(value) > 512 or any(ord(c) < 33 or ord(c) > 126 for c in value):
        raise ValueError("Enter a valid Tavily API key without spaces.")
    path = _settings_path()
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"tavily_api_key": value, "discovery_enabled": bool(value) or keyless}), encoding="utf-8")
    temporary.chmod(0o600)
    temporary.replace(path)


def _month():
    return datetime.now(timezone.utc).strftime("%Y-%m")


def usage():
    with db.connect() as c:
        row = c.execute("SELECT requests FROM discovery_usage WHERE month=?", (_month(),)).fetchone()
    used = row["requests"] if row else 0
    return {"used": used, "limit": MONTHLY_REQUEST_LIMIT}


def _reserve_request():
    # Persist before contacting Tavily: timeouts may still consume a credit.
    # The transaction also protects the cap across simultaneous app instances.
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        month = _month()
        c.execute("INSERT INTO discovery_usage(month, requests) VALUES(?,0) ON CONFLICT DO NOTHING", (month,))
        used = c.execute("SELECT requests FROM discovery_usage WHERE month=?", (month,)).fetchone()["requests"]
        if used >= MONTHLY_REQUEST_LIMIT:
            raise RuntimeError(f"Fragnade's monthly limit of {MONTHLY_REQUEST_LIMIT} online searches has been reached. Cached results and direct perfume links still work.")
        c.execute("UPDATE discovery_usage SET requests=requests+1 WHERE month=?", (month,))


def perfume_link(result):
    """Untrusted search hit -> a perfume stub, or None for brands/forums/other hosts."""
    if not isinstance(result, dict) or not isinstance(result.get("url"), str):
        return None
    try:
        source = fetch.site(result["url"])
        url = fetch.canonical(result["url"])
        parsed = urlparse(url)
        url = parsed._replace(query="", fragment="").geturl()
        if source == "fragrantica":
            match = FRA_PERFUME.fullmatch(parsed.path)
            if not match:
                return None
            key = fra_key(url)
            brand = unquote(match[1]).replace("-", " ")
            name = unquote(match[2]).replace("-", " ")
        else:
            key = pmo_key(url)
            if not key:
                return None
            brand, name = (unquote(p).replace("_", " ").replace("-", " ") for p in parsed.path.split("/")[2:])
    except (ValueError, TypeError):
        return None
    label = html.unescape(re.sub(r"<[^>]*>", "", str(result.get("title") or ""))).strip()
    if source == "parfumo":
        match = re.match(r"^(.+?)\s+by\s+(.+?)(?:\s*[»|]|$)", label, re.I)
        if match:
            name, brand = match[1].strip(), match[2].strip()
    elif label:
        heading = re.split(r"\s+(?:perfume|cologne)\b", label, maxsplit=1, flags=re.I)[0]
        match = re.match(r"^(.+?)\s+" + re.escape(brand) + r"$", heading, re.I)
        if match:
            name = match[1]
    return {"key": key, "source": source, "url": url, "name": name, "brand": brand}


def lookup(query, brand="", refresh=False):
    """One search request for both sites. Successful discoveries are cached for a day."""
    key = api_key()
    if not enabled():
        raise RuntimeError("Enable Tavily in Search settings to search by fragrance name without a brand.")
    term = " ".join(query.split())
    if brand and brand.casefold() not in term.casefold():
        term += " " + brand.strip()
    digest = hashlib.sha256(term.casefold().encode()).hexdigest()
    path = db.data_dir() / "cache" / f"search-tavily-{digest}.json"
    try:
        cached = json.loads(path.read_text(encoding="utf-8"))
        if not refresh and isinstance(cached["links"], list) and time.time() - cached["created_at"] < CACHE_SECONDS:
            return cached["links"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    headers = {"Accept": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    else:
        headers["X-Tavily-Access-Mode"] = "keyless"
    _reserve_request()
    try:
        response = httpx.post(
            ENDPOINT,
            json={"query": f"{term} perfume", "search_depth": "basic", "auto_parameters": False,
                  "max_results": 20, "topic": "general",
                  "include_domains": ["fragrantica.com", "parfumo.com"], "include_domains_mode": "restrict",
                  "exclude_domains": ["beta.fragrantica.com"],
                  "include_answer": False, "include_raw_content": False, "include_images": False},
            headers=headers,
            timeout=15,
        )
    except httpx.HTTPError:
        raise RuntimeError("Online search could not connect. Try again shortly.") from None
    except ImportError:
        raise RuntimeError("Online search could not initialize its proxy. If you use a SOCKS proxy, install httpx[socks].") from None
    if response.status_code in (401, 403):
        if key:
            raise RuntimeError("Tavily rejected the API key. Check it in Search settings.")
        raise RuntimeError("Tavily's keyless search is unavailable. Try later or add your free-account API key in Search settings.")
    if response.status_code in (402, 432, 433):
        raise RuntimeError("Tavily's search allowance is exhausted. Cached results and direct links still work; wait for the free allowance to reset.")
    if response.status_code == 429:
        raise RuntimeError("Tavily's request limit was reached. Wait a moment and try again.")
    if response.status_code in (400, 422):
        raise RuntimeError("Tavily could not process this search. Try a shorter fragrance name.")
    if response.status_code != 200:
        raise RuntimeError("Online search is temporarily unavailable. Try again shortly.")
    try:
        payload = response.json()
        hits = payload["results"]
        if not isinstance(hits, list):
            raise ValueError()
    except (ValueError, KeyError, TypeError):
        raise RuntimeError("Online search returned an unreadable response. Try again shortly.") from None
    links = {}
    for hit in hits:
        link = perfume_link(hit)
        if link:
            links.setdefault(link["key"], link)
    found = list(links.values())
    # Empty results expire too; Search again explicitly bypasses this cache.
    try:
        path.write_text(json.dumps({"created_at": time.time(), "links": found}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass  # A full or unwritable cache must not discard a successful search.
    return found
