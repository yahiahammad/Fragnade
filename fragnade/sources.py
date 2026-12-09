"""Page recognition and the extra Parfumo/Fragrantica readers the app needs on top of the
original extractors (fragrantica_parse.parse, parfumo_parse.parse)."""
import re
from urllib.parse import parse_qs, urljoin, urlparse

from scrapling.parser import Selector

import parfumo_parse
from fragrantica_parse import SITE as FRA_SITE

FRA_PERFUME = re.compile(r"/perfume/([^/]+)/([^/]+)-(\d+)\.html$")
PMO_PERFUME = re.compile(r"^https://www\.parfumo\.com/Perfumes/([^/?#]+)/([^/?#]+)$")
PMO_BRAND = re.compile(r"^https://www\.parfumo\.com/Perfumes/([^/?#]+)/?(\?.*)?$")


def _clean(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def detect(html):
    """'fragrantica' | 'parfumo' | 'parfumo-brand' | 'fragrantica-designer' | None, from the page's canonical URL."""
    s = Selector(html)
    url = s.css("link[rel=canonical]::attr(href)").get() or s.css("meta[property='og:url']::attr(content)").get() or ""
    if "fragrantica." in url:
        return "fragrantica" if FRA_PERFUME.search(url) else ("fragrantica-designer" if "/designers/" in url else None)
    if "parfumo." in url:
        if PMO_PERFUME.match(url.split("?")[0]):
            return "parfumo"
        if PMO_BRAND.match(url):
            return "parfumo-brand"
    return None


def fra_key(url):
    m = FRA_PERFUME.search(url or "")
    return f"fra:{m.group(3)}" if m else None


def pmo_key(url):
    m = PMO_PERFUME.match((url or "").split("?")[0])
    return f"pmo:{m.group(1)}/{m.group(2)}" if m else None


def parfumo_perfume(html):
    """A Parfumo perfume page in the same shape as fragrantica_parse.parse (the parts Parfumo has)."""
    s = Selector(html)
    if not s.css("h1[itemprop=name]"):
        raise ValueError("That isn't a Parfumo perfume page.")
    h1 = s.css("h1[itemprop=name]")[0]
    conc = _clean(h1.css(".p_con::text").get())
    name = _clean(" ".join(h1.xpath("./text()").getall()))
    year = h1.css("a[href*='/Release_Years/']::text").get()
    desc = _clean(s.css("[itemprop=description]")[0].get_all_text()) if s.css("[itemprop=description]") else ""
    gender = re.search(r"\bfor (women and men|men and women|men|women)\b", desc)
    notes = {}
    layer_names = {"nb_t": "top notes", "nb_m": "middle notes", "nb_b": "base notes", "nb_n": "notes"}
    for cls, layer in layer_names.items():
        for block in s.css(f".notes_list .{cls}"):
            notes.setdefault(layer, []).extend(
                _clean(t) for t in block.css(".clickable_note_img .nowrap::text").getall() if _clean(t)
            )
    accords = [_clean(t).lower() for t in s.css(".s-circle-container .text-xs::text").getall() if _clean(t)]
    url = s.css("link[rel=canonical]::attr(href)").get()
    return {
        "id": None,
        "url": url,
        "name": f"{name} {conc}".strip(),
        "brand": _clean(h1.css("[itemprop=brand] [itemprop=name]::text").get()),
        "year": int(year) if year and year.isdigit() else None,
        "gender": f"for {gender.group(1)}" if gender else None,
        "image": s.css("meta[property='og:image']::attr(content)").get(),
        "description": desc,
        "family": None,
        # Parfumo shows accords as ranked names without strengths: strength is approximated from the rank.
        "accords": [{"name": a, "strength_pct": max(100 - 15 * i, 25)} for i, a in enumerate(accords)],
        "notes": notes,
        "perfumers": [],
        "votes": {},
        "same_collection": [],
        "people_also_like": [],
        "ratings": parfumo_parse.parse(html),
    }


def parfumo_brand(html):
    """Perfume cards on a Parfumo brand page, plus the last page number."""
    s = Selector(html)
    perfumes = {}
    for card in s.css(".col"):
        a = card.css(".name > a")
        if not a:
            continue
        url = a[0].attrib["href"]
        alt = _clean(card.css(".image img::attr(alt)").get())  # "J'adore (Eau de Parfum) by Dior"
        m = re.match(r"^(.*?)(?: \(([^()]+)\))? by (.+)$", alt)
        if not m or url in perfumes:
            continue
        year = re.search(r"\d{4}", card.css(".release_year a::text").get() or "")
        perfumes[url] = {"key": pmo_key(url), "name": _clean(f"{m.group(1)} {m.group(2) or ''}"), "brand": m.group(3),
                         "url": url, "year": int(year.group()) if year else None, "source": "parfumo"}
    pages = [int(n) for n in re.findall(r"current_page=(\d+)", html)]
    # The site's own paging parameters (sort order, brand id), kept only as plain query values.
    link = urlparse(urljoin("https://www.parfumo.com", s.css("a[href*='current_page=']::attr(href)").get() or ""))
    params = {k: v[0] for k, v in parse_qs(link.query).items() if k != "current_page"} if link.hostname == "www.parfumo.com" else {}
    return {"perfumes": list(perfumes.values()), "last_page": max(pages, default=1), "page_params": params}


def fragrantica_links(html):
    """Every perfume link on any Fragrantica page (designer pages, perfume pages)."""
    s = Selector(html)
    out = {}
    for a in s.css("a[href*='/perfume/']"):
        href = a.attrib["href"]
        url = href if href.startswith("http") else FRA_SITE + href
        m = FRA_PERFUME.search(url)
        if not m or f"fra:{m.group(3)}" in out:
            continue
        brand = m.group(1).replace("-", " ")
        lines = [_clean(p.get_all_text()) for p in a.css("p")]
        text = lines[1] if len(lines) == 2 else _clean(a.get_all_text()) or _clean(a.css("img::attr(alt)").get())
        if lines and len(lines) == 2:
            brand = lines[0]
        name = text if text and len(text) < 120 else m.group(2).replace("-", " ")
        out[f"fra:{m.group(3)}"] = {"key": f"fra:{m.group(3)}", "name": name, "brand": brand, "url": url, "source": "fragrantica"}
    return list(out.values())
