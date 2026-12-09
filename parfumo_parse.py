"""Extract the ratings block (scent, longevity, sillage, bottle, value for money) from a Parfumo perfume page.

Usage:
  python parfumo_parse.py page.html                                         -> parse a saved page
  python parfumo_parse.py https://www.parfumo.com/Perfumes/Dior/Sauvage_Eau_de_Parfum  -> fetch and parse
Prints JSON like {"longevity": {"score": 8.0, "ratings": 3261}, ...}. Scores are out of 10.
"""
import json
import re
import sys

from scrapling.parser import Selector


def parse(html):
    ratings = {}
    for item in Selector(html).css(".rating-bars .rating-item"):
        label = item.css(".rating-top > span:first-child::text").get()
        score = item.css(".rating-score::text").get()
        count = re.sub(r"\D", "", item.css(".rating-count::text").get() or "")  # "3,261 Ratings" -> "3261"
        if label and score:
            ratings[label.strip().lower()] = {"score": float(score), "ratings": int(count) if count else None}
    return ratings


def fetch(url):
    from scrapling.fetchers import Fetcher

    # Parfumo serves plain requests, so no stealth: honest headers, no browser impersonation.
    page = Fetcher.get(url, impersonate=None, stealthy_headers=False, headers={"User-Agent": "Fragnade/0.1"})
    if page.status != 200:
        raise SystemExit(f"HTTP {page.status} for {url}")
    return page.html_content


if __name__ == "__main__":
    src = sys.argv[1]
    if src.startswith("http"):
        html = fetch(src)
    else:
        with open(src, encoding="utf-8") as f:
            html = f.read()
    print(json.dumps(parse(html), indent=2))
