import { useEffect, useRef, useState } from "react";
import { go } from "../App";
import { api, bumpData, enc, follow, useApi, type Card, type Job, type Match } from "../api";
import { AccordBars, ErrorNote, Stars, Strip, Thumb } from "../components";
import { LONGEVITY_WORDS, scaleWord, SILLAGE_WORDS, SLOT_LABEL } from "../look";
import { MatchRow } from "./Check";
import { Icon } from "../icons";

type Detail = Card & {
  data: any; parfumo: Record<string, { score: number; ratings: number | null }> | null; parfumo_url: string | null; fragrantica_url: string | null;
  shelf: Record<string, any> | null; wears: { id: number; worn_on: string; occasion: string | null }[];
  closest: Match[]; fetched_at: string | null; found_via: string | null;
  accord_list: { name: string; value: number; group: string }[]; wear: Record<string, number>;
};

const SLOTS = ["winter", "spring", "summer", "fall", "day", "night"];

export function PerfumePage({ perfumeKey }: { perfumeKey: string }) {
  const { data: p, error } = useApi<Detail>(`/perfumes/${enc(perfumeKey)}`);
  const [msg, setMsg] = useState<string>();
  const [fetching, setFetching] = useState(false);
  const requested = useRef(false);
  useEffect(() => {
    if (!p || p.data || requested.current) return;
    requested.current = true;
    setFetching(true);
    followRequest(p.url).catch((e) => setMsg(e.message)).finally(() => setFetching(false));
  }, [p]);

  async function followRequest(url: string) {
    const done = await follow(await api<Job>("/add", { body: { url, status: null } }));
    if (done.result.key !== perfumeKey) go(`/p/${enc(done.result.key)}`);
  }
  if (error) return <ErrorNote error={error} />;
  if (!p) return <p className="muted">Loading…</p>;
  const d = p.data;

  const act = (label: string, fn: () => Promise<unknown>) => {
    setMsg(undefined);
    fn().then(bumpData).catch((e) => setMsg(`${label}: ${e.message}`));
  };
  const setStatus = (status: "owned" | "wishlist" | null) =>
    (status || window.confirm(`Take ${p.name} off your shelf? Its rating, bottle details and notes are cleared. Your wear log stays.`)) &&
    act("Couldn't update", () =>
      status ? api(`/shelf/${enc(p.key)}`, { method: "PATCH", body: { status } }) : api(`/shelf/${enc(p.key)}`, { method: "DELETE" }));
  const refresh = () => act("Refresh failed", async () => follow(await api<Job>(`/perfumes/${enc(p.key)}/refresh`, { method: "POST" })));
  const fetchNow = () => act("Couldn't fetch", () => followRequest(p.url));
  const answer = (source: string, accept: boolean) =>
    act(`Couldn't link ${source}`, async () => follow(await api<Job>(`/perfumes/${enc(p.key)}/${source}`, { body: { accept } })));
  const wear = () => act("Couldn't log it", () => api("/wears", { body: { key: p.key } }));

  return (
    <article className="perfume">
      <a className="back-link" href={p.status === "wishlist" ? "#/wishlist" : "#/"}>‹ Back to {p.status === "wishlist" ? "wishlist" : "collection"}</a>
      <header className="perfume-head">
        <div className="perfume-visual"><Thumb image={p.image} name={p.name} size={180} /><Strip accords={p.accords} width={20} height={145} /></div>
        <div className="perfume-title">
          <p className="perfume-brand">{p.brand}</p>
          <h1>{p.name}</h1>
          <p className="perfume-sub">
            {[p.family, p.gender, p.year].filter(Boolean).join(", ")}
          </p>
          <div className="detail-sources" aria-label="Available sources"><span className={p.has_fragrantica ? "source-available" : ""}>{p.has_fragrantica && <Icon name="check" size={13} />}Fragrantica{!p.has_fragrantica && " not linked"}</span><span className={p.has_parfumo ? "source-available" : ""}>{p.has_parfumo && <Icon name="check" size={13} />}Parfumo{!p.has_parfumo && " not linked"}</span></div>
          <div className="actions">
            <label className="select">
              <span className="sr-only">Where it lives</span>
              <select value={p.status ?? ""} onChange={(e) => setStatus((e.target.value || null) as any)}>
                <option value="owned">In my collection</option>
                <option value="wishlist">On my wishlist</option>
                <option value="">Not on my shelf</option>
              </select>
            </label>
            {p.status === "owned" && <button className="btn btn-primary" onClick={wear}>I'm wearing it today</button>}
            {d && p.status !== "owned" && <a className="btn btn-quiet" href={`#/check/${enc(p.key)}`}>Run a buy check</a>}
            {p.status === "owned" && <a className="btn btn-quiet" href={`#/for-you?seed=${enc(p.key)}`}>More like this</a>}
          </div>
          <ErrorNote error={msg} />
        </div>
      </header>

      {!d && (
        <section className="notice">
          <p>{fetching ? "Bringing together notes, accords and ratings from both sources…" : "Details could not be loaded. Try again or import a saved page."}</p>
          <button className="btn btn-primary" onClick={fetchNow} disabled={fetching}>{fetching ? "Reading sources…" : "Try again"}</button>
        </section>
      )}

      {(["parfumo", "fragrantica"] as const).map((source) => {
        const suggestion = source === "parfumo" ? p.parfumo_suggest : p.fragrantica_suggest;
        if (!suggestion) return null;
        return (
        <section className="notice" key={source}>
          <p>
            Is <a href={suggestion.url} target="_blank" rel="noreferrer">{suggestion.name}</a> on {source === "parfumo" ? "Parfumo" : "Fragrantica"} the same fragrance? Confirm to combine its {source === "parfumo" ? "ratings" : "notes, accords and season votes"} with this bottle.
          </p>
          <button className="btn btn-primary" onClick={() => answer(source, true)}>Yes, same perfume</button>
          <button className="btn btn-quiet" onClick={() => answer(source, false)}>No</button>
        </section>
      ); })}

      {d && (
        <div className="perfume-grid">
          <section>
            <h2 className="section-title">Accords</h2>
            <AccordBars accords={p.accord_list} max={1} />
            {!p.accord_list.length && <p className="muted">No accords on the source page.</p>}
          </section>
          <section>
            <h2 className="section-title">Notes</h2>
            <dl className="pyramid">
              {Object.entries(d.notes ?? {}).map(([layer, notes]) => (
                <div key={layer}>
                  <dt>{layer === "notes" ? "Notes" : layer.replace(" notes", "").replace("middle", "heart").replace(/^\w/, (c) => c.toUpperCase())}</dt>
                  <dd>{(notes as string[]).join(", ")}</dd>
                </div>
              ))}
            </dl>
          </section>
          <section>
            <h2 className="section-title">When people wear it</h2>
            <WearProfile wear={p.wear} votes={d.votes?.["when to wear"] ?? {}} />
            <dl className="facts">
              <div><dt>Longevity</dt><dd>{scaleWord(p.longevity, LONGEVITY_WORDS) ?? "No votes yet"}</dd></div>
              <div><dt>Sillage</dt><dd>{scaleWord(p.sillage, SILLAGE_WORDS) ?? "No votes yet"}</dd></div>
            </dl>
            <p className="fine">
              {d.votes?.longevity
                ? "Longevity and sillage come from the votes in your saved page."
                : p.parfumo
                  ? "Longevity and sillage are Parfumo averages."
                  : p.parfumo_suggest
                    ? "Confirm the Parfumo match above to fill these in."
                    : "Fragrantica only shows these votes in a real browser. Open the page, scroll to the votes, save it with Ctrl+S and drop it in."}
            </p>
          </section>
          {p.parfumo && Object.keys(p.parfumo).length > 0 && (
            <section>
              <h2 className="section-title">Parfumo ratings</h2>
              <dl className="facts">
                {Object.entries(p.parfumo).map(([k, r]) => (
                  <div key={k}><dt>{k[0].toUpperCase() + k.slice(1)}</dt><dd>{r.score.toFixed(1)} / 10 <span className="muted">({r.ratings ?? "?"} ratings)</span></dd></div>
                ))}
              </dl>
            </section>
          )}
          {p.shelf && <Bottle p={p} />}
          {p.status === "owned" && (
            <section>
              <h2 className="section-title">Wear log</h2>
              {p.wears.length ? (
                <ul className="plain">{p.wears.map((w) => <li key={w.id}>{w.worn_on}{w.occasion ? `, ${w.occasion}` : ""}</li>)}</ul>
              ) : <p className="muted">Not worn yet.</p>}
            </section>
          )}
        </div>
      )}

      {p.closest.length > 0 && (
        <section>
          <h2 className="section-title">Closest in your collection</h2>
          <ol className="matches">{p.closest.map((m) => <MatchRow key={m.key} m={m} />)}</ol>
        </section>
      )}

      {d?.description && (
        <details className="about">
          <summary>About this perfume</summary>
          {d.description.split("\n\n").map((para: string, i: number) => <p key={i}>{para}</p>)}
        </details>
      )}

      <footer className="perfume-foot">
        <a href={p.url} target="_blank" rel="noreferrer">Open on {p.source === "parfumo" ? "Parfumo" : "Fragrantica"}</a>
        {p.parfumo_url && <a href={p.parfumo_url} target="_blank" rel="noreferrer">Open on Parfumo</a>}
        {p.fragrantica_url && <a href={p.fragrantica_url} target="_blank" rel="noreferrer">Open on Fragrantica</a>}
        {d && <button className="btn-link" onClick={refresh}>Fetch again</button>}
        {p.fetched_at && <span className="muted">Saved {p.fetched_at.replace("T", " ")}{p.origin ? ` from a ${p.origin}` : ""}</span>}
        <button className="btn-link" onClick={() => go("/")}>Back to collection</button>
      </footer>
    </article>
  );
}

function WearProfile({ wear, votes }: { wear: Record<string, number>; votes: Record<string, string> }) {
  if (!Object.keys(wear).length) return <p className="muted">No season votes on the source page.</p>;
  return (
    <ul className="bars bars-slim" aria-label="Share of votes, relative to the top season and the top time of day">
      {SLOTS.map((s) => (
        <li key={s}>
          <span className="bars-label">{SLOT_LABEL[s]}</span>
          <span className="bars-track"><span className="bars-fill bars-neutral" style={{ width: `${(wear[s] ?? 0) * 100}%` }} /></span>
          <span className="bars-value">{votes[s] ?? ""}</span>
        </li>
      ))}
    </ul>
  );
}

function Bottle({ p }: { p: Detail }) {
  const [f, setF] = useState(() => ({ ...p.shelf }));
  const [saved, setSaved] = useState<string>();
  // Job completions and wear logging refetch the detail with a new object.
  // Reset the form only when the stored bottle values actually change.
  const shelfSnapshot = JSON.stringify(p.shelf);
  useEffect(() => setF({ ...JSON.parse(shelfSnapshot) }), [shelfSnapshot]);
  const field = (k: string) => ({
    value: f[k] ?? "",
    onChange: (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value }),
  });
  const save = (e: React.FormEvent) => {
    e.preventDefault();
    const num = (v: any) => (v === "" || v == null ? null : Number(v));
    const body = {
      rating: f.rating ?? null, bottle_ml: num(f.bottle_ml), fill_pct: num(f.fill_pct), price: num(f.price),
      currency: f.currency || null, purchased_on: f.purchased_on || null, note: f.note || null,
      tags: String(Array.isArray(f.tags) ? f.tags.join(", ") : f.tags ?? "").split(",").map((t) => t.trim()).filter(Boolean),
    };
    api(`/shelf/${enc(p.key)}`, { method: "PATCH", body }).then(() => { setSaved("Saved."); bumpData(); }).catch((e) => setSaved(e.message));
  };
  return (
    <section>
      <h2 className="section-title">{p.status === "owned" ? "Your bottle" : "Your notes"}</h2>
      <form className="bottle" onSubmit={save}>
        <div className="field"><span>Your rating</span><Stars value={f.rating} onChange={(rating) => setF({ ...f, rating })} /></div>
        {p.status === "owned" && (
          <>
            <label className="field"><span>Bottle size (ml)</span><input type="number" min={0} step="any" {...field("bottle_ml")} /></label>
            <label className="field"><span>How full (%)</span><input type="number" min={0} max={100} {...field("fill_pct")} /></label>
            <label className="field"><span>Bought on</span><input type="date" {...field("purchased_on")} /></label>
          </>
        )}
        <label className="field"><span>{p.status === "owned" ? "Price paid" : "Target price"}</span><input type="number" min={0} step="any" {...field("price")} /></label>
        <label className="field"><span>Currency</span><input maxLength={8} placeholder="EGP" {...field("currency")} /></label>
        <label className="field field-wide"><span>Tags, comma separated</span><input placeholder="signature, office, gift" value={Array.isArray(f.tags) ? f.tags.join(", ") : f.tags ?? ""} onChange={(e) => setF({ ...f, tags: e.target.value })} /></label>
        <label className="field field-wide"><span>Note</span><input {...field("note")} /></label>
        <div className="field-wide actions"><button className="btn btn-primary" type="submit">Save</button>{saved && <span className="muted" role="status">{saved}</span>}</div>
      </form>
    </section>
  );
}
