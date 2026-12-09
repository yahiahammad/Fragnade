import { useState } from "react";
import { go } from "../App";
import { api, bumpData, enc, follow, useApi, type Card, type Job, type Status } from "../api";
import { Empty, ErrorNote, Thumb } from "../components";

type Rec = {
  key: string; name: string; brand: string; url: string; score: number; reasons: string[]; fetched: boolean;
  best_match: { key: string; name: string; score: number } | null; status: Status; image: string | null;
};

export function ForYouPage({ seed }: { seed?: string }) {
  const [mode, setMode] = useState<"like" | "different">("like");
  const owned = useApi<Card[]>("/collection?status=owned");
  const { data, error, loading } = useApi<Rec[]>(`/recommendations?mode=${mode}${seed ? `&seed=${enc(seed)}` : ""}`);
  const seedName = owned.data?.find((p) => p.key === seed)?.name;

  return (
    <>
      <header className="page-head">
        <h1>For you</h1>
        <p className="lede">
          Picks drawn from what people who share your bottles also love. Fetch one's details and it's scored against your shelf too.
        </p>
      </header>
      <div className="toolbar">
        <div className="segmented" role="radiogroup" aria-label="What kind of picks">
          <button role="radio" aria-checked={mode === "like"} onClick={() => setMode("like")}>More of what I like</button>
          <button role="radio" aria-checked={mode === "different"} onClick={() => setMode("different")}>Something different</button>
        </div>
        <label className="select">
          <span>Starting from</span>
          <select value={seed ?? ""} onChange={(e) => go(e.target.value ? `/for-you?seed=${enc(e.target.value)}` : "/for-you")}>
            <option value="">My whole collection</option>
            {owned.data?.map((p) => <option key={p.key} value={p.key}>{p.name}</option>)}
          </select>
        </label>
      </div>
      <ErrorNote error={error} />
      {!loading && data?.length === 0 && (
        <Empty title="No picks yet">
          <p>Picks come from the perfumes linked on your bottles' pages. Add a perfume to your collection{seedName ? "" : " first"} and they appear here.</p>
        </Empty>
      )}
      <ol className="recs">
        {data?.map((r, i) => <RecRow key={r.key} r={r} rank={i + 1} />)}
      </ol>
    </>
  );
}

function RecRow({ r, rank }: { r: Rec; rank: number }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string>();
  const run = async (label: string, fn: () => Promise<unknown>) => {
    setErr(undefined);
    setBusy(label);
    try {
      await fn();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(null);
    }
  };
  const fetchIt = (status: Status) =>
    run(status ? "Saving…" : "Fetching…", async () => follow(await api<Job>("/add", { body: { url: r.url, status } }), (j) => j.step && setBusy(j.step)));
  const wishlist = () =>
    r.fetched ? run("Saving…", () => api(`/shelf/${enc(r.key)}`, { method: "PATCH", body: { status: "wishlist" } }).then(bumpData)) : fetchIt("wishlist");

  return (
    <li className="rec">
      <span className="rec-rank" aria-label={`Rank ${rank}`}>{rank}</span>
      <Thumb image={r.image} name={r.name} />
      <div className="rec-body">
        <a className="rec-name" href={`#/p/${enc(r.key)}`}>{r.name}</a>
        <span className="rec-brand">{r.brand}</span>
        <ul className="reasons">{r.reasons.map((x) => <li key={x}>{x}</li>)}</ul>
        {busy && <p className="finder-busy"><span className="spinner" aria-hidden />{busy}</p>}
        <ErrorNote error={err} />
      </div>
      <div className="rec-actions">
        {r.fetched ? (
          <a className="btn btn-quiet" href={`#/check/${enc(r.key)}`}>Buy check</a>
        ) : (
          <button className="btn btn-quiet" onClick={() => fetchIt(null)} disabled={!!busy}>Fetch details</button>
        )}
        {r.status === "wishlist" ? <span className="muted">On your wishlist</span> : (
          <button className="btn btn-quiet" onClick={wishlist} disabled={!!busy}>Add to wishlist</button>
        )}
      </div>
    </li>
  );
}
