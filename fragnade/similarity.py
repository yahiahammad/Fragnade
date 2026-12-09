"""Perfume profiles, explainable similarity, and the buy-check verdict.

A profile is a source-independent summary of one stored perfume record. Every score keeps
the facts behind it so the UI can say *why* two perfumes are close.
"""
import math
import re
import unicodedata

SEASONS = ("winter", "spring", "summer", "fall")
TIMES = ("day", "night")
SLOTS = SEASONS + TIMES
LAYER_WEIGHT = {"top": 1, "middle": 2, "base": 3}  # base notes shape the overall character most
WEIGHTS = {"accords": 35, "notes": 30, "wear": 20, "family": 5, "perfumer": 5, "line": 5}
CLOSE = 75  # at or above: "close match" (redundant)
DISTINCT = 60  # every owned perfume below this: candidate may fill a gap
LEAN = 0.7  # a wear slot at or above this (relative to the perfume's best slot) is one it leans to
# Fragrantica vote-card categories mapped onto 0..1
LONGEVITY_SCALE = {"very weak": 0, "weak": 0.25, "moderate": 0.5, "long lasting": 0.75, "eternal": 1}
SILLAGE_SCALE = {"intimate": 0, "moderate": 1 / 3, "strong": 2 / 3, "enormous": 1}
# These four vote cards are encrypted in fetched pages and only trustworthy from a browser-saved page.
BROWSER_ONLY_VOTES = ("longevity", "sillage", "gender", "price value")


# Accord -> character group, for layering and the weather/occasion fit. Exact names first,
# then substring keywords. Order matters: "fresh spicy" is fresh, "warm spicy" is warm.
GROUP_WORDS = {
    "fresh": ["citrus", "fresh spicy", "green", "aromatic", "herbal", "lavender", "mint", "fresh", "metallic", "fougere"],
    "aquatic": ["aquatic", "marine", "ozonic", "salty", "sea", "water"],
    "warm": ["vanilla", "amber", "sweet", "warm spicy", "soft spicy", "spicy", "balsamic", "tobacco", "honey", "caramel", "cacao",
             "chocolate", "coffee", "oud", "leather", "smoky", "rum", "whiskey", "cinnamon", "gourmand", "resin", "incense",
             "almond", "nutty", "coconut", "oriental"],
    "woody": ["woody", "earthy", "mossy", "patchouli", "vetiver", "cedar", "sandalwood", "chypre"],
    "floral": ["floral", "rose", "iris", "violet", "tuberose", "jasmine", "lily", "fruity", "tropical", "cherry", "berry", "apple"],
    "musky": ["musky", "powdery", "animal", "soapy", "aldehydic", "clean", "lactonic", "creamy", "synthetic"],
}
def group_of(accord):
    for g, words in GROUP_WORDS.items():
        if accord in words:
            return g
    return next((g for g, words in GROUP_WORDS.items() if any(w in accord for w in words)), "other")


def groups(p):
    """Share of the perfume's accord strength in each character group (sums to 1)."""
    out = {}
    for a, s in p["accords"].items():
        out[group_of(a)] = out.get(group_of(a), 0) + s
    total = sum(out.values()) or 1
    return {g: v / total for g, v in out.items()}


