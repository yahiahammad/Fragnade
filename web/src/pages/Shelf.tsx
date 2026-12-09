import { useMemo, useState } from "react";
import { go } from "../App";
import { useApi, enc, type Card } from "../api";
import { Empty, ErrorNote, Finder, Strip, Thumb } from "../components";
import { Icon } from "../icons";
import { groupColor, groupLabel } from "../look";

export function ShelfPage({ status }: { status: "owned" | "wishlist" }) {
  const { data, error, loading } = useApi<Card[]>(`/collection?status=${status}`);
  const [filter, setFilter] = useState("all");
  const [sort, setSort] = useState("recent");
  const [layout, setLayout] = useState<"grid" | "list">("grid");
  const [text, setText] = useState("");
  const [suggestion, setSuggestion] = useState("");
  const owned = status === "owned";
  const groups = [...new Set((data ?? []).map((p) => p.accords[0]?.group).filter(Boolean))];
  const brands = new Set((data ?? []).map((p) => p.brand)).size;
  const visible = useMemo(() => {
    const rows = (data ?? []).filter((p) => (filter === "all" || p.accords[0]?.group === filter) && `${p.name} ${p.brand} ${(p.tags ?? []).join(" ")}`.toLowerCase().includes(text.toLowerCase()));
    if (sort === "name") rows.sort((a, b) => a.name.localeCompare(b.name));
    if (sort === "rating") rows.sort((a, b) => (b.rating ?? 0) - (a.rating ?? 0));
    if (sort === "worn") rows.sort((a, b) => (b.wear_count ?? 0) - (a.wear_count ?? 0));
    return rows;
  }, [data, filter, sort, text]);
  const focusSearch = () => document.querySelector<HTMLInputElement>('[aria-label="Perfume name or link"]')?.focus();

  return <>
    <div className="page-context"><span>Your fragrance wardrobe</span><span className="private-badge"><Icon name="lock" size={13} />Private collection</span></div>
    <header className="page-head shelf-head">
      <div><h1>{owned ? "Your collection" : "Your wishlist"}<span className="title-period">.</span></h1>
        <p className="lede">{owned ? "The familiar favourites. The unexpected finds. All yours." : "A place for the ones you keep thinking about."}</p></div>
      <a className="btn btn-quiet head-shortcut" href={owned ? "#/today" : "#/check"}><Icon name={owned ? "sun" : "compare"} size={17} />{owned ? "What to wear?" : "Compare before you buy"}</a>
    </header>
    <section className="search-panel" aria-label="Add a fragrance">
      <div className="search-panel-heading"><h2>{owned ? "Make room for another favourite" : "Something on your mind?"}</h2><span>One search. Both sources.</span></div>
      <Finder intent={status} onDone={(key) => go(`/p/${enc(key)}`)} suggestion={suggestion} />
    </section>
    <ErrorNote error={error} />
    {loading && !data && <div className="shelf-loading" role="status"><span className="spinner" />Opening your collection…</div>}
    {!loading && data?.length === 0 && <section className="shelf-empty">
      <BottleLineup />
      <h2>{owned ? "Every collection starts with a favourite." : "Some fragrances stay on your mind."}</h2>
      <p>{owned ? "Add your first bottle. We’ll bring together its notes, accords and ratings, and help you discover what belongs beside it." : "Save a fragrance here and find out what it would add to your collection before you buy."}</p>
      <button className="btn btn-primary" onClick={focusSearch}><Icon name="plus" size={17} />{owned ? "Find your first fragrance" : "Find a fragrance"}</button>
      <div className="empty-examples"><span>Try a search</span>{["Dior Sauvage", "Tom Ford Oud Wood", "Parfums de Marly Layton"].map((example) => <button className="example-query" key={example} onClick={() => { setSuggestion(example); focusSearch(); }}>{example}</button>)}</div>
    </section>}
    {!!data?.length && <>
      <div className="shelf-summary"><h2>{data.length} fragrance{data.length === 1 ? "" : "s"}<span>from {brands} {brands === 1 ? "house" : "houses"}</span></h2><div className="view-switch" role="group" aria-label="Collection view">
        {(["grid", "list"] as const).map((view) => <button key={view} aria-label={`${view === "grid" ? "Grid" : "List"} view`} aria-pressed={layout === view} onClick={() => setLayout(view)}><Icon name={view} size={17} /></button>)}
      </div></div>
      <div className="collection-tools">
        <div className="filter-chips" role="group" aria-label="Filter by leading accord family"><button aria-pressed={filter === "all"} onClick={() => setFilter("all")}>All fragrances</button>{groups.map((g) => <button key={g} aria-pressed={filter === g} onClick={() => setFilter(g)}><span className="swatch" style={{ background: groupColor(g) }} />{groupLabel(g)}</button>)}</div>
        <div className="shelf-controls"><label className="shelf-search"><Icon name="search" size={16} /><input aria-label="Filter your collection" placeholder="Filter your shelf" value={text} onChange={(e) => setText(e.target.value)} /></label><select aria-label="Sort collection" value={sort} onChange={(e) => setSort(e.target.value)}><option value="recent">Recently added</option><option value="name">Name A–Z</option><option value="rating">Highest rated</option><option value="worn">Most worn</option></select></div>
      </div>
      {!visible.length && <Empty title="No fragrances match"><p>Try another name or accord family.</p><button className="btn btn-quiet" onClick={() => { setFilter("all"); setText(""); }}>Clear filters</button></Empty>}
      <ul className={`collection-grid collection-${layout}`}>{visible.map((p) => <li key={p.key}><FragranceCard p={p} /></li>)}</ul>
    </>}
    <footer className="shelf-footer"><span className="brand-mark small" aria-hidden><span /><span /><span /></span><span>A little more understanding in every bottle.</span><a href="#/insights">Explore your scent profile<Icon name="arrow" size={15} /></a></footer>
  </>;
}

