"""App logic: adding perfumes, linking them across sites, and the views the UI asks for."""
import json
import re
import unicodedata
from collections import Counter
from datetime import date
from urllib.parse import quote, urlencode

import fragrantica_parse
from fragnade import db, discovery, fetch
from fragnade import recommend as rec
from fragnade.search import BRANDS, best_cross_match, guess_brand, search, title
from fragnade.similarity import BROWSER_ONLY_VOTES, LEAN, SLOTS, accord_profile, buy_check, coverage, profile, similarity
from fragnade.sources import detect, fra_key, fragrantica_links, parfumo_brand, parfumo_perfume, pmo_key

MAX_BRAND_PAGES = 5  # Parfumo brand pages are in popularity order; stop well before the long tail
SURE, MAYBE = 0.9, 0.75  # cross-site match confidence: link automatically / ask the user


# ---------- adding ----------

PERFUME_PAGE = lambda html: detect(html) in ("fragrantica", "parfumo")  # noqa: E731


def _store(c, html, kind, origin):
    if kind == "fragrantica":
        data = fragrantica_parse.parse(html)
        key = f"fra:{data['id']}"
        if origin == "fetch":  # encrypted in fetched pages: only a browser-saved page or Parfumo may supply these
            for k in BROWSER_ONLY_VOTES:
                data["votes"].pop(k, None)
            old = db.get(c, key)
            if old and old["data"] and old["origin"] == "saved file":  # never lose votes the user saved by hand
                data["votes"].update({k: v for k, v in old["data"]["votes"].items() if k in BROWSER_ONLY_VOTES})
                origin = "saved file"
        db.save_perfume(c, key, "fragrantica", data, origin)
    elif kind == "parfumo":
        data = parfumo_perfume(html)
        key = pmo_key(data["url"])
        db.save_perfume(c, key, "parfumo", data, origin, parfumo=data["ratings"])
    else:
        raise ValueError("That isn't a Fragrantica or Parfumo perfume page.")
    return key


def _shelve(c, key, status):
    if status:
        if status not in ("owned", "wishlist"):
            raise ValueError(f"Unknown status {status!r}")
        db.set_shelf(c, key, status=status)


def _known(c, url):
    """The stored perfume this link points to, also when it's the Parfumo page of a Fragrantica entry."""
    url = fetch.canonical(url)
    key = fra_key(url) or pmo_key(url)
    r = db.get(c, key) if key else None
    if r and r["data"]:
        return key
    r = c.execute("SELECT key FROM perfumes WHERE (parfumo_url=? OR fragrantica_url=?) AND data IS NOT NULL", (url, url)).fetchone()
    return r["key"] if r else None


def add_url(job, url, status=None, refresh=False):
    url = url.strip().split("#")[0]
    kind = fetch.site(url)
    with db.connect() as c:
        key = _known(c, url)
        if key:  # already stored: nothing to fetch
            _shelve(c, key, status)
            existing = db.get(c, key)
            kind = existing["source"]
            # Refresh the primary record and its linked source together, even
            # when the caller supplied the secondary site's URL.
            url = existing["url"]
    if not key or refresh:
        job["step"] = f"Fetching from {kind.title()}…"
        html = fetch.get(url, refresh=refresh, check=PERFUME_PAGE)
        with db.connect() as c:
            key = _store(c, html, detect(html), "fetch")
            _shelve(c, key, status)
    with db.connect() as c:
        parfumo_url = db.get(c, key)["parfumo_url"]
    if kind == "fragrantica":
        try:
            if refresh and parfumo_url:
                _attach_parfumo(job, key, parfumo_url, refresh=True)
            else:
                link_parfumo(job, key)
        except Exception as e:
            job["warning"] = f"Perfume saved. Couldn't read Parfumo: {e}"
    else:
        link_fragrantica(job, key, refresh=refresh)
    return {"key": key}


