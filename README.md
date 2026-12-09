# Fragnade

A personal perfume app that runs on your own computer. Keep the perfumes you own, ask "should I buy this?" before you buy, get explained recommendations, and see what your collection says about your taste.

## Run it

```powershell
python run.py
```

That's the one command. It uses the project's `.venv`, builds the web app if its code changed, and opens http://127.0.0.1:8000. Press Ctrl+C to stop.

On Windows you can skip the terminal: double-click **Start Fragnade.cmd** in the project folder. A window opens with the app running; close that window to stop it. For a desktop icon, right-click the file, choose **Show more options › Send to › Desktop (create shortcut)**.

### Open it on your phone over Wi-Fi

Stop the running server with Ctrl+C, then start:

```powershell
python run.py --lan
```

The terminal prints the address to open on your phone, for example `http://192.168.1.20:8000`. Connect the phone and computer to the same Wi-Fi. Use the printed address on both devices; `localhost` on the phone refers to the phone itself. Keep the computer awake and the server running. This uses the same database and collection as desktop mode.

If address detection chooses a VPN or virtual adapter, run `ipconfig`, find the IPv4 address under the connected Wi-Fi/Ethernet adapter, and specify it:

```powershell
python run.py --lan 192.168.1.20
```

If Windows Firewall prompts, allow Python on **Private networks**. If it still cannot connect, check whether the Wi-Fi is a guest network that isolates devices. LAN mode lets other devices on the network read and edit your collection; use it on a trusted network. Search and source settings (the Tavily key, Fragrantica fetching) can only be changed on the computer running Fragnade. Restart without `--lan` to return to access from this computer only. No router port forwarding is needed.

### First-time setup

