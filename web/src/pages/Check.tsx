import { useState } from "react";
import { go } from "../App";
import { api, bumpData, enc, useApi, type Match, type Verdict } from "../api";
import { ErrorNote, Finder, Score, Strip } from "../components";
import { listJoin, SLOT_LABEL } from "../look";

const VERDICT_TEXT: Record<Verdict["verdict"], { word: string; tone: string }> = {
  redundant: { word: "You have this covered", tone: "warn" },
  "fills a gap": { word: "This fills a gap", tone: "good" },
  "adds variety": { word: "This adds variety", tone: "neutral" },
};

export function CheckPage({ perfumeKey }: { perfumeKey?: string }) {
  return (
    <>
      <header className="page-head">
        <h1>Should I buy it?</h1>
        <p className="lede">Name a perfume you're eyeing. It's compared with every bottle you own, reason by reason.</p>
      </header>
      <Finder intent="check" onDone={(key) => go(`/check/${enc(key)}`)} autoFocus={!perfumeKey} />
      {perfumeKey && <Result perfumeKey={perfumeKey} />}
    </>
  );
}

function Result({ perfumeKey }: { perfumeKey: string }) {
  const { data: v, error } = useApi<Verdict>(`/perfumes/${enc(perfumeKey)}/check`);
  const [saveError, setSaveError] = useState<string>();
  if (error) return <ErrorNote error={error} />;
  if (!v) return <p className="muted">Comparing…</p>;
  const c = v.candidate;
  const tone = VERDICT_TEXT[v.verdict];
  const save = (status: "owned" | "wishlist") =>
    api(`/shelf/${enc(c.key)}`, { method: "PATCH", body: { status } }).then(bumpData).catch((e) => setSaveError(e.message));
  const adds = [...v.adds.slots.map((s) => SLOT_LABEL[s].toLowerCase()), ...v.adds.accords];

  return (
    <section className="verdict" aria-labelledby="verdict-word">
      <div className="verdict-head">
        <Strip accords={c.accords} width={34} height={230} />
        <div>
          <p className="verdict-of">
            <a href={`#/p/${enc(c.key)}`}>{c.name}</a> by {c.brand}
          </p>
          <h2 id="verdict-word" className={`verdict-word tone-${tone.tone}`}>
            <VerdictIcon tone={tone.tone} />
            {tone.word}
          </h2>
          <p className="verdict-headline">{v.headline}</p>
          {adds.length > 0 && <p className="verdict-adds">It brings {listJoin(adds)} to your shelf.</p>}
          <div className="actions">
            {c.status === "owned" ? (
              <span className="muted">Already in your collection.</span>
            ) : (
              <>
                <button className="btn btn-primary" onClick={() => save("owned")}>I bought it</button>
                {c.status !== "wishlist" && <button className="btn btn-quiet" onClick={() => save("wishlist")}>Add to wishlist</button>}
              </>
            )}
          </div>
          <ErrorNote error={saveError} />
        </div>
      </div>
      {v.matches.length > 0 && (
        <>
          <h3 className="section-title">Against your collection</h3>
          <ol className="matches">
            {v.matches.map((m) => <MatchRow key={m.key} m={m} />)}
          </ol>
        </>
      )}
    </section>
  );
}

function VerdictIcon({ tone }: { tone: string }) {
  // Status never rides on colour alone: each verdict has its own mark.
  const d = tone === "good" ? "M4 10l4 4 8-9" : tone === "warn" ? "M10 4v8M10 15.5v.5" : "M10 4v12M4 10h12";
  return (
    <svg className="verdict-icon" viewBox="0 0 20 20" width="26" height="26" aria-hidden>
      <path d={d} fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function MatchRow({ m }: { m: Match }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="match">
      <div className="match-main">
        <a className="match-name" href={`#/p/${enc(m.key)}`}>{m.name}</a>
        <span className="match-brand">{m.brand}</span>
        <Score value={m.score} />
      </div>
      <ul className="reasons">
        {m.reasons.map((r) => <li key={r}>{r}</li>)}
      </ul>
      <button className="btn-link" onClick={() => setOpen(!open)} aria-expanded={open}>
        {open ? "Hide the maths" : "Show the maths"}
      </button>
      {open && (
        <table className="parts">
          <caption className="sr-only">How the {m.score}% is made</caption>
          <thead>
            <tr><th scope="col">Part</th><th scope="col">Match</th><th scope="col">Weight</th><th scope="col">Why</th></tr>
          </thead>
          <tbody>
            {m.parts.map((p) => (
              <tr key={p.name}>
                <th scope="row">{p.name}</th>
                <td>{Math.round(p.score * 100)}%</td>
                <td>{p.weight}</td>
                <td>{p.why}</td>
              </tr>
            ))}
          </tbody>
          {m.missing.length > 0 && (
            <tfoot>
              <tr><td colSpan={4}>Left out for lack of data: {listJoin(m.missing)}. The other weights are scaled up to fill in.</td></tr>
            </tfoot>
          )}
        </table>
      )}
    </li>
  );
}