def import_html(html, status=None):
    """A page the user saved from their browser (the only source of the four encrypted Fragrantica votes)."""
    kind = detect(html)
    with db.connect() as c:
        parsed = fragrantica_parse.parse(html) if kind == "fragrantica" else parfumo_perfume(html) if kind == "parfumo" else None
        existing = _known(c, parsed["url"]) if parsed else None
        if existing and kind == "fragrantica" and db.get(c, existing)["source"] == "parfumo":
            key = existing
            c.execute("UPDATE perfumes SET fragrantica=?, fragrantica_url=? WHERE key=?",
                      (json.dumps(parsed), fetch.canonical(parsed["url"]), key))
        elif existing and kind == "parfumo" and db.get(c, existing)["source"] == "fragrantica":
            key = existing
            c.execute("UPDATE perfumes SET parfumo=?, parfumo_url=?, parfumo_suggest=NULL WHERE key=?",
                      (json.dumps(parsed["ratings"]), fetch.canonical(parsed["url"]), key))
        else:
            key = _store(c, html, kind, "saved file")
        _shelve(c, key, status)
        primary = db.get(c, key)["source"]
    job = fetch.submit("Completing perfume details", lambda j: link_parfumo(j, key) if primary == "fragrantica" else link_fragrantica(j, key))
    return {"key": key, "job": job and job["id"]}


def parfumo_brand_url(brand):
    ascii_ = unicodedata.normalize("NFKD", brand).encode("ascii", "ignore").decode()
    return "https://www.parfumo.com/Perfumes/" + re.sub(r"[^A-Za-z0-9]+", "_", ascii_).strip("_")


def _parfumo_pages(job, brand, wanted):
    """Walk a brand's Parfumo pages until a good match turns up. Every card is remembered."""
    base = parfumo_brand_url(brand)
    url, seen, best = base, [], (None, 0.0)
    for n in range(1, MAX_BRAND_PAGES + 1):
        job["step"] = f"Reading {brand} on Parfumo (page {n})…"
        # shortcut: cached brand pages never refresh, so perfumes released later need a manual refresh
        try:
            page = parfumo_brand(fetch.get(url, check=lambda h: detect(h) == "parfumo-brand"))
        except Exception as e:
            if n == 1:
                raise
            job["warning"] = f"Stopped reading Parfumo at page {n}: {e}"
            break
        seen += page["perfumes"]
        with db.connect() as c:
            for p in page["perfumes"]:
                db.add_stub(c, p, f"{brand} on Parfumo")
        best = wanted(seen)
        if best[1] >= SURE or n >= page["last_page"]:
            break
        url = f"{base}?{urlencode({**page['page_params'], 'current_page': n + 1})}"
    return best


def link_parfumo(job, key):
    """Attach Parfumo's longevity/sillage averages to a Fragrantica perfume."""
    with db.connect() as c:
        r = db.get(c, key)
    if r["parfumo"] or not r["data"]:
        return None
    try:
        match, conf = _parfumo_pages(job, r["brand"], lambda seen: best_cross_match(r["data"], seen))
    except Exception as e:  # Parfumo is extra; never fail the add because of it
        job["warning"] = f"Couldn't check Parfumo: {e}"
        return None
    if conf >= SURE:
        return _attach_parfumo(job, key, match["url"])
    if conf >= MAYBE:
        with db.connect() as c:
            c.execute("UPDATE perfumes SET parfumo_suggest=? WHERE key=?",
                      (json.dumps({"url": match["url"], "name": match["name"], "confidence": conf}), key))
    return None


def _attach_parfumo(job, key, url, refresh=False):
    job["step"] = "Reading Parfumo ratings…"
    ratings = parfumo_perfume(fetch.get(url, refresh=refresh, check=PERFUME_PAGE))["ratings"]
    with db.connect() as c:
        c.execute("UPDATE perfumes SET parfumo=?, parfumo_url=?, parfumo_suggest=NULL WHERE key=?",
                  (json.dumps(ratings), url, key))
    return ratings