def to_number(text):
    """Vote counts as Fragrantica shows them: '13.5k' -> 13500, '1.6K' -> 1600, '423' -> 423."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([kKmM]?)", re.sub(r"[,\s]", "", str(text or "")))
    if not m:
        return 0
    return round(float(m.group(1)) * {"": 1, "k": 1e3, "m": 1e6}[m.group(2).lower()])


def norm(text):
    """Lowercase, accents stripped, single spaces: 'Crème Brûlée' -> 'creme brulee'."""
    t = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", t.lower())).strip()


def _scale_votes(counts, scale):
    """Weighted mean of vote categories on a 0..1 scale, or None without votes."""
    pairs = [(scale[k], to_number(v)) for k, v in (counts or {}).items() if k in scale]
    total = sum(n for _, n in pairs)
    return sum(x * n for x, n in pairs) / total if total else None


def profile(record):
    """record: {key, source, data (parser output), parfumo (Parfumo ratings) optional, ...}."""
    d = record.get("data") or {}
    votes = d.get("votes") or {}
    notes, labels = {}, {}
    for layer, names in (d.get("notes") or {}).items():
        w = next((v for k, v in LAYER_WEIGHT.items() if layer.startswith(k)), 2)  # flat lists count as middle
        for n in names:
            key = norm(n)
            if key and w > notes.get(key, 0):
                notes[key], labels[key] = w, n

    when = {k: to_number(v) for k, v in (votes.get("when to wear") or {}).items()}
    wear = {}
    for group in (SEASONS, TIMES):  # scaled within each group, like the site's own bars
        top = max((when.get(s, 0) for s in group), default=0)
        if top:
            wear.update({s: when.get(s, 0) / top for s in group})

    pm = record.get("parfumo") or {}
    longevity = _scale_votes(votes.get("longevity"), LONGEVITY_SCALE)
    sillage = _scale_votes(votes.get("sillage"), SILLAGE_SCALE)
    if longevity is None and pm.get("longevity"):
        longevity = pm["longevity"]["score"] / 10
    if sillage is None and pm.get("sillage"):
        sillage = pm["sillage"]["score"] / 10

    accords = {norm(a["name"]): (a.get("strength_pct") or 0) / 100 for a in d.get("accords") or []}
    return {
        "key": record["key"],
        "id": d.get("id"),
        "name": d.get("name") or record.get("name"),
        "brand": d.get("brand") or record.get("brand"),
        "family": d.get("family"),
        "accords": {k: v for k, v in accords.items() if k},
        "notes": notes,
        "note_labels": labels,
        "wear": wear,
        "longevity": longevity,
        "sillage": sillage,
        "perfumers": {p["name"] for p in d.get("perfumers") or [] if p.get("name")},
        "line": {p["id"] for p in d.get("same_collection") or [] if p.get("id")},
        "also_like": [_link(p) for p in d.get("people_also_like") or [] if p.get("id")],
        "line_links": [_link(p) for p in d.get("same_collection") or [] if p.get("id")],
    }


def _link(p):
    return {"key": f"fra:{p['id']}", "name": p.get("name"), "brand": p.get("brand"), "url": p.get("url")}


def _join(items, word="and"):
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + f" {word} " + items[-1]


def _cosine(x, y):
    dot = sum(v * y.get(k, 0) for k, v in x.items())
    nx, ny = math.sqrt(sum(v * v for v in x.values())), math.sqrt(sum(v * v for v in y.values()))
    return dot / (nx * ny) if nx and ny else 0.0


def _accords(a, b):
    if not a["accords"] or not b["accords"]:
        return None
    # Mostly exact accords, partly their character groups: the two sites name accords differently
    # ("spicy" vs "fresh spicy"), and two perfumes can share a character without sharing a word.
    score = 0.75 * _cosine(a["accords"], b["accords"]) + 0.25 * _cosine(groups(a), groups(b))
    shared = sorted((k for k in a["accords"] if min(a["accords"][k], b["accords"].get(k, 0)) >= 0.5),
                    key=lambda k: -min(a["accords"][k], b["accords"][k]))[:3]
    if shared:
        why = f"Both lead with {_join(shared)}."
    else:
        lead = lambda p: max(p["accords"], key=p["accords"].get)
        why = f"Different leads: {lead(a)} vs {lead(b)}."
    return score, why


def _note_match(n, others):
    """Same note, or one is a variety of the other ('calabrian bergamot' ~ 'bergamot')."""
    if n in others:
        return n
    return next((o for o in others if n.endswith(" " + o) or o.endswith(" " + n)), None)


def _notes(a, b):
    if not a["notes"] or not b["notes"]:
        return None
    inter = 0.0
    shared, used = [], set()
    for n, wa in sorted(a["notes"].items(), key=lambda kv: -kv[1]):
        m = _note_match(n, {k for k in b["notes"] if k not in used})
        if m:
            used.add(m)
            inter += min(wa, b["notes"][m])
            shared.append(a["note_labels"][n])
    why = f"Shares {_join(shared[:4])}." if shared else "No notes in common."
    # Dice, not Jaccard: a long note list shouldn't swamp the notes two perfumes share.
    return 2 * inter / (sum(a["notes"].values()) + sum(b["notes"].values())), why


def _wear(a, b):
    slots = [1 - abs(a["wear"][s] - b["wear"][s]) for s in SLOTS if s in a["wear"] and s in b["wear"]]
    power = [1 - abs(a[k] - b[k]) for k in ("longevity", "sillage") if a[k] is not None and b[k] is not None]
    dims = slots + power
    if not dims:
        return None
    if slots:
        both = [s for s in SLOTS if a["wear"].get(s, 0) >= 0.8 and b["wear"].get(s, 0) >= 0.8]
        if all(s in both for s in SEASONS):
            both = ["all seasons"] + [s for s in TIMES if s in both]
        why = f"Both lean {_join(both)}." if both else "Worn in different seasons or times of day."
    else:  # only Parfumo-style data: no season votes, just longevity and sillage
        why = "Similar longevity and sillage." if min(power) >= 0.85 else "Different longevity and sillage."
    return sum(dims) / len(dims), why


def _family(a, b):
    if not a["family"] or not b["family"]:
        return None
    wa, wb = set(norm(a["family"]).split()), set(norm(b["family"]).split())
    shared = [w for w in norm(a["family"]).split() if w in wb]
    if wa == wb:
        return 1.0, f"Both {a['family']}."
    if shared:  # 'Aromatic Fougere' vs 'Oriental Fougere' share the fougere base
        return len(shared) / len(wa | wb), f"Both {' '.join(shared)} ({a['family']} vs {b['family']})."
    return 0.0, f"{a['family']} vs {b['family']}."


def _perfumer(a, b):
    if not a["perfumers"] or not b["perfumers"]:
        return None
    shared = sorted(a["perfumers"] & b["perfumers"])
    return float(bool(shared)), f"Both by {_join(shared)}." if shared else "Different perfumers."


def _line(a, b):
    if a["key"] != b["key"] and (not a["line"] or not b["line"]):
        return None  # one side has no line data (e.g. a Parfumo page): unknown, not "different"
    same = a["key"] == b["key"] or (a["id"] is not None and a["id"] in b["line"]) or (b["id"] is not None and b["id"] in a["line"])
    return float(same), "Same line." if same else "Different lines."


PARTS = {"accords": _accords, "notes": _notes, "wear": _wear, "family": _family, "perfumer": _perfumer, "line": _line}


def similarity(a, b):
    """0-100 score with a per-part breakdown. Parts that can't be compared are dropped and the
    remaining weights re-normalized, so missing data never reads as 'different'."""
    parts, missing = [], []
    for name, fn in PARTS.items():
        r = fn(a, b)
        if r is None:
            missing.append(name)
        else:
            parts.append({"name": name, "score": round(r[0], 4), "weight": WEIGHTS[name], "why": r[1]})
    total = sum(p["weight"] for p in parts)
    score = round(100 * sum(p["score"] * p["weight"] for p in parts) / total) if total else 0
    # Reasons that explain the score, biggest contribution first; zero-score filler is skipped.
    reasons = [p["why"] for p in sorted(parts, key=lambda p: -p["score"] * p["weight"])
               if p["score"] > 0 or p["name"] in ("accords", "wear")]
    return {"score": score, "parts": parts, "parts_by_name": {p["name"]: p for p in parts},
            "reasons": reasons, "missing": missing}


def coverage(owned):
    """Share of owned perfumes that lean to each wear slot (0..1)."""
    rated = [p for p in owned if p["wear"]]
    return {s: (sum(p["wear"].get(s, 0) >= LEAN for p in rated) / len(rated) if rated else 0) for s in SLOTS}


def accord_profile(owned):
    """Mean accord strength across the collection (0..1), strongest first."""
    totals = {}
    for p in owned:
        for k, v in p["accords"].items():
            totals[k] = totals.get(k, 0) + v
    n = len(owned) or 1
    return dict(sorted(((k, v / n) for k, v in totals.items()), key=lambda kv: -kv[1]))


def gaps(candidate, owned):
    """What the candidate brings that the collection barely has."""
    cov, prof = coverage(owned), accord_profile(owned)
    return {
        "slots": [s for s in SLOTS if candidate["wear"].get(s, 0) >= LEAN and cov[s] < 0.34],
        "accords": [k for k, v in candidate["accords"].items() if v >= 0.5 and prof.get(k, 0) < 0.2],
    }


def buy_check(candidate, owned, same_as=None):
    """same_as: the owned perfume this candidate *is* (the same perfume listed on another site)."""
    owned = [p for p in owned if p["key"] != candidate["key"]]
    matches = sorted(
        ({"key": p["key"], "name": p["name"], "brand": p["brand"], **similarity(candidate, p)} for p in owned),
        key=lambda m: -m["score"],
    )
    for m in matches:
        del m["parts_by_name"]
    adds = gaps(candidate, owned)
    close = [m for m in matches if m["score"] >= CLOSE]
    if same_as:
        elsewhere = ", listed on another site" if same_as["key"] != candidate["key"] else ""
        verdict, headline = "redundant", f"You already own this one: it's your {same_as['name']}{elsewhere}."
    elif not owned:
        verdict, headline = "fills a gap", "Your first perfume here: everything it brings is new."
    elif close:
        verdict = "redundant"
        headline = f"You already own {len(close)} close match{'es' if len(close) > 1 else ''}: {_join([m['name'] for m in close])}."
    elif matches[0]["score"] < DISTINCT and adds["slots"]:
        verdict, headline = "fills a gap", f"Nothing you own leans {_join(adds['slots'], 'or')}."
    else:
        verdict = "adds variety"
        headline = f"Different enough from what you own; the closest is {matches[0]['name']} at {matches[0]['score']}%."
    return {"verdict": verdict, "headline": headline, "matches": matches, "adds": adds}