function FragranceCard({ p }: { p: Card }) {
  return <a className="fragrance-card" href={`#/p/${enc(p.key)}`}>
    <div className="fragrance-stage"><Thumb image={p.image} name={p.name} size={156} /><span className="card-strip"><Strip accords={p.accords} height={105} width={15} /></span>{p.rating != null && <span className="card-rating">★ {p.rating}</span>}</div>
    <div className="fragrance-body"><span className="rack-brand">{p.brand}</span><h3>{p.name}</h3>
      <div className="accord-chips">{p.accords.slice(0, 3).map((a) => <span key={a.name}><span style={{ background: groupColor(a.group) }} />{a.name}</span>)}</div>
      <div className="card-bottom"><span>{p.bottle_ml ? `${p.bottle_ml} ml` : p.year ?? "Fragrance"}{p.fill_pct != null ? ` / ${Math.round(p.fill_pct)}% left` : ""}</span><span className="card-sources" title={[p.has_fragrantica && "Fragrantica", p.has_parfumo && "Parfumo"].filter(Boolean).join(" and ")}>{p.has_fragrantica && <span>F</span>}{p.has_parfumo && <span>P</span>}</span></div>
      {(p.parfumo_suggest || p.fragrantica_suggest) && <span className="rack-flag">Source match needs confirmation</span>}
      {p.wear_count ? <span className="card-worn">Worn {p.wear_count} {p.wear_count === 1 ? "time" : "times"}</span> : null}
    </div>
  </a>;
}

function BottleLineup() {
  return <div className="bottle-lineup" aria-hidden="true"><svg viewBox="0 0 500 200" fill="none">
    <ellipse cx="250" cy="180" rx="193" ry="10" fill="currentColor" opacity=".06" />
    <g><rect x="102" y="36" width="32" height="29" rx="3" fill="#8e9c8a" /><rect x="87" y="65" width="62" height="105" rx="12" fill="#6b8879" fillOpacity=".18" stroke="#7d9c8b" strokeOpacity=".45" /><path d="M94 95h48v62a7 7 0 0 1-7 7h-34a7 7 0 0 1-7-7Z" fill="#8baa94" fillOpacity=".18" /><rect x="99" y="107" width="38" height="31" rx="1" fill="#cbd2bd" fillOpacity=".62" /></g>
    <g><rect x="224" y="17" width="54" height="39" rx="4" fill="#b1b5a0" /><path d="M231 56h40v12h-40Z" fill="#a4ac95" fillOpacity=".5" /><rect x="196" y="68" width="110" height="110" rx="10" fill="#a0af9c" fillOpacity=".14" stroke="#aab79e" strokeOpacity=".65" /><rect x="204" y="99" width="94" height="70" rx="5" fill="#a6b897" fillOpacity=".18" /><rect x="216" y="105" width="70" height="44" rx="2" fill="#e6e7d8" /><path d="M235 120h32m-24 8h16m-19 8h22" stroke="#536557" strokeWidth="1.3" /></g>
    <g><rect x="356" y="45" width="30" height="29" rx="2" fill="#c5ad87" /><rect x="341" y="74" width="60" height="96" rx="5" fill="#baa17e" fillOpacity=".15" stroke="#b9a282" strokeOpacity=".45" /><rect x="347" y="105" width="48" height="59" rx="2" fill="#c3a473" fillOpacity=".2" /><rect x="353" y="109" width="36" height="31" fill="#d7ceb7" fillOpacity=".65" /></g>
    <path d="M56 180h390" stroke="currentColor" strokeOpacity=".16" />
  </svg></div>;
}
