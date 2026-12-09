"""Save a Fragrantica perfume page with its vote cards rendered.

Usage: python fetch_page.py <perfume url> <output.html>
The longevity/sillage/gender/price value cards only render once scrolled into view,
so this scrolls through the page and waits for them before saving.
The app imports fetch() and uses scroll() only: it never waits for the encrypted vote cards.
"""
import sys


def scroll(page):
    # Capped at 60 steps (~36,000px): the page keeps growing as lazy sections load.
    page.evaluate(
        "async () => { for (let i = 0, y = 0; i < 60 && y < document.body.scrollHeight; i++, y += 600) {"
        " window.scrollTo(0, y); await new Promise(r => setTimeout(r, 150)); } }"
    )


def scroll_and_wait(page):
    scroll(page)
    page.wait_for_selector("span:text-is('LONGEVITY')", timeout=20000)


def fetch(url, page_action=scroll):
    from scrapling.fetchers import StealthyFetcher

    # disable_resources skips images/fonts/media; without it ads stop the page from ever finishing loading.
    p = StealthyFetcher.fetch(url, timeout=60000, disable_resources=True, page_action=page_action)
    if p.status != 200:
        raise RuntimeError(f"HTTP {p.status} for {url}")
    return p.html_content


if __name__ == "__main__":
    url, out = sys.argv[1], sys.argv[2]
    html = fetch(url, page_action=scroll_and_wait)
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    print(200, "->", out)
