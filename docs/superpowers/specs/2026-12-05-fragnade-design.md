# Fragnade: design (first milestone)

## Intent

A local, personal app built around the perfumes the user owns. It answers two questions the user actually has when shopping: *"Do I already own something like this?"* and *"What should I try next, and why?"*. Every number it shows must be explainable in plain words. It should feel like a polished product, not a template.

Source brief: `NEXT_SESSION_PROMPT.md` (data-source rules there are binding and repeated below).

## Goals (milestone 1)

1. **My collection:** add owned perfumes by **typing a name**, by Fragrantica/Parfumo **link**, or by **dropping a saved HTML file**. Full parsed data stored in SQLite.
2. **Buy check:** for a perfume being considered (name, link or file), a similarity score against each owned perfume, the reasons, and a verdict: *redundant*, *adds variety* or *fills a gap*.
3. **Recommendations:** one ranked list, built from the related-perfume graph (`people_also_like`, `same_collection`) of owned perfumes, each with an explanation.
4. **Insights:** collection accord-profile chart and season / day-night coverage, visible in the UI.
5. `python run.py` starts everything; short README; all tests pass (old extractor tests + new ones).

## Non-goals (later milestones)

Wear log, bottle/fill/price tracking, wishlist, tags, what-to-wear-today and weather, layering ideas, 2D similarity map, "something different" recommendation mode, desktop window wrapper, phone/PWA, Emarati shop prices (`emarati_parse.py` stays untouched for now).

## Anti-goals (failure even if it "works")

- Looks like a default template or admin panel.
- A score with no explanation behind it.
- Hammering either site: duplicate fetches, no delay, fetching on page load.
- Anything public: no hosting, no accounts, no mirror of site content.

## Constraints (firm, from the brief)

- **Fragrantica:** fetched only through the user's own `StealthyFetcher` runs. Decision (user, this session): **the app runs it when the user clicks**, as the user's own action. Claude never runs a live stealth fetch while building; that path is tested against saved pages. Never decrypt or work around the encrypted longevity/sillage/gender/price-value votes; those come only from browser-saved pages (Ctrl+S) or Parfumo averages.
- **Parfumo:** plain requests. Allowed: `/Perfumes/...` pages including brand pages (`/Perfumes/<Brand>?current_page=N`). Forbidden: `/api/`, `/action/`, `s_perfumes*.php` (search), login, member pages.
- **Both:** honest User-Agent (`Fragnade/0.1 (personal collection app)`), at least 3 s between requests to the same host, every fetched page cached on disk and never fetched twice unless the user asks for a refresh. No model training or fine-tuning on site content; local similarity maths is fine.
- **Cross-site linking:** match by brand + normalized name; uncertain matches go to the user to confirm.
- Existing `test_fragrantica_parse.py` and `test_parfumo_parse.py` keep passing. Existing extractor functions are reused, not rewritten.
- Windows 11, Python 3.13, Node 24. Project `.venv`. Never commit `.venv`, `data/` caches or secrets.

## Approaches considered

| | Stack | Trade-off |
|---|---|---|
| **Chosen** | FastAPI + SQLite + React/Vite/TypeScript | Python backend reuses the Scrapling extractors directly; React has the deepest chart/component ecosystem for the polished, interactive parts. Two languages; Node needed (installed). |
| | FastAPI + server-rendered HTML + HTMX | Pure Python, less code; rich interaction (live search, charts, later the map) gets clumsy. |
| | Streamlit / NiceGUI / Reflex | Fastest or all-Python; looks templated or gives less control over the look. |
| | Svelte instead of React | Less code; smaller chart/component ecosystem, Svelte 5 syntax churn. User picked React. |

The backend must be Python because Scrapling is Python-only.

## How it works

### Layout

```
fragnade/            Python package (backend)
  db.py              sqlite3 (stdlib, no ORM); schema created on start
  fetch.py           cache + polite fetching (both sites), one queue
  sources.py         turns fetched HTML into stored perfume records (calls the existing parsers)
  search.py          name search: local catalog, then brand pages
  similarity.py      score + breakdown + sentences
  recommend.py       graph candidates + ranking
  api.py             FastAPI routes; serves web/dist in production
web/                 React + Vite + TypeScript frontend
run.py               one command: build web if needed, start server, open browser
fragrantica_parse.py, parfumo_parse.py, fetch_page.py   existing, stay at the repo root
data/                fragnade.db + cache/ (gitignored)
```

`fetch_page.py` gets its fetch logic moved into a `fetch(url, wait_for_votes=True)` function behind `if __name__ == "__main__"`, so the app can import it; the command-line usage is unchanged. Non-perfume pages (designer pages) skip the vote wait.

### Data