def _fragrantica_pages(job, brand):
    with db.connect() as c:
        records = [db.row(r) for r in c.execute("SELECT * FROM perfumes WHERE brand=? AND data IS NOT NULL", (brand,))]
    known = next((r["data"].get("brand_url") for r in records if r["source"] == "fragrantica" and r["data"].get("brand_url")), None)
    url = known or f"https://www.fragrantica.com/designers/{quote(brand.replace(' ', '-'))}.html"
    job["step"] = f"Reading {brand} on Fragrantica…"
    links = fragrantica_links(fetch.get(url, check=lambda h: detect(h) in ("fragrantica-designer", "fragrantica")))
    with db.connect() as c:
        for link in links:
            db.add_stub(c, link, f"{brand} on Fragrantica")
    return links


def _attach_fragrantica(job, key, url, refresh=False):
    job["step"] = "Reading Fragrantica notes and accords…"
    data = fragrantica_parse.parse(fetch.get(url, refresh=refresh, check=lambda h: detect(h) == "fragrantica"))
    for vote in BROWSER_ONLY_VOTES:
        data["votes"].pop(vote, None)
    with db.connect() as c:
        r = db.get(c, key)
        # Imported browser votes remain authoritative after an automatic refresh.
        old = r.get("fragrantica") or {}
        data["votes"].update({k: v for k, v in old.get("votes", {}).items() if k in BROWSER_ONLY_VOTES})
        c.execute("UPDATE perfumes SET fragrantica=?, fragrantica_url=?, fragrantica_suggest=NULL WHERE key=?",
                  (json.dumps(data), fetch.canonical(url), key))
        for link in (data.get("people_also_like") or []) + (data.get("same_collection") or []):
            if link.get("id"):
                db.add_stub(c, {**link, "key": f"fra:{link['id']}", "source": "fragrantica"}, f"Linked from {data['name']}")


def link_fragrantica(job, key, refresh=False):
    """Enrich a Parfumo entry without changing its shelf key or wear history."""
    with db.connect() as c:
        r = db.get(c, key)
    if r["fragrantica"] and not refresh:
        return
    try:
        if r["fragrantica_url"]:
            return _attach_fragrantica(job, key, r["fragrantica_url"], refresh=refresh)
        match, confidence = best_cross_match(r["data"], _fragrantica_pages(job, r["brand"]))
        if confidence >= SURE:
            _attach_fragrantica(job, key, match["url"])
        elif confidence >= MAYBE:
            with db.connect() as c:
                c.execute("UPDATE perfumes SET fragrantica_suggest=? WHERE key=?",
                          (json.dumps({"url": match["url"], "name": match["name"], "confidence": confidence}), key))
    except Exception as e:
        job["warning"] = f"Perfume saved. Couldn't check Fragrantica: {e}"


def answer_fragrantica(job, key, accept):
    with db.connect() as c:
        r = db.get(c, key)
        suggestion = r["fragrantica_suggest"]
        if not accept or not suggestion:
            c.execute("UPDATE perfumes SET fragrantica_suggest=NULL WHERE key=?", (key,))
            return
    _attach_fragrantica(job, key, suggestion["url"])


def answer_parfumo(job, key, accept):
    with db.connect() as c:
        r = db.get(c, key)
        if not accept or not r["parfumo_suggest"]:
            c.execute("UPDATE perfumes SET parfumo_suggest=NULL WHERE key=?", (key,))
            return None
    return _attach_parfumo(job, key, r["parfumo_suggest"]["url"])


# ---------- finding by name ----------

def _catalog(c):
    rows = [dict(r) for r in c.execute(
        "SELECT p.key, p.source, p.url, p.name, p.brand, p.data IS NOT NULL AS fetched, s.status "
        "FROM perfumes p LEFT JOIN shelf s ON s.key = p.key")]
    # A linked source may also exist as a discovery stub; show the real entry once.
    aliases = {url: r["key"] for r in c.execute("SELECT key, parfumo_url, fragrantica_url FROM perfumes WHERE data IS NOT NULL")
               for url in (r["parfumo_url"], r["fragrantica_url"]) if url}
    return [r for r in rows if r["url"] not in aliases or aliases[r["url"]] == r["key"]]


