import { useEffect, useRef, useState } from "react";
import { api, enc, follow, useApi, type FindResult, type Job, type Sources, type Status } from "./api";
import { ErrorNote } from "./components";
import { Icon } from "./icons";

const isUrl = (q: string) => /^https?:\/\//i.test(q);

export function Finder({ intent, onDone, autoFocus, suggestion }: { intent: "owned" | "wishlist" | "check"; onDone: (key: string) => void; autoFocus?: boolean; suggestion?: string }) {
  const [q, setQ] = useState("");
  const [local, setLocal] = useState<{ query: string; filter: string; result: FindResult } | null>(null);
  const [online, setOnline] = useState<{ query: string; brand: string; result: FindResult } | null>(null);
  const [brandOverride, setBrandOverride] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [searching, setSearching] = useState<string | null>(null);
  const [error, setError] = useState<string>();
  const [dragging, setDragging] = useState(false);
  const sources = useApi<Sources>("/sources");
  const discoveryEnabled = sources.data?.discovery_enabled === true;
  const [searchKey, setSearchKey] = useState("");
  const [savingKey, setSavingKey] = useState(false);
  const [enablingSource, setEnablingSource] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const requests = useRef(new Map<string, Promise<Job>>());
  const query = q.trim();
  const localResult = local?.query === query && local.filter === (brandOverride ?? "") ? local.result : null;
  const brand = brandOverride ?? (discoveryEnabled ? "" : localResult?.brand ?? "");
  const current = useRef({ query, brand });
  current.current = { query, brand };
  const found = online?.query === query && online.brand === brand ? online.result : localResult;
  const warnings = online?.query === query && online.brand === brand ? online.result.warnings ?? [] : [];
  const status: Status = intent === "check" ? null : intent;
  const verb = intent === "owned" ? "Add" : intent === "wishlist" ? "Wishlist" : "Check";

  useEffect(() => { if (suggestion) { setQ(suggestion); setBrandOverride(null); } }, [suggestion]);

  useEffect(() => {
    if (query.length < 2 || isUrl(query)) return;
    let live = true;
    const timer = setTimeout(() => {
      api<FindResult>(`/find?q=${enc(query)}&brand=${enc(brandOverride ?? "")}`).then((result) => {
        if (live) setLocal({ query, filter: brandOverride ?? "", result });
      }).catch((e) => live && setError(e.message));
    }, 180);
    return () => { live = false; clearTimeout(timer); };
  }, [query, brandOverride]);

  async function searchOnline(searchQuery = query, searchBrand = brand, refresh = false) {
    if (searchQuery.length < 2 || isUrl(searchQuery) || busy) return;
    if (!discoveryEnabled && !searchBrand.trim()) { setError("Enable name-only search in Search settings, enter a brand below, or paste a perfume link."); return; }
    const id = `${searchBrand.toLowerCase()}|${searchQuery.toLowerCase()}`;
    const isCurrent = () => current.current.query === searchQuery && current.current.brand === searchBrand;
    setError(undefined);
    setSearching("Searching Fragrantica and Parfumo…");
    let request = requests.current.get(id);
    if (!request) {
      request = api<Job>("/find/online", { body: { query: searchQuery, brand: searchBrand, refresh } })
        .then((job) => follow(job, (j) => { if (isCurrent() && j.step) setSearching(j.step); }));
      requests.current.set(id, request);
    }
    try {
      const done = await request;
      if (isCurrent()) setOnline({ query: searchQuery, brand: searchBrand, result: done.result });
    } catch (e: any) {
      if (isCurrent()) setError(e.message);
    } finally {
      requests.current.delete(id);
      if (isCurrent()) setSearching(null);
    }
  }

  async function saveSearchKey(value: string, keyless = false) {
    setSavingKey(true); setError(undefined);
    try {
      await api<Sources>("/sources", { method: "PATCH", body: keyless ? { tavily_keyless: true } : { tavily_api_key: value } });
      setSearchKey(""); requests.current.clear(); setOnline(null); sources.reload();
    } catch (e: any) { setError(e.message); }
    finally { setSavingKey(false); }
  }

  async function enableFragrantica() {
    setEnablingSource(true); setError(undefined);
    try {
      await api("/sources", { method: "PATCH", body: { fragrantica_enabled: true } });
      requests.current.clear(); setOnline(null); sources.reload();
    } catch (e: any) { setError(e.message); }
    finally { setEnablingSource(false); }
  }

  useEffect(() => {
    setSearching(null);
  }, [query, brand, discoveryEnabled]);

  async function run(label: string, fn: () => Promise<string>) {
    setError(undefined); setBusy(label);
    try {
      const key = await fn();
      setQ(""); setLocal(null); setOnline(null); setBrandOverride(null);
      onDone(key);
    } catch (e: any) { setError(e.message ?? String(e)); }
    finally { setBusy(null); }
  }

  const addUrl = (url: string, label: string) => run(label, async () => {
    const done = await follow(await api<Job>("/add", { body: { url, status } }), (j) => j.step && setBusy(j.step));
    return done.result.key as string;
  });

  const pick = (m: FindResult["matches"][number]) => {
    void addUrl(m.url, `Reading ${m.name} from both sources…`);
  };

  const importFile = (file: File) => run(`Reading ${file.name}…`, async () => {
    const form = new FormData();
    form.append("file", file); form.append("status", status ?? "");
    const r = await api<{ key: string; job: number | null }>("/import", { form });
    if (r.job) follow({ id: r.job, label: "Completing perfume details", state: "queued", step: null, result: null, error: null }).catch(() => {});
    return r.key;
  });

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    if (isUrl(query)) return void addUrl(query, "Reading perfume details…");
    void searchOnline();
  };

  return (
    <div className={`finder${dragging ? " is-dragging" : ""}`}
      onDragOver={(e) => { e.preventDefault(); if (!busy) setDragging(true); }} onDragLeave={() => setDragging(false)}
      onDrop={(e) => { e.preventDefault(); setDragging(false); const file = e.dataTransfer.files[0]; if (file && !busy) void importFile(file); }}>
      <form className="finder-bar" onSubmit={submit}>
        <Icon name="search" size={22} />
        <input value={q} onChange={(e) => { setQ(e.target.value); setBrandOverride(null); setError(undefined); }} autoFocus={autoFocus} disabled={!!busy}
          placeholder="Search a fragrance or paste a link" aria-label="Perfume name or link" autoComplete="off" />
        <button className="btn btn-primary" type="submit" disabled={!!busy || !!searching || query.length < 2}>{isUrl(query) ? `${verb} fragrance` : "Search"}<Icon name="arrow" size={16} /></button>
      </form>
      <div className="finder-caption">
        <span className="source-line"><span className="source-dot" />Fragrantica <span className="source-plus">+</span> Parfumo <span className="finder-auto">{discoveryEnabled ? "Press Search for online results" : "Brand lookup"}</span></span>
        <button className="btn-link import-link" type="button" onClick={() => fileRef.current?.click()} disabled={!!busy}><Icon name="upload" size={14} />Import saved page</button>
        <input ref={fileRef} type="file" accept=".html,.htm,text/html" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) void importFile(f); e.target.value = ""; }} />
      </div>
      <details className="finder-settings">
        <summary>Search settings{discoveryEnabled ? " · Name-only search on" : " · Enable name-only search"}</summary>
        <p>{sources.data?.discovery_mode === "keyless" ? "Free keyless Tavily search is active. No account or payment method is used." : discoveryEnabled ? "Your Tavily account key is connected." : "Enable free keyless search to find fragrances without knowing the brand."} An account key from the <a href="https://app.tavily.com/" target="_blank" rel="noreferrer">Tavily dashboard</a> is optional; it stays on this computer and is never shown in results.</p>
        <p>Online search runs only when you press Search, using basic search. Cached searches use no credits. Keyless search has provider rate limits.{sources.data?.discovery_usage && ` This month: ${sources.data.discovery_usage.used} / ${sources.data.discovery_usage.limit} requests from Fragnade (including failed attempts).`} If you add an account key, keep pay-as-you-go off.</p>
        <div className="finder-key-row">
          <input type="password" aria-label="Tavily API key" placeholder="Tavily API key" autoComplete="off" value={searchKey} onChange={(e) => setSearchKey(e.target.value)} disabled={savingKey} />
          <button className="btn btn-quiet" type="button" onClick={() => void saveSearchKey(searchKey.trim())} disabled={savingKey || !searchKey.trim()}>{savingKey ? "Saving…" : "Save key"}</button>
          {discoveryEnabled && <button className="btn-link" type="button" onClick={() => void saveSearchKey("")} disabled={savingKey}>Disconnect</button>}
          {sources.data?.discovery_mode !== "keyless" && <button className="btn-link" type="button" onClick={() => void saveSearchKey("", true)} disabled={savingKey}>Use free keyless search</button>}
        </div>
      </details>
      {sources.data?.fragrantica_enabled === false && <div className="source-paused" role="status"><span>Fragrantica detail fetching is paused. Enable it to load a selected Fragrantica perfume.</span><button className="btn btn-quiet" type="button" onClick={() => void enableFragrantica()} disabled={enablingSource}>{enablingSource ? "Enabling…" : "Enable Fragrantica"}</button></div>}
      {(busy || searching) && <p className="finder-busy" role="status"><span className="spinner" aria-hidden />{busy || searching}</p>}
      <ErrorNote error={error} />
      {dragging && <div className="finder-drop">Drop your saved perfume page here</div>}
      {found && query.length >= 2 && !isUrl(query) && !busy && (
        <div className="finder-list">
          {found.matches.length > 0 && <ul aria-label="Matching perfumes">
            {found.matches.map((m) => <li key={m.key}>
              <button type="button" className="finder-item" onClick={() => pick(m)}>
                <span className="finder-name">{m.name}<span className="finder-brand">{m.brand}</span></span>
                <span className="finder-tag">{m.status === "owned" ? "In your collection" : m.status === "wishlist" ? "On your wishlist" : m.fetched ? "Saved" : m.source === "parfumo" ? "Parfumo" : "Fragrantica"}</span>
                <Icon name="plus" size={18} />
              </button>
            </li>)}
          </ul>}
          {!found.matches.length && !searching && <p className="finder-empty">{discoveryEnabled ? "No saved matches. Press Search for online results, or try another spelling." : "No saved matches. Enter a brand below or enable name-only search in Search settings."}</p>}
          <div className="finder-online">
            <span>{discoveryEnabled ? "Brand (optional):" : "Brand for lookup:"}</span>
            <input value={brand} onChange={(e) => setBrandOverride(e.target.value)} aria-label="Brand to look up" placeholder="e.g. Lattafa" />
            <button className="btn-link" type="button" onClick={() => void searchOnline(query, brand, true)} disabled={(!discoveryEnabled && !brand.trim()) || !!searching}>Search again</button>
          </div>
          {warnings.map((w) => <p key={w} className="warning finder-warning">{w}</p>)}
        </div>
      )}
    </div>
  );
}
