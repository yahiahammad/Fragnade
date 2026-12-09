"""Polite, cached fetching and the single background job queue.

Every page is cached on disk and never fetched twice unless the user asks for a refresh.
Requests to the same host are at least DELAY seconds apart. Fetches run one at a time.
"""
import hashlib
import itertools
import os
import queue
import threading
import time
import traceback
from urllib.parse import urlparse

from fragnade.db import data_dir, now

DELAY = 3.0
UA = "Fragnade/0.1 (personal collection app)"


def fragrantica_enabled():
    value = os.environ.get("FRAGNADE_NO_FRAGRANTICA_FETCH", "").strip().lower()
    return value in ("", "0", "false", "no", "off")


def set_fragrantica_enabled(enabled):
    if enabled:
        os.environ.pop("FRAGNADE_NO_FRAGRANTICA_FETCH", None)
    else:
        os.environ["FRAGNADE_NO_FRAGRANTICA_FETCH"] = "1"


def _fragrantica(url):
    if not fragrantica_enabled():
        raise RuntimeError("Fragrantica fetching is switched off. Enable Fragrantica below the search box, or restart without --no-fragrantica-fetch.")
    import fetch_page  # the user's own browser fetch, used by automatic lookups and selected perfumes

    return fetch_page.fetch(url)


def _parfumo(url):
    from scrapling.fetchers import Fetcher

    page = Fetcher.get(url, impersonate=None, stealthy_headers=False, headers={"User-Agent": UA})
    if page.status != 200:
        raise RuntimeError(f"HTTP {page.status} for {url}")
    return page.html_content


FETCHERS = {"fragrantica": _fragrantica, "parfumo": _parfumo}
_last = {}
_lock = threading.Lock()


HOSTS = {"www.fragrantica.com": "fragrantica", "fragrantica.com": "fragrantica",
         "www.parfumo.com": "parfumo", "parfumo.com": "parfumo"}
# Only perfume and brand pages, ever. Parfumo's robots.txt also rules out search, API, action and member pages.
PATHS = {"fragrantica": ("/perfume/", "/designers/"), "parfumo": ("/Perfumes/",)}


def site(url):
    """'fragrantica' or 'parfumo' for an https link to a perfume or brand page on exactly those sites."""
    u = urlparse(str(url).strip())
    name = HOSTS.get(u.hostname or "")
    if u.scheme != "https" or u.username or u.password or u.port or not name or not u.path.startswith(PATHS[name]):
        raise ValueError(f"Only https links to perfume or brand pages on fragrantica.com or parfumo.com work here, not {url!r}")
    return name


def canonical(url):
    """One spelling per page, so the cache never holds the same page twice."""
    u = urlparse(str(url).strip())
    return u._replace(netloc="www." + u.hostname.removeprefix("www."), fragment="").geturl()


def cache_path(url):
    return data_dir() / "cache" / (hashlib.sha1(canonical(url).encode()).hexdigest() + ".html")


def get(url, refresh=False, check=None):
    """Page HTML from the cache, or fetched politely and cached. check(html) -> bool guards the cache:
    a page that isn't what was expected (a challenge, a moved page) is never stored."""
    name = site(url)
    url = canonical(url)
    path = cache_path(url)
    if path.exists() and not refresh:
        html = path.read_text(encoding="utf-8")
        if not check or check(html):
            return html
    with _lock:
        wait = DELAY - (time.monotonic() - _last.get(name, -1e9))
        if wait > 0:
            time.sleep(wait)
        try:
            html = FETCHERS[name](url)
        finally:
            _last[name] = time.monotonic()
    if check and not check(html):
        raise ValueError(f"{url} isn't a perfume page or brand page (it may have moved), so it wasn't saved. Check the link.")
    path.write_text(html, encoding="utf-8")
    return html


# ---- jobs: one worker thread, so fetches are naturally sequential ----

JOBS = {}
_ids = itertools.count(1)
_queue = queue.Queue()
SYNC = False  # tests run jobs inline


def _run(job, fn, args):
    job["state"] = "running"
    try:
        job["result"] = fn(job, *args)
        job["state"] = "done"
    except Exception as e:  # surfaced to the UI, never swallowed
        job["state"], job["error"] = "error", str(e) or e.__class__.__name__
        traceback.print_exc()
    job["finished_at"] = now()


def _worker():
    while True:
        job, fn, args = _queue.get()
        _run(job, fn, args)


def submit(label, fn, *args):
    """fn(job, *args); it may update job['step'] to show progress."""
    job = {"id": next(_ids), "label": label, "state": "queued", "step": None, "result": None, "error": None, "created_at": now()}
    JOBS[job["id"]] = job
    if SYNC:
        _run(job, fn, args)
    else:
        _queue.put((job, fn, args))
    return job


threading.Thread(target=_worker, daemon=True, name="fragnade-fetch").start()