def find(query, brand_filter="", discovered_keys=()):
    with db.connect() as c:
        rows = _catalog(c)
    brands = sorted({r["brand"] for r in rows if r["brand"]} | set(BRANDS))
    brand, remainder = guess_brand(query, brands)
    if brand_filter.strip():
        rows = [r for r in rows if title(r["brand"] or "") == title(brand_filter)]
    matches = search(query, rows, limit=20)
    if discovered_keys:
        # A web search can resolve an alternate spelling or script that our
        # name matcher cannot. Keep those discovered links available to choose.
        discovered = search(query, [r for r in rows if r["key"] in discovered_keys], limit=20, floor=0)
        combined = {r["key"]: r for r in matches + discovered}
        matches = sorted(combined.values(), key=lambda r: -r["match"])[:20]
    if not brand:
        sure = [m for m in matches if m["match"] >= SURE]
        houses = {m["brand"] for m in sure}
        if len(houses) == 1:
            brand, remainder = houses.pop(), query
    return {"matches": matches, "brand": brand or "", "brand_known": bool(brand),
            "lookup_ready": bool(brand and len(remainder) >= 2)}


def find_online(job, query, brand="", refresh=False):
    """Discover links globally; fall back to brand pages when search isn't available."""
    brand = brand.strip()
    warnings = []
    if discovery.enabled():
        job["step"] = "Finding perfume pages on Fragrantica and Parfumo…"
        try:
            links = discovery.lookup(query, brand, refresh)
            with db.connect() as c:
                for link in links:
                    db.add_stub(c, link, "Online search")
            return {**find(query, brand, {link["key"] for link in links}), "warnings": [], "discovery_used": True}
        except RuntimeError as e:
            warnings.append(str(e))
    elif not brand:
        warnings.append("Connect Tavily in Search settings, enter a brand, or paste a perfume link.")
    if not brand:
        return {**find(query), "warnings": warnings}
    try:
        _fragrantica_pages(job, brand)
    except Exception as e:
        warnings.append(f"Fragrantica: {e}")
    try:
        _parfumo_pages(job, brand, lambda seen: (None, max((m["match"] for m in search(query, seen, limit=1)), default=0)))
    except Exception as e:
        warnings.append(f"Parfumo: {e}")
    return {**find(query, brand), "warnings": warnings}


# ---------- reading ----------

def _record(r):
    data = dict(r["data"] or {})
    if r.get("fragrantica"):
        # Fragrantica has the fuller note pyramid and season votes. Retain the
        # original source URL and Parfumo averages, and use its data as fallback.
        data.update({k: v for k, v in r["fragrantica"].items() if v and k not in ("url", "name", "brand", "ratings")})
    return {"key": r["key"], "source": r["source"], "data": data if r["data"] else None, "parfumo": r["parfumo"], "name": r["name"], "brand": r["brand"]}


def _profiles(c, where, args=()):
    rows = map(db.row, c.execute(
        f"SELECT p.*, s.status, s.rating FROM perfumes p LEFT JOIN shelf s ON s.key=p.key WHERE p.data IS NOT NULL AND {where}", args))
    return [(r, profile(_record(r))) for r in rows]


def _owned(c):
    return _profiles(c, "s.status='owned'")


def _days_since(c):
    out = {}
    for r in c.execute("SELECT key, MAX(worn_on) AS last FROM wears GROUP BY key"):
        out[r["key"]] = (date.today() - date.fromisoformat(r["last"])).days
    return out


def _card(r, p, extra=None):
    d = _record(r)["data"] or {}
    top = sorted(p["accords"].items(), key=lambda kv: -kv[1])[:5] if p else []
    return {
        "key": r["key"], "name": r["name"], "brand": r["brand"], "url": r["url"], "source": r["source"],
        "image": d.get("image"), "year": d.get("year"), "family": d.get("family"), "gender": d.get("gender"),
        "accords": [{"name": k, "strength": round(v, 3), "group": rec.group_of(k)} for k, v in top],
        "longevity": p and p["longevity"], "sillage": p and p["sillage"],
        "leans": [s for s in SLOTS if p and p["wear"].get(s, 0) >= LEAN],
        "origin": r.get("origin"), "status": r.get("status"), "rating": r.get("rating"),
        "parfumo_suggest": r.get("parfumo_suggest"), "has_parfumo": bool(r.get("parfumo")),
        "fragrantica_suggest": r.get("fragrantica_suggest"),
        "has_fragrantica": r["source"] == "fragrantica" or bool(r.get("fragrantica")),
        **(extra or {}),
    }


