"""Recommendations from the related-perfume graph, layering pairs, and what to wear today."""
from datetime import date

from fragnade.similarity import CLOSE, GROUP_WORDS, LEAN, _join, gaps, group_of, groups, similarity  # noqa: F401  (re-exported)

_PAIRS = {("fresh", "warm"): 1.0, ("aquatic", "warm"): .8, ("fresh", "woody"): .8, ("aquatic", "woody"): .8, ("fresh", "musky"): .6,
          ("aquatic", "musky"): .7, ("fresh", "floral"): .6, ("aquatic", "floral"): .5, ("fresh", "aquatic"): .4,
          ("warm", "woody"): .7, ("warm", "floral"): .7, ("warm", "musky"): .6, ("woody", "floral"): .8, ("woody", "musky"): .7,
          ("floral", "musky"): .8}
VERBS = {"fresh": "lifts", "aquatic": "cools", "woody": "grounds", "musky": "softens", "floral": "adds a floral heart to",
         "warm": "warms up"}


def compat(g, h):
    return 0.2 if g == h else _PAIRS.get((g, h), _PAIRS.get((h, g), 0.4))


def rating_weight(rating):
    return (rating / 3) if rating else 1.0  # 1..5 stars; unrated counts as a neutral 3


def _names(names, cap=3):
    names = list(dict.fromkeys(names))
    return _join(names) if len(names) <= cap else f"{', '.join(names[:cap])} and {len(names) - cap} more"


def recommend(owned, ratings, known, mode="like", seed=None):
    """owned: profiles of owned perfumes; ratings: {key: 1..5}; known: {key: profile} for fetched
    non-owned perfumes. mode 'like' favours similar picks, 'different' favours gap-fillers.
    seed: only follow links out of that one owned perfume ("more like this one")."""
    owned_keys = {p["key"] for p in owned}
    cands = {}
    for o in owned:
        if seed and o["key"] != seed:
            continue
        w = rating_weight(ratings.get(o["key"]))
        n = len(o["also_like"])
        for i, link in enumerate(o["also_like"]):
            if link["key"] not in owned_keys:
                c = cands.setdefault(link["key"], {**link, "graph": 0.0, "liked_by": [], "line_of": []})
                c["graph"] += w * (1 - 0.5 * i / n)  # earlier in the list = stronger signal
                c["liked_by"].append(o["name"])
        for link in o["line_links"]:
            if link["key"] not in owned_keys:
                c = cands.setdefault(link["key"], {**link, "graph": 0.0, "liked_by": [], "line_of": []})
                c["graph"] += w * 0.6
                c["line_of"].append(o["name"])
    if not cands:
        return []
    top = max(c["graph"] for c in cands.values())
    compare_to = [p for p in owned if not seed or p["key"] == seed]
    out = []
    for key, c in cands.items():
        g = c["graph"] / top
        reasons = []
        if c["liked_by"]:
            reasons.append(f"People who like {_names(c['liked_by'])} also like it.")
        if c["line_of"]:
            reasons.append(f"Same line as {_names(c['line_of'])}.")
        best, adds = None, None
        if key in known:
            sims = sorted(((similarity(known[key], p)["score"], p) for p in compare_to), key=lambda t: -t[0])
            best = {"key": sims[0][1]["key"], "name": sims[0][1]["name"], "score": sims[0][0]} if sims else None
            adds = gaps(known[key], owned)
            if best:
                reasons.append(f"{best['score']}% like your {best['name']}.")
            if adds["slots"] or adds["accords"]:
                reasons.append(f"Adds {_join((adds['slots'] + adds['accords'])[:4])}.")
        sim = best["score"] / 100 if best else None
        n_adds = min(len(adds["slots"]) + len(adds["accords"]) / 2, 2) if adds else 0
        if mode == "different":
            score = 50 * g + (30 * (1 - sim) + 10 * n_adds if sim is not None else 15)
        else:
            score = 60 * g + (40 * sim + 5 * min(len(adds["slots"]), 2) if sim is not None else 20)
        out.append({"key": key, "name": c["name"], "brand": c["brand"], "url": c["url"], "score": round(score),
                    "reasons": reasons, "fetched": key in known, "best_match": best, "adds": adds})
    return sorted(out, key=lambda r: (-r["score"], r["name"] or ""))


def _lead(p, group):
    accs = [a for a in sorted(p["accords"], key=lambda a: -p["accords"][a]) if group_of(a) == group][:2]
    return _join(accs) if accs else group


