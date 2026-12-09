import { enc, useApi, type Card } from "../api";
import { Empty, ErrorNote, Strip } from "../components";

type Pair = { a: { key: string; name: string; brand: string }; b: { key: string; name: string; brand: string }; score: number; similarity: number; why: string; tip: string };

export function LayeringPage() {
  const { data, error } = useApi<Pair[]>("/layering");
  const owned = useApi<Card[]>("/collection?status=owned");
  const strips = Object.fromEntries((owned.data ?? []).map((p) => [p.key, p.accords]));
  return (
    <>
      <header className="page-head">
        <h1>Layering ideas</h1>
        <p className="lede">Pairs from your own shelf whose characters complete each other. Near-twins are left out: they'd only get louder.</p>
      </header>
      <ErrorNote error={error} />
      {data?.length === 0 && <Empty title="No pairs yet"><p>Layering needs at least two perfumes with different characters in your collection.</p></Empty>}
      <ol className="pairs">
        {data?.map((p) => (
          <li key={`${p.a.key}-${p.b.key}`} className="pair">
            <div className="pair-strips" aria-hidden>
              <Strip accords={strips[p.a.key] ?? []} width={20} height={120} />
              <Strip accords={strips[p.b.key] ?? []} width={20} height={120} />
            </div>
            <div>
              <h2 className="pair-names">
                <a href={`#/p/${enc(p.a.key)}`}>{p.a.name}</a> <span className="pair-plus">with</span> <a href={`#/p/${enc(p.b.key)}`}>{p.b.name}</a>
              </h2>
              <p>{p.why}</p>
              <p className="muted">{p.tip}</p>
            </div>
          </li>
        ))}
      </ol>
    </>
  );
}