def shelf(status="owned"):
    with db.connect() as c:
        rows = [db.row(x) for x in c.execute(
            "SELECT p.*, s.status, s.rating, s.bottle_ml, s.fill_pct, s.price, s.currency, s.purchased_on, s.tags, s.note, s.added_at,"
            " (SELECT MAX(worn_on) FROM wears w WHERE w.key=p.key) AS last_worn,"
            " (SELECT COUNT(*) FROM wears w WHERE w.key=p.key) AS wear_count "
            "FROM shelf s JOIN perfumes p ON p.key=s.key WHERE s.status=? ORDER BY s.added_at DESC", (status,))]
    return [_card(r, profile(_record(r)) if r["data"] else None, {k: r[k] for k in (
        "bottle_ml", "fill_pct", "price", "currency", "purchased_on", "tags", "note", "added_at", "last_worn", "wear_count")})
        for r in rows]


def detail(key):
    with db.connect() as c:
        r = db.row(c.execute("SELECT p.*, s.* FROM perfumes p LEFT JOIN shelf s ON s.key=p.key WHERE p.key=?", (key,)).fetchone())
        if r is None:
            raise KeyError(key)
        r["key"] = key  # the LEFT JOIN may null it out for perfumes not on the shelf
        owned = _owned(c)
        wears = [dict(w) for w in c.execute("SELECT * FROM wears WHERE key=? ORDER BY worn_on DESC LIMIT 30", (key,))]
    p = profile(_record(r)) if r["data"] else None
    close = []
    if p:
        close = sorted(({"key": o["key"], "name": o["name"], "brand": o["brand"], **similarity(p, o)} for _, o in owned if o["key"] != key),
                       key=lambda m: -m["score"])[:5]
        for m in close:
            del m["parts_by_name"]
    return {**_card(r, p), "data": _record(r)["data"], "parfumo": r["parfumo"], "parfumo_url": r["parfumo_url"],
            "fragrantica_url": r["fragrantica_url"],
            "shelf": {k: r.get(k) for k in db.SHELF_FIELDS} if r.get("status") else None,
            "wears": wears, "closest": close, "fetched_at": r["fetched_at"], "found_via": r["found_via"],
            "accord_list": [{"name": k, "value": round(v, 3), "group": rec.group_of(k)} for k, v in (p["accords"] if p else {}).items()],
            "wear": p["wear"] if p else {}}


def check(key):
    with db.connect() as c:
        r = db.row(c.execute(
            "SELECT p.*, s.status, s.rating FROM perfumes p LEFT JOIN shelf s ON s.key=p.key WHERE p.key=?", (key,)
        ).fetchone())
        if not r or not r["data"]:
            raise KeyError(key)
        owned = _owned(c)
    cand = profile(_record(r))
    same = next((p for o, p in owned if o["key"] == key or
                 fetch.canonical(r["url"] or "") in (o["parfumo_url"], o["fragrantica_url"])), None)
    return {**buy_check(cand, [p for _, p in owned], same), "candidate": _card(r, cand)}


def recommendations(mode="like", seed=None):
    with db.connect() as c:
        owned = _owned(c)
        known = {p["key"]: p for r, p in _profiles(c, "(s.status IS NULL OR s.status='wishlist')")}
        status = {r["key"]: r["status"] for r in c.execute("SELECT key, status FROM shelf")}
        images = {r["key"]: (json.loads(r["data"]).get("image") if r["data"] else None)
                  for r in c.execute("SELECT key, data FROM perfumes")}
    picks = rec.recommend([p for _, p in owned], {r["key"]: r["rating"] for r, _ in owned if r["rating"]}, known, mode, seed)
    return [{**x, "status": status.get(x["key"]), "image": images.get(x["key"])} for x in picks[:40]]