def layering(owned, limit=8):
    """Pairs whose accord characters complement each other; near-duplicates are skipped."""
    pairs = []
    for i, a in enumerate(owned):
        for b in owned[i + 1:]:
            ga, gb = groups(a), groups(b)
            if not ga or not gb:
                continue
            sim = similarity(a, b)["score"]
            if sim >= CLOSE:
                continue
            comp = sum(x * y * compat(g, h) for g, x in ga.items() for h, y in gb.items())
            score = comp * (1 - sim / 200)
            # Explain with each perfume's dominant group.
            da, db = max(ga, key=ga.get), max(gb, key=gb.get)
            if da == db:
                continue
            lifter, base = (a, b) if da in ("fresh", "aquatic", "floral") else (b, a)
            dl, dbase = (da, db) if lifter is a else (db, da)
            why = f"{lifter['name']}'s {_lead(lifter, dl)} {VERBS.get(dl, 'balances')} {base['name']}'s {_lead(base, dbase)}."
            heavier = base if (base["sillage"] or 0.5) >= (lifter["sillage"] or 0.5) else lifter
            lighter = lifter if heavier is base else base
            pairs.append({"a": _brief(a), "b": _brief(b), "score": round(100 * score), "similarity": sim, "why": why,
                          "tip": f"Spray {heavier['name']} first, then a lighter touch of {lighter['name']} on top."})
    return sorted(pairs, key=lambda p: -p["score"])[:limit]


def _brief(p):
    return {"key": p["key"], "name": p["name"], "brand": p["brand"]}


def season_for(d, lat):
    s = ("winter", "winter", "spring", "spring", "spring", "summer", "summer", "summer", "fall", "fall", "fall", "winter")[d.month - 1]
    if lat is not None and lat < 0:
        s = {"winter": "summer", "summer": "winter", "spring": "fall", "fall": "spring"}[s]
    return s


OCCASIONS = {  # group -> bonus weight
    "office": {"fresh": .8, "aquatic": .6, "musky": .3, "warm": -.3},
    "date": {"warm": .8, "floral": .3, "musky": .3},
    "evening": {"warm": .7, "woody": .4},
    "sport": {"fresh": .9, "aquatic": .9, "warm": -.5},
    "casual": {},
}


def wear_today(owned, days_since, season, time, temp=None, occasion=None, ratings=None):
    """Rank owned perfumes for right now. days_since: {key: days since last worn}."""
    out = []
    for p in owned:
        g, reasons = groups(p), []
        fit = (0.6 * p["wear"].get(season, 0) + 0.4 * p["wear"].get(time, 0)) if p["wear"] else 0.5
        score = 0.5 * fit
        slots = [s for s in (season, time) if p["wear"].get(s, 0) >= LEAN]
        if slots:
            reasons.append(f"Leans {_join(slots)}.")
        if temp is not None and (temp >= 25 or temp <= 10):
            hot = temp >= 25
            delta = 0.3 * (g.get("fresh", 0) + g.get("aquatic", 0) - g.get("warm", 0)) * (1 if hot else -1)
            score += delta
            if delta > 0.05:
                reasons.append(f"{temp:g}°C: {'fresh accords suit the heat' if hot else 'warm accords for the cold'}.")
        for grp, w in OCCASIONS.get(occasion or "", {}).items():
            score += w * g.get(grp, 0)
        if occasion and occasion != "casual" and sum(w * g.get(grp, 0) for grp, w in OCCASIONS[occasion].items()) > 0.25:
            reasons.append(f"Fits {'a ' if occasion == 'date' else 'the '}{occasion}.")
        if occasion == "office" and (p["sillage"] or 0) > 0.6:
            score -= 0.2
            reasons.append("Loud for an office: go light.")
        days = days_since.get(p["key"])
        if days is not None and days <= 2:
            score -= (0.5, 0.3, 0.15)[days]
            reasons.append("Worn today: give it a rest." if days == 0 else f"Worn {days} day{'s' if days > 1 else ''} ago.")
        rating = (ratings or {}).get(p["key"])
        if rating:
            score += (rating - 3) * 0.05
        out.append({**_brief(p), "score": round(100 * score), "reasons": reasons})
    return sorted(out, key=lambda r: -r["score"])


def today(lat=None):
    """Season and time of day for 'now'."""
    from datetime import datetime

    now = datetime.now()
    return season_for(date.today(), lat), ("day" if 6 <= now.hour < 18 else "night")
