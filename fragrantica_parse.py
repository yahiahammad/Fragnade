"""Extract perfume data from a saved Fragrantica perfume page.

Usage: python fragrantica_parse.py page.html   -> prints JSON
Only parses HTML you already have; it does not fetch anything.
Skips reviews, news, forum and community sections on purpose.
"""
import json
import re
import sys

from scrapling.parser import Selector

SITE = "https://www.fragrantica.com"
# A vote row: <div><div><span>label</span></div><div><span>count</span></div>...</div>
VOTE_ROW = ".//div[div[1][count(*)=1]/span and div[2][count(*)=1]/span and count(div)>=2]"


def _clean(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _width(style):
    m = re.search(r"width:\s*([\d.]+)%", style or "")
    return float(m.group(1)) if m else None


def _id(url):
    m = re.search(r"-(\d+)\.html$", url or "")
    return int(m.group(1)) if m else None


def _meta(s, prop):
    return s.css(f"meta[property='{prop}']::attr(content)").getall()


def _link(a):
    url = a.attrib["href"]
    url = url if url.startswith("http") else SITE + url
    lines = [_clean(p.get_all_text()) for p in a.css("p")]
    if len(lines) == 2:  # perfume cards: <p>brand</p><p>name</p>
        return {"name": lines[1], "brand": lines[0], "url": url, "id": _id(url)}
    return {"name": _clean(a.get_all_text()) or _clean(a.css("img::attr(alt)").get()), "url": url, "id": _id(url)}


def _section_links(s, heading, selector="a[href*='/perfume/']"):
    """Links in the block under an <h3> that starts with `heading`, e.g. 'Collections'."""
    h = s.xpath(f"//h3[starts-with(normalize-space(), '{heading}')]")
    if not h:
        return []
    box = h[0].parent
    while box is not None and not box.css(selector):
        box = box.parent
    return [_link(a) for a in box.css(selector)] if box is not None else []


def parse(html):
    s = Selector(html)
    url = s.css("link[rel=canonical]::attr(href)").get()
    h1 = s.css("h1[itemprop=name]")[0]
    brand = _clean(s.css("[itemprop=brand] [itemprop=name]::text").get())
    name = _clean(" ".join(h1.xpath("./text()").getall()))
    if brand and name.endswith(" " + brand):  # the heading reads "<name> <brand>"
        name = name[: -len(brand) - 1]

    og_title = _clean((_meta(s, "og:title") or [""])[0])  # e.g. "Sauvage Dior cologne - a fragrance for men 2015"
    year = re.search(r"\b(1[6-9]\d\d|20\d\d)$", og_title)
    rating = s.css("[itemprop=ratingValue]::text").get()
    count = s.css("[itemprop=ratingCount]")
    accords_box = s.xpath("//h6[normalize-space()='main accords']/..")
    # Generated summary: "<name> by <brand> is a Aromatic Fougere fragrance for men. ..."
    summary_p = s.css("#perfume-description-content > p")
    summary = _clean(summary_p[0].get_all_text()) if summary_p else ""
    family = re.search(r"\bis an? (.+?) fragrance for\b", summary)

    notes = {}
    for h4 in s.xpath("//h4[contains(normalize-space(), 'Notes')]"):
        box = h4.parent.next
        if box is not None:
            notes[_clean(h4.get_all_text()).lower()] = [
                _clean(t) for t in box.css("a[href*='/notes/'] span::text").getall()
            ]

    # Vote cards ("Rating", "When To Wear"): label span, then a bar and a count like "13.5k".
    votes = {}
    for label in s.css(".tw-rating-card-label"):
        card = label
        while card is not None and "tw-rating-card" not in (card.attrib.get("class") or "").split():
            card = card.parent
        if card is None:
            continue
        rows = {}
        for item in card.xpath(".//span[following-sibling::div[1][.//div[contains(@style, 'width')]]]"):
            rows[_clean(item.text)] = _clean(item.next.css("span::text").get())
        if rows:
            votes[_clean(label.text).lower()] = rows

    # Longevity/sillage/gender/price value only exist after the page's own script renders them,
    # so they are present in a browser-saved page ("Webpage, Complete"), not in the raw HTML.
    for title in ("LONGEVITY", "SILLAGE", "GENDER", "PRICE VALUE"):
        hdr = s.xpath(f"//span[normalize-space()='{title}']")
        box = hdr[0].parent if hdr else None
        while box is not None and not box.xpath(VOTE_ROW):
            box = box.parent
        if box is not None:
            votes[title.lower()] = {
                _clean(r.xpath("./div[1]/span//text()").get()): _clean(r.xpath("./div[2]/span//text()").get())
                for r in box.xpath(VOTE_ROW)
            }

    return {
        "id": _id(url),
        "url": url,
        "name": name,
        "brand": brand,
        "brand_url": s.css("[itemprop=brand] a::attr(href)").get(),
        "gender": _clean(h1.css("span::text").get()),
        "year": int(year.group(1)) if year else None,
        "image": next((i for i in _meta(s, "og:image") if "/mdimg/perfume/o." in i), None),
        "description": "\n\n".join(
            _clean(p.get_all_text()) for p in s.css(".fragrantica-blockquote p") if _clean(p.get_all_text())
        ),
        "family": family.group(1) if family else None,
        "review_count": s.xpath("//span[starts-with(normalize-space(), 'Reviews (')]/span/text()").get(),
        "rating": float(rating) if rating else None,
        "rating_count": int(count[0].attrib["content"]) if count else None,
        "accords": [
            {"name": _clean(span.text), "strength_pct": _width(span.parent.attrib.get("style"))}
            for span in (accords_box[0].css("span.truncate") if accords_box else [])
        ],
        "notes": notes,
        "perfumers": [_link(a) for a in s.css("a[href*='/noses/']") if a.attrib["href"].endswith(".html")],
        "votes": votes,
        "same_collection": _section_links(s, "Collections"),
        "people_also_like": _section_links(s, "People who like this also like"),
    }


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        print(json.dumps(parse(f.read()), ensure_ascii=False, indent=2))
