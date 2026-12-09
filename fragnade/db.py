"""SQLite storage. One short-lived connection per operation keeps the worker thread and
request threads out of each other's way."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def data_dir():
    d = Path(os.environ.get("FRAGNADE_DATA") or ROOT / "data")
    (d / "cache").mkdir(parents=True, exist_ok=True)
    return d


SCHEMA = """
CREATE TABLE IF NOT EXISTS perfumes(
  key TEXT PRIMARY KEY,          -- fra:<id> or pmo:<Brand>/<slug>
  source TEXT NOT NULL,          -- fragrantica | parfumo
  url TEXT, name TEXT, brand TEXT,
  data TEXT,                     -- parser output as JSON; NULL = only seen as a link so far
  origin TEXT,                   -- fetch | saved file
  parfumo_url TEXT, parfumo TEXT,-- Parfumo ratings for a Fragrantica perfume
  parfumo_suggest TEXT,          -- uncertain Parfumo match waiting for the user's yes/no
  fragrantica_url TEXT, fragrantica TEXT, fragrantica_suggest TEXT,
  found_via TEXT, fetched_at TEXT
);
CREATE TABLE IF NOT EXISTS shelf(
  key TEXT PRIMARY KEY REFERENCES perfumes(key),
  status TEXT NOT NULL CHECK(status IN ('owned', 'wishlist')),
  rating REAL, bottle_ml REAL, fill_pct REAL, price REAL, currency TEXT,
  purchased_on TEXT, tags TEXT NOT NULL DEFAULT '[]', note TEXT, added_at TEXT
);
CREATE TABLE IF NOT EXISTS wears(
  id INTEGER PRIMARY KEY, key TEXT NOT NULL REFERENCES perfumes(key),
  worn_on TEXT NOT NULL, occasion TEXT, note TEXT
);
CREATE TABLE IF NOT EXISTS discovery_usage(
  month TEXT PRIMARY KEY, requests INTEGER NOT NULL DEFAULT 0
);
"""
SHELF_FIELDS = ("status", "rating", "bottle_ml", "fill_pct", "price", "currency", "purchased_on", "tags", "note")


@contextmanager
def connect():
    conn = sqlite3.connect(data_dir() / "fragnade.db", timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init():
    with connect() as c:
        c.executescript(SCHEMA)
        # Additive migration: existing shelves and wear history keep their original keys.
        columns = {r["name"] for r in c.execute("PRAGMA table_info(perfumes)")}
        for column in ("fragrantica_url", "fragrantica", "fragrantica_suggest"):
            if column not in columns:
                c.execute(f"ALTER TABLE perfumes ADD COLUMN {column} TEXT")


def now():
    return datetime.now().isoformat(timespec="seconds")


def row(r):
    """sqlite Row -> dict with JSON columns decoded."""
    if r is None:
        return None
    d = dict(r)
    for k in ("data", "parfumo", "parfumo_suggest", "fragrantica", "fragrantica_suggest", "tags"):
        if d.get(k):
            d[k] = json.loads(d[k])
    return d


def add_stub(c, link, found_via=None):
    """Remember a perfume we've only seen a link to. Never overwrites fetched data."""
    c.execute(
        "INSERT INTO perfumes(key, source, url, name, brand, found_via) VALUES(?,?,?,?,?,?) ON CONFLICT(key) DO NOTHING",
        (link["key"], link.get("source") or link["key"].split(":")[0].replace("fra", "fragrantica").replace("pmo", "parfumo"),
         link.get("url"), link.get("name"), link.get("brand"), found_via),
    )


def save_perfume(c, key, source, data, origin, parfumo=None):
    c.execute(
        """INSERT INTO perfumes(key, source, url, name, brand, data, origin, fetched_at) VALUES(?,?,?,?,?,?,?,?)
           ON CONFLICT(key) DO UPDATE SET url=excluded.url, name=excluded.name, brand=excluded.brand,
             data=excluded.data, origin=excluded.origin, fetched_at=excluded.fetched_at""",
        (key, source, data.get("url"), data.get("name"), data.get("brand"), json.dumps(data, ensure_ascii=False), origin, now()),
    )
    if parfumo is not None:
        c.execute("UPDATE perfumes SET parfumo=? WHERE key=?", (json.dumps(parfumo), key))
    for kind, links in (("Same line as", data.get("same_collection")), ("People who like it also like", data.get("people_also_like"))):
        for link in links or []:
            if link.get("id"):
                add_stub(c, {"key": f"fra:{link['id']}", "source": "fragrantica", **link}, f"{kind} {data.get('name')}")


def get(c, key):
    return row(c.execute("SELECT * FROM perfumes WHERE key=?", (key,)).fetchone())


def set_shelf(c, key, **fields):
    fields = {k: v for k, v in fields.items() if k in SHELF_FIELDS and not (k == "status" and v is None)}
    if "tags" in fields:
        fields["tags"] = json.dumps(fields["tags"] or [])
    exists = c.execute("SELECT 1 FROM shelf WHERE key=?", (key,)).fetchone()
    if not exists:
        c.execute("INSERT INTO shelf(key, status, added_at) VALUES(?,?,?)", (key, fields.pop("status", "owned"), now()))
    if fields:
        c.execute(f"UPDATE shelf SET {', '.join(f'{k}=?' for k in fields)} WHERE key=?", (*fields.values(), key))