Install [Python 3.13](https://www.python.org/downloads/) (tick **Add python.exe to PATH**) and [Node.js](https://nodejs.org) (LTS). That's all: the first `python run.py` creates `.venv`, installs the Python packages and downloads the browser that Fragrantica fetches use. This takes a few minutes and needs internet; later starts are quick. If setup fails, fix the cause (usually the connection or the Python version) and run it again.

### Fragrantica fetching starts paused

Fragrantica's permission to fetch their pages covers the owner's copy only. So Fragnade starts with Fragrantica fetching paused unless the data folder contains a file named `fragrantica-allowed`. The owner's copy has that file; anyone else's doesn't. When paused, Parfumo, name search, saved Fragrantica pages and every other feature still work. If you use `--data`, put `fragrantica-allowed` in that folder too.

Options: `python run.py --port 8001 --no-browser --data D:\elsewhere --no-fragrantica-fetch`. `--data` keeps the database and page cache in another folder (default `./data`). `--no-fragrantica-fetch` starts with Fragrantica paused; saved pages and Parfumo still work. The search box shows its status and an **Enable Fragrantica** button. Enabling applies to the running session; restart without the flag (and with `fragrantica-allowed` in the data folder) to keep fetching enabled on the next launch. An inherited `FRAGNADE_NO_FRAGRANTICA_FETCH=1` environment variable also pauses fetching; unset it before launching if needed.

## Share it with friends

Each friend gets their own copy with its own empty collection. Your collection, page cache and search key live in `data/`, which is never shared.

1. Send them the repository link (https://github.com/yahiahammad/Fragnade) to download as a zip, or make one yourself from committed code only: `git archive -o fragnade.zip HEAD`.
2. They unzip it, install Python 3.13 and Node.js as above, and double-click **Start Fragnade.cmd** (or run `python run.py` in a terminal in that folder).
3. To update them later, commit your changes and send a new zip. Their `data/` folder stays when they unzip over the old copy.

Some tests use saved Fragrantica, Parfumo and Emarati Scents pages in a local `fixtures/` folder. Those pages aren't published with the code, so without them those tests are skipped and the rest still run.

## What it does

- **Collection and wishlist:** search by fragrance name, paste a Fragrantica or Parfumo link, or drop in a saved page. Free keyless Tavily search discovers perfume pages across both sites without requiring the brand or a payment method. Local matches appear as you type; online search runs only when you press **Search** or **Search again**. Matching handles partial names, word order, accents, common brand abbreviations and minor typos. Select a result to fetch its details and look for the matching fragrance on the other site. Bottle cards show the original imagery, accord strips, ratings and linked sources. Filter by leading accord family, search your shelf, sort, or switch between grid and list views. Track rating, bottle size, fill level, price, tags and notes.
- **Should I buy it?** compares a perfume with every bottle you own: a score per bottle, the reasons (shared accords, notes, seasons, perfumer, same line), the full maths on request, and a verdict: you have this covered, this adds variety, or this fills a gap.
- **For you:** picks from the "people who like this also like" and "same line" links on your perfumes' pages, ranked and explained. "More of what I like" or "Something different", from your whole collection or from one bottle.
- **Wear today:** ranks your bottles for the season, the time of day, your plans and (optionally) the local temperature from Open-Meteo, and rests what you wore recently. Logs your wears.
- **Layering:** pairs from your shelf whose characters complement each other, with an order to spray them in.
- **Insights:** accord profile, season and day/night coverage with thin spots called out, families, the notes you keep returning to, most-worn bottles, and a map of how your perfumes relate.

## Where the data comes from

- **Fragrantica** (you have their permission): the app uses your own Scrapling browser fetch for automatic brand lookups and perfume details. Longevity, sillage, gender and price-value votes are hidden in fetched pages, and the app never tries to work around that. Get them by opening the page in your browser, scrolling down to the votes, saving it with Ctrl+S ("Webpage, Complete") and dropping the file into the app. Or let the app use Parfumo's averages.
- **Parfumo:** plain, polite requests to perfume and brand pages only (never its search, API or member pages). Adding a link from either site automatically looks for the same fragrance on the other: Fragrantica contributes its fuller note pyramid, accord strengths and season votes; Parfumo contributes its ratings. Confident matches link automatically; uncertain matches, including unstated concentrations, need confirmation. Different concentrations never link automatically. If the second site is unavailable, your perfume is still saved with a warning. Existing entries keep their original keys and wear history; saved-page votes survive refreshes.
- Every fetched page is cached in `data/cache` and never fetched twice unless you click "Fetch again". Requests to each site are at least 3 seconds apart, with an honest `Fragnade/0.1` User-Agent. Nothing is published and no models are trained: the similarity scores are plain arithmetic on your machine.

### Name-only search (free by default)

Search a fragrance name such as `Qasida` and press **Search**; the brand field is optional. The default is Tavily's keyless Search API: no account, API key or payment method is used. Provider rate limits apply. If discovery was disconnected, open **Search settings** and click **Use free keyless search**. Choose a result to add it; **Search** never automatically adds the top match.

Optionally, to use your own Tavily account's allowance, paste its API key from the [Tavily dashboard](https://app.tavily.com/) into **Search settings** and click **Save key**. Keep the account on the free plan with pay-as-you-go disabled. Alternatively, set `TAVILY_API_KEY` before starting the app. The key is kept on the Python server in `data/search-settings.json` (excluded from git), never returned by the API or placed in browser storage. Settings persist across restarts and take precedence over the environment variable. **Disconnect** disables discovery and clears the saved key. **Use free keyless search** clears any saved account key and explicitly uses keyless access. Old Brave credentials are never reused with Tavily.

Each online lookup makes one request to Tavily's documented search endpoint, with basic search fixed, automatic parameter upgrades disabled, domain restrictions, and no generated answer or raw-page extraction. Only validated Fragrantica and Parfumo perfume links are remembered, and no perfume detail pages are fetched until you choose a result. Discoveries are cached for 24 hours; **Search again** bypasses that cache. There are no automatic online searches while typing, enabling a source, or saving a key, and no automatic request retries.

Fragnade also stops new Tavily requests at **900 per UTC calendar month**, below the account free plan's 1,000 basic-search credits. The counter persists in SQLite across restarts and counts failed attempts conservatively. Cached lookups do not count and remain available at the cap. This is Fragnade's request counter, not the account's total usage across other applications; the app cannot change Tavily's billing settings. Search settings show the current counter.

Local discoveries remain searchable if Tavily is unavailable or rate-limited. If you supply a brand, the app can fall back to that brand's Fragrantica page and at most five Parfumo brand pages. Direct-link and saved-page imports still work. A fragrance name alone is never treated as a brand. Coverage depends on the search engine's index and may miss new or obscure releases. When Fragrantica detail fetching is paused, its links can still be discovered, but loading a selected Fragrantica page requires enabling it. This integration uses web search rather than either site's internal search endpoints.

Saving a Fragrantica page yourself from the command line also still works:

```powershell
.venv\Scripts\python fetch_page.py https://www.fragrantica.com/perfume/Dior/Sauvage-31861.html page.html
```

## How the similarity score works

Each pair of perfumes is scored out of 100 from six parts, weighted:

| Part | Weight | How |
|---|---|---|
| Accords | 35 | cosine similarity of accord strengths (75%) and of their character groups (25%) |
| Notes | 30 | shared notes, base notes counting 3×, heart 2×, top 1× ("Calabrian bergamot" matches "bergamot") |
| Wear | 20 | season and day/night vote profiles, plus longevity and sillage |
| Family | 5 | same olfactory family, partial credit for a shared word ("Aromatic Fougere" vs "Oriental Fougere") |
| Perfumer | 5 | a perfumer in common |
| Line | 5 | in each other's "same collection" list |

A part with no data on either side is left out and the other weights scale up, so missing data never counts as "different". The buy check calls a perfume **covered** when you own something scoring 75 or more, and says it **fills a gap** when nothing you own reaches 60 and it leans to a season or time of day that less than a third of your collection covers.

## Development

```powershell
.venv\Scripts\python -m pytest          # all tests, including the original extractor checks
cd web; npm run dev                     # UI with hot reload, against a running python run.py
```

- `fragnade/`: the backend (`similarity.py` scores, `recommend.py` picks, layering and wear-today, `search.py` name matching, `sources.py` page readers, `fetch.py` cache and polite queue, `service.py` app logic, `api.py` routes).
- `web/`: React + Vite + TypeScript frontend.
- `fragrantica_parse.py`, `parfumo_parse.py`, `fetch_page.py`: the original extractors, reused as they are.
- The API accepts localhost by default. With `--lan`, it binds only to the selected private IPv4 interface and accepts that exact address as a Host. `PATCH /api/sources` only answers connections from this computer (loopback or its own LAN address). Changes still need an `X-Fragnade` header that other websites can't send.

### Frontend regression checks

From `web/`, install the optional browser test runner once, then run the checks:

```powershell
npm install --no-save --package-lock=false playwright
npx playwright install chromium
npm test
```

The checks build the app in memory and supply controlled API responses without a running backend or network requests. They cover unsaved bottle notes, changing recommendation modes, location availability and failed background requests. If using an existing browser installation, set `FRAGNADE_BROWSER_PATH` to its executable; `FRAGNADE_PLAYWRIGHT_MODULE` can point to an existing Playwright module.