- `perfumes`: `id`, `source` (`fragrantica`|`parfumo`), `url` (unique), `name`, `brand`, `data` (the parser's full dict as JSON), `parfumo_url`, `parfumo` (Parfumo ratings JSON), `fetched_at`.
- `owned`: `perfume_id`, `added_at`, `my_rating` (optional 1–5; used to weight recommendations).
- `catalog`: every perfume name the app has *seen* but not fetched: `url`, `name`, `brand`, `source`, `found_via` (e.g. "people also like: Sauvage"). Filled from related links of stored perfumes and from brand pages. This is what powers instant name suggestions.
- `cache/`: raw HTML keyed by URL hash; the fetch layer always checks it first.

Vote counts are stored as the page shows them ("13.5k"); a tested `to_number()` converts them ("13.5k" → 13500, "1.6K" → 1600, "423" → 423, "" → 0).

### Adding a perfume

1. **Typed name** ("Dior Sauvage EDP"):
   - Fuzzy-match against `catalog` + `perfumes` (stdlib `difflib`, tokens normalized: lowercase, accents stripped, "edp"/"eau de parfum" etc. unified). Show the top matches instantly.
   - If nothing matches well, work out the brand from the leading words (known brands from `catalog`; otherwise ask the user to confirm the brand) and fetch that brand's index page: Fragrantica `/designers/<Brand>.html` (user's stealth run, one page per brand, cached), and Parfumo `/Perfumes/<Brand>` pages in popularity order, stopping at the first good match. Everything found goes into `catalog`.
   - User picks one match → the app fetches that perfume's page (Fragrantica preferred, since it has accords, notes and the related graph) and stores it.
2. **Link:** Fragrantica link → stealth fetch; Parfumo link → plain fetch.
3. **Saved file:** dropped HTML is detected as Fragrantica or Parfumo and parsed directly (this is the only way to get the four encrypted Fragrantica votes).
4. **Parfumo enrichment:** after a Fragrantica perfume is stored, the app looks for its Parfumo counterpart through the brand page (normalized-name match) to attach Parfumo's longevity and sillage scores. Uncertain matches show as "Is this the same perfume?" for the user to confirm.

Parfumo-only perfumes: `parfumo_parse.py` is extended to also read notes (the page has a `notes_list`) and accords if present, so a Parfumo-only perfume still gets a usable, though thinner, similarity score. The UI marks thinner data.

Fetches run in a single background worker (one at a time, 3 s gap per host); the UI shows progress ("Fetching Sauvage from Fragrantica…") and never blocks.

### Similarity (0–100, with breakdown)

Weighted sum of components; each component returns a 0–1 score **and** the facts behind it:

| Component | Weight | Method | Example sentence |
|---|---|---|---|
| Accords | 35 | cosine on `strength_pct` vectors | "Both lead with fresh spicy and amber." |
| Notes | 30 | weighted overlap; base ×3, middle ×2, top ×1; flat lists ×2 | "Shares Ambroxan, bergamot and lavender." |
| Wear profile | 20 | cosine on normalized season + day/night votes; longevity/sillage closeness when both have it | "Both lean spring and day." |
| Family | 5 | same family string | "Both Aromatic Fougere." |
| Perfumer | 5 | any shared perfumer | "Both by François Demachy." |
| Same line | 5 | in each other's `same_collection` | "Same line." |

When a component can't be computed for a pair (no notes, no votes), its weight is dropped and the rest re-normalized; the breakdown says which data was missing.

### Buy check verdict

- Similarity of the candidate against every owned perfume, sorted, each with its sentences.
- **Redundant:** at least one owned perfume scores ≥ 75 ("You already own 2 close matches: …").
- **Fills a gap:** no owned perfume ≥ 60, *and* the candidate is strong somewhere the collection is weak (a season/day-night slot or a top accord where collection coverage is low).
- **Adds variety:** everything else.
- "What it adds": its accords and wear slots that the collection covers least.

Thresholds are constants in `similarity.py`, tuned during building against the fixtures and the user's real collection.

### Recommendations (milestone 1: one list)

- Candidates: every perfume in `people_also_like` or `same_collection` of an owned perfume, minus owned ones.
- Graph score: for each owned perfume linking to it, add a weight (earlier position in `people_also_like` counts more; `same_collection` a fixed smaller weight), times the user's rating of that owned perfume (default neutral when unrated).
- Explanation: "People who like Sauvage and Bleu de Chanel also like this" / "Same line as Sauvage".
- Candidates not yet fetched show the graph reason only; a **"Get details"** button queues a fetch, after which the full similarity and a gap bonus feed into the rank. No candidate is fetched automatically.

### Insights

- **Accord profile:** collection-wide accord strengths (sum of `strength_pct` across owned perfumes, normalized), as a ranked bar chart.
- **Season / day-night coverage:** per slot, how many owned perfumes lean there (from normalized "when to wear" votes), with thin slots highlighted.
- Charts follow the `dataviz` skill.

### Interface

Four views: **Collection** (perfume cards + the two charts), **Add** (one box that takes a name, a link or a dropped file), **Buy check** (same input box, verdict on top, per-perfume matches with reasons), **For you** (recommendations). The look is decided during building with the frontend design skills: a refined, distinctive product feel with perfume imagery from the stored `image` URLs. Builder's call, shown to the user in the running app.

### Testing

- `pytest` is added; existing script-style tests still run both ways (`python test_x.py` and under pytest).
- Test-first (TDD) for `to_number`, similarity components and verdict, recommendation ranking, name normalization/matching, and file-type detection, using `fixtures/` and small hand-built perfume dicts.
- API tests with FastAPI's `TestClient` on an in-memory/temp database, adding perfumes from fixture files; the fetch layer is tested with a fake fetcher (no network in tests).
- A browser check of the main flows on the running app (`webapp-testing`/`run`), using fixture-file imports, since Claude does not run live Fragrantica fetches.

## Decided by the user

- Stack: FastAPI + SQLite + React/Vite/TS.
- The app runs the user's Fragrantica stealth fetch on their click (option A).
- Add perfumes by typing a name, with links and saved files as fallbacks.

## Left to the builder

Exact visual design; chart library (within the `dataviz` guidance); thresholds and weights after tuning; name-normalization details; README wording.
