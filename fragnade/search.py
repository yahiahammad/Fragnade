"""Name matching: typed queries against known perfumes, and the same perfume across sites."""
import re
import unicodedata
from difflib import SequenceMatcher

from fragnade.similarity import norm

# Longest phrases first so "eau de parfum" wins over "parfum".
CONCENTRATIONS = [("extrait de parfum", "extrait"), ("eau de parfum", "edp"), ("eau de toilette", "edt"),
                  ("eau de cologne", "edc"), ("cologne", "edc"), ("parfum", "parfum")]

# Brand hints for a new, empty collection. Learned brands are included by the service.
BRANDS = ("Acqua di Parma", "Amouage", "Armani", "Azzaro", "BDK Parfums", "Burberry", "Bvlgari",
          "By Kilian", "Byredo", "Calvin Klein", "Carolina Herrera", "Chanel", "Chloe", "Creed", "Dior",
          "Diptyque", "Dolce & Gabbana", "Dunhill", "Elie Saab", "Frederic Malle", "Givenchy", "Gucci",
          "Guerlain", "Hermes", "Hugo Boss", "Initio", "Jean Paul Gaultier", "Jo Malone London",
          "Juliette Has A Gun", "Lalique", "Lattafa", "Le Labo", "Louis Vuitton", "Maison Francis Kurkdjian",
          "Maison Margiela", "Mancera", "Memo Paris", "Montale", "Montblanc", "Mugler", "Narciso Rodriguez",
          "Nishane", "Parfums de Marly", "Penhaligon's", "Prada", "Rasasi", "Roja Dove", "Swiss Arabian",
          "Tom Ford", "Valentino", "Versace", "Viktor & Rolf", "Xerjoff", "Yves Saint Laurent")


ALIASES = {"ysl": "yves saint laurent", "mfk": "maison francis kurkdjian",
           "pdm": "parfums de marly", "jpg": "jean paul gaultier",
           "d g": "dolce gabbana", "dolce and gabbana": "dolce gabbana"}


def title(text):
    """Normalized title with concentrations abbreviated: 'Sauvage Eau de Parfum' -> 'sauvage edp'."""
    # Keep Arabic and other scripts; ASCII-only normalization erased those queries.
    t = unicodedata.normalize("NFKD", str(text or "")).casefold()
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"['’ʼ]", "", t)
    t = re.sub(r"[^\w\s]|_", " ", t)
    t = f" {' '.join(t.split())} "
    for alias, full in ALIASES.items():
        t = t.replace(f" {alias} ", f" {full} ")
    for long, short in CONCENTRATIONS:
        t = t.replace(f" {long} ", f" {short} ")
    return re.sub(r"\s+", " ", t).strip()


def title_score(query, name, brand):
    """0..1: how well a typed query matches a perfume. The brand is optional in the query."""
    q, n, b = title(query), title(name), title(brand or "")
    if not q or not n:
        return 0.0
    with_brand = f"{b} {n}".strip()
    if q in (n, with_brand, f"{n} {b}".strip()):
        return 1.0
    best = max(SequenceMatcher(None, q, candidate).ratio()
               for candidate in (with_brand, n, f"{n} {b}".strip()))
    # Match each query word once, irrespective of order. Exact words win over
    # prefixes and minor misspellings, so 'oud wood' doesn't lose to a long title.
    words, available = q.split(), with_brand.split()
    qualities = []
    for word in sorted(words, key=len, reverse=True):
        choices = []
        for i, candidate in enumerate(available):
            score = 1.0 if word == candidate else 0.94 if len(word) >= 2 and candidate.startswith(word) else (
                SequenceMatcher(None, word, candidate).ratio() if min(len(word), len(candidate)) >= 4 else 0)
            choices.append((score, i))
        score, i = max(choices, default=(0, 0))
        if score < 0.72:
            break
        qualities.append(score)
        available.pop(i)
    if len(qualities) == len(words):
        extra = min(len(available), 8)
        if min(qualities) == 1:
            best = max(best, 0.97 - extra * 0.008)
        elif min(qualities) >= 0.94:
            best = max(best, 0.92 - extra * 0.004)
        else:
            best = max(best, 0.80 + sum(qualities) / len(qualities) * 0.08 - extra * 0.003)
    mine, theirs = concentration(query), concentration(name)
    if mine and theirs and mine != theirs:
        best = min(best, 0.7)
    elif mine and not theirs:
        best = min(best, 0.88)
    return round(best, 4)


def guess_brand(query, brands):
    """The longest known brand the query starts with, and the rest of the query."""
    q = title(query)
    for b in sorted(brands, key=lambda b: -len(title(b))):
        nb = title(b)
        if nb and (q == nb or q.startswith(nb + " ") or q.endswith(" " + nb)):
            return b, (q[len(nb):] if q.startswith(nb) else q[:-len(nb)]).strip()
    return None, query.strip()


def search(query, rows, limit=8, floor=0.55):
    """rows: dicts with name, brand. Best matches first."""
    scored = [(title_score(query, r["name"], r["brand"]), r) for r in rows if r.get("name")]
    scored = [(s, r) for s, r in scored if s >= floor]
    return [{**r, "match": s} for s, r in sorted(scored, key=lambda t: -t[0])[:limit]]


CONC_TOKENS = {short for _, short in CONCENTRATIONS}


def concentration(name):
    return next((w for w in title(name).split() if w in CONC_TOKENS), None)


def best_cross_match(record, candidates):
    """The same perfume on another site: (candidate, confidence 0..1). Same brand required.
    Different concentrations are different perfumes; an unstated one is never certain."""
    brand = norm(record.get("brand"))
    best, conf = None, 0.0
    mine = concentration(record["name"])
    for c in candidates:
        if norm(c.get("brand")) != brand:
            continue
        theirs = concentration(c["name"])
        a, b = title(record["name"]), title(c["name"])
        if bool(mine) != bool(theirs):  # compare the names alone; the unknown concentration caps confidence below
            a, b = (" ".join(w for w in x.split() if w not in CONC_TOKENS) for x in (a, b))
        s = SequenceMatcher(None, a, b).ratio()
        if record.get("year") and c.get("year"):
            s = s * 0.85 if abs(record["year"] - c["year"]) > 1 else min(1.0, s + 0.05)
        if mine and theirs and mine != theirs:
            s = min(s, 0.7)
        elif bool(mine) != bool(theirs):
            s = min(s, 0.89)
        if s > conf:
            best, conf = c, s
    return best, round(conf, 4)
