import { forceCenter, forceCollide, forceLink, forceManyBody, forceSimulation, type SimulationNodeDatum } from "d3-force";
import { useMemo, useState } from "react";
import { go } from "../App";
import { enc, useApi } from "../api";
import { AccordBars, Empty, ErrorNote, GroupLegend } from "../components";
import { groupColor, listJoin, SLOT_LABEL } from "../look";

type Node = { key: string; name: string; brand: string; kind: "owned" | "wishlist"; group: string };
type Insights = {
  count: number; wishlist: number; brands: number; total_ml: number; total_spent: number;
  accords: { name: string; value: number; group: string }[];
  coverage: { slot: string; share: number; count: number }[];
  families: { name: string; count: number }[];
  notes: { name: string; count: number }[];
  most_worn: { key: string; name: string; count: number }[];
  map: { nodes: Node[]; links: { source: string; target: string; score: number }[] };
};

const THIN = 0.34;

export function InsightsPage() {
  const { data: d, error } = useApi<Insights>("/insights");
  if (error) return <ErrorNote error={error} />;
  if (!d) return <p className="muted">Reading your shelf…</p>;
  if (!d.count) return (
    <>
      <header className="page-head"><h1>Insights</h1></header>
      <Empty title="Nothing to read yet"><p>Add the perfumes you own and this page maps your taste: accords, seasons, families and how your bottles relate.</p></Empty>
    </>
  );
  const thin = d.coverage.filter((c) => c.share < THIN).map((c) => SLOT_LABEL[c.slot].toLowerCase());
  const usedGroups = [...new Set(d.accords.map((a) => a.group))];
  const maxSlot = Math.max(...d.coverage.map((c) => c.count), 1);
  return (
    <>
      <header className="page-head">
        <h1>Insights</h1>
        <p className="lede">
          {d.count} perfume{d.count > 1 ? "s" : ""} from {d.brands} brand{d.brands > 1 ? "s" : ""}
          {d.total_ml ? `, ${Math.round(d.total_ml)} ml in all` : ""}
          {d.total_spent ? `, ${Math.round(d.total_spent).toLocaleString()} spent` : ""}
          {d.wishlist ? `, and ${d.wishlist} on the wishlist` : ""}.
          {thin.length ? ` Thin spots: ${listJoin(thin)}.` : " Every season and time of day is covered."}
        </p>
      </header>

      <div className="insight-grid">
        <section className="insight-wide">
          <h2 className="section-title">Your accord profile</h2>
          <p className="fine">Average strength of each accord across your collection.</p>
          <AccordBars accords={d.accords} />
          {usedGroups.length > 1 && <GroupLegend only={usedGroups} />}
        </section>

        <section>
          <h2 className="section-title">Seasons and time of day</h2>
          <p className="fine">How many of your perfumes lean to each.</p>
          <ul className="bars">
            {d.coverage.map((c) => (
              <li key={c.slot}>
                <span className="bars-label">{SLOT_LABEL[c.slot]}</span>
                <span className="bars-track"><span className="bars-fill bars-neutral" style={{ width: `${(c.count / maxSlot) * 100}%` }} /></span>
                <span className="bars-value">{c.count}{c.share < THIN && <em className="thin"> thin</em>}</span>
              </li>
            ))}
          </ul>
        </section>

        <section>
          <h2 className="section-title">Families</h2>
          <CountBars items={d.families} />
        </section>

        <section>
          <h2 className="section-title">Notes you keep coming back to</h2>
          <CountBars items={d.notes} unit="perfume" />
        </section>

        {d.most_worn.length > 0 && (
          <section>
            <h2 className="section-title">Most worn</h2>
            <CountBars items={d.most_worn} unit="wear" />
          </section>
        )}

        {d.map.nodes.length > 1 && (
          <section className="insight-wide">
            <h2 className="section-title">How your perfumes relate</h2>
            <p className="fine">Closer means more alike. Filled dots are yours, rings are on your wishlist. Lines join pairs at least 30% alike.</p>
            <SimilarityMap nodes={d.map.nodes} links={d.map.links} />
            <GroupLegend only={[...new Set(d.map.nodes.map((n) => n.group))]} />
          </section>
        )}
      </div>
    </>
  );
}