def insights():
    with db.connect() as c:
        owned = _owned(c)
        shelf_rows = [dict(r) for r in c.execute("SELECT * FROM shelf")]
        wear_counts = Counter({r["key"]: r["n"] for r in c.execute("SELECT key, COUNT(*) AS n FROM wears GROUP BY key")})
        others = _profiles(c, "s.status='wishlist'")
    profiles = [p for _, p in owned]
    owned_names = {p["key"]: p["name"] for p in profiles}
    wear_counts = Counter({k: n for k, n in wear_counts.items() if k in owned_names})
    cov = coverage(profiles)
    notes = Counter()
    for p in profiles:
        notes.update(p["note_labels"][n] for n in p["notes"])
    nodes = [(p, "owned") for p in profiles] + [(p, "wishlist") for _, p in others]
    nodes = nodes[:80]
    links = []
    for i, (a, _) in enumerate(nodes):
        for b, _ in nodes[i + 1:]:
            s = similarity(a, b)["score"]
            if s >= 30:
                links.append({"source": a["key"], "target": b["key"], "score": s})
    owned_rows = [r for r in shelf_rows if r["status"] == "owned"]
    return {
        "count": len(owned_rows),
        "wishlist": sum(r["status"] == "wishlist" for r in shelf_rows),
        "brands": len({p["brand"] for p in profiles}),
        "total_ml": sum(r["bottle_ml"] or 0 for r in owned_rows),
        "total_spent": sum(r["price"] or 0 for r in owned_rows),
        "accords": [{"name": k, "value": round(v, 3), "group": rec.group_of(k)} for k, v in list(accord_profile(profiles).items())[:14]],
        "coverage": [{"slot": s, "share": round(cov[s], 3), "count": sum(p["wear"].get(s, 0) >= LEAN for p in profiles)} for s in SLOTS],
        "families": [{"name": k, "count": v} for k, v in Counter(p["family"] or "Unknown" for p in profiles).most_common()],
        "notes": [{"name": k, "count": v} for k, v in notes.most_common(15) if v > 1] or
                 [{"name": k, "count": v} for k, v in notes.most_common(10)],
        "most_worn": [{"key": k, "name": owned_names[k], "count": n} for k, n in wear_counts.most_common(5)],
        "map": {"nodes": [{"key": p["key"], "name": p["name"], "brand": p["brand"], "kind": kind,
                           "group": max(rec.groups(p).items(), key=lambda kv: kv[1])[0] if p["accords"] else "other"}
                          for p, kind in nodes], "links": links},
    }


def wear_today(season=None, time=None, temp=None, occasion=None, lat=None):
    s, t = rec.today(lat)
    with db.connect() as c:
        owned = _owned(c)
        days = _days_since(c)
    picks = rec.wear_today([p for _, p in owned], days, season or s, time or t, temp, occasion,
                           {r["key"]: r["rating"] for r, _ in owned})
    images = {r["key"]: r["data"].get("image") for r, _ in owned}
    return {"season": season or s, "time": time or t, "picks": [{**p, "image": images.get(p["key"])} for p in picks]}


def layering():
    with db.connect() as c:
        owned = _owned(c)
    return rec.layering([p for _, p in owned])


def log_wear(key, worn_on=None, occasion=None, note=None):
    day = date.fromisoformat(worn_on) if worn_on else date.today()  # raises ValueError on a bad date
    if day > date.today():
        raise ValueError("A wear can't be logged for a future date.")
    worn_on = day.isoformat()
    with db.connect() as c:
        if not db.get(c, key):
            raise KeyError(key)
        cur = c.execute("INSERT INTO wears(key, worn_on, occasion, note) VALUES(?,?,?,?)", (key, worn_on, occasion, note))
        return {"id": cur.lastrowid}


def wears(limit=60):
    with db.connect() as c:
        return [dict(r) for r in c.execute(
            "SELECT w.*, p.name, p.brand FROM wears w JOIN perfumes p ON p.key=w.key ORDER BY worn_on DESC, id DESC LIMIT ?", (limit,))]