function CountBars({ items, unit }: { items: { name: string; count: number }[]; unit?: string }) {
  const max = Math.max(...items.map((i) => i.count), 1);
  return (
    <ul className="bars">
      {items.map((i) => (
        <li key={i.name} title={unit ? `${i.count} ${unit}${i.count > 1 ? "s" : ""}` : undefined}>
          <span className="bars-label">{i.name}</span>
          <span className="bars-track"><span className="bars-fill bars-neutral" style={{ width: `${(i.count / max) * 100}%` }} /></span>
          <span className="bars-value">{i.count}</span>
        </li>
      ))}
    </ul>
  );
}

type SimNode = Node & SimulationNodeDatum;
const W = 880, H = 460;

function SimilarityMap({ nodes, links }: Pick<Insights["map"], "nodes" | "links">) {
  const [hover, setHover] = useState<SimNode | null>(null);
  // A static layout: the simulation runs to rest before first paint, so nothing drifts.
  const laid = useMemo(() => {
    const ns: SimNode[] = nodes.map((n) => ({ ...n }));
    const ls = links.map((l) => ({ ...l }));
    forceSimulation(ns)
      .force("link", forceLink<SimNode, any>(ls).id((n) => n.key).distance((l: any) => 40 + (100 - l.score) * 2.6).strength((l: any) => l.score / 140))
      .force("charge", forceManyBody().strength(-160))
      .force("collide", forceCollide(26))
      .force("center", forceCenter(W / 2, H / 2))
      .stop()
      .tick(320);
    for (const n of ns) {
      n.x = Math.max(16, Math.min(W - 16, n.x!));
      n.y = Math.max(16, Math.min(H - 16, n.y!));
    }
    return { ns, ls: ls as unknown as { source: SimNode; target: SimNode; score: number }[] };
  }, [nodes, links]);

  return (
    <div className="map">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Similarity map of ${nodes.length} perfumes`}>
        {laid.ls.map((l) => (
          <line key={`${l.source.key}-${l.target.key}`} x1={l.source.x} y1={l.source.y} x2={l.target.x} y2={l.target.y}
            stroke="var(--ink-3)" strokeOpacity={0.15 + (l.score / 100) * 0.6} strokeWidth={l.score >= 75 ? 2 : 1} />
        ))}
        {laid.ns.map((n) => (
          <g key={n.key} transform={`translate(${n.x},${n.y})`} className="map-node" tabIndex={0} role="link"
            aria-label={`${n.name} by ${n.brand}${n.kind === "wishlist" ? ", on your wishlist" : ""}`}
            onMouseEnter={() => setHover(n)} onMouseLeave={() => setHover(null)} onFocus={() => setHover(n)} onBlur={() => setHover(null)}
            onClick={() => go(`/p/${enc(n.key)}`)} onKeyDown={(e) => e.key === "Enter" && go(`/p/${enc(n.key)}`)}>
            <circle r={16} fill="transparent" />
            {n.kind === "owned"
              ? <circle r={8} fill={groupColor(n.group)} stroke="var(--bg)" strokeWidth={2} />
              : <circle r={7} fill="var(--bg)" stroke={groupColor(n.group)} strokeWidth={2.5} />}
            {n.kind === "owned" && <text x={12} y={4} className="map-label">{n.name}</text>}
          </g>
        ))}
      </svg>
      {hover && (
        <div className="map-tip" style={{ left: `${(hover.x! / W) * 100}%`, top: `${(hover.y! / H) * 100}%` }}>
          <b>{hover.name}</b> {hover.brand}
          <br />
          {links.filter((l) => l.source === hover.key || l.target === hover.key).length} close neighbours
        </div>
      )}
    </div>
  );
}
