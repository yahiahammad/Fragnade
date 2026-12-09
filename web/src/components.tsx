import { useId, useState, type ReactNode } from "react";
import { dismissJob, useJobs, type Accord } from "./api";
import { groupColor, groupLabel, GROUPS } from "./look";

/** A paper smelling strip dipped in the perfume: bands of accord colour from the tip up. */
export function Strip({ accords, width = 22, height = 150, label }: { accords: Accord[]; width?: number; height?: number; label?: string }) {
  const id = useId().replace(/:/g, "");
  const tip = width * 0.9;
  const dip = (height - tip) * 0.72 + tip;
  const total = accords.reduce((s, a) => s + a.strength, 0) || 1;
  const gap = accords.length > 1 ? 2 : 0;
  const usable = dip - gap * (accords.length - 1);
  let y = height;
  const bands = accords.map((a) => {
    const h = (a.strength / total) * usable;
    y -= h;
    const band = { ...a, y, h };
    y -= gap;
    return band;
  });
  const shape = `M0 2 Q0 0 2 0 H${width - 2} Q${width} 0 ${width} 2 V${height - tip} L${width / 2} ${height} L0 ${height - tip} Z`;
  const aria = label ?? (accords.length ? `Accords: ${accords.map((a) => `${a.name} ${Math.round(a.strength * 100)}%`).join(", ")}` : "No accord data");
  return (
    <svg className="strip" width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={aria}>
      <defs>
        <clipPath id={`s${id}`}>
          <path d={shape} />
        </clipPath>
      </defs>
      <path d={shape} fill="var(--paper)" />
      <g clipPath={`url(#s${id})`}>
        {bands.map((b) => (
          <rect key={b.name} x={0} y={b.y} width={width} height={Math.max(b.h, 1)} fill={groupColor(b.group)}>
            <title>{`${b.name} · ${Math.round(b.strength * 100)}%`}</title>
          </rect>
        ))}
      </g>
    </svg>
  );
}

export function AccordBars({ accords, max }: { accords: { name: string; value: number; group: string }[]; max?: number }) {
  const top = max ?? Math.max(...accords.map((a) => a.value), 0.0001);
  return (
    <ul className="bars">
      {accords.map((a) => (
        <li key={a.name} title={`${a.name}: ${groupLabel(a.group)}`}>
          <span className="bars-label">{a.name}</span>
          <span className="bars-track">
            <span className="bars-fill" style={{ width: `${(a.value / top) * 100}%`, background: groupColor(a.group) }} />
          </span>
          <span className="bars-value">{Math.round(a.value * 100)}</span>
        </li>
      ))}
    </ul>
  );
}

export function GroupLegend({ only }: { only?: string[] }) {
  return (
    <ul className="legend" aria-label="Accord colour groups">
      {GROUPS.filter((g) => !only || only.includes(g.id)).map((g) => (
        <li key={g.id}>
          <span className="swatch" style={{ background: g.color }} />
          {g.label}
        </li>
      ))}
    </ul>
  );
}

export function Stars({ value, onChange }: { value?: number | null; onChange?: (v: number | null) => void }) {
  const v = value ?? 0;
  if (!onChange) return v ? <span className="stars" aria-label={`Your rating: ${v} of 5`}>{"★".repeat(Math.round(v))}</span> : null;
  return (
    <span className="stars stars-edit" role="radiogroup" aria-label="Your rating">
      {[1, 2, 3, 4, 5].map((n) => (
        <button key={n} type="button" role="radio" aria-checked={Math.round(v) === n} aria-label={`${n} star${n > 1 ? "s" : ""}`}
          className={n <= v ? "on" : ""} onClick={() => onChange(Math.round(v) === n ? null : n)}>★</button>
      ))}
    </span>
  );
}

export function Thumb({ image, name, size = 56 }: { image?: string | null; name: string; size?: number }) {
  const [broken, setBroken] = useState(false);
  if (!image || broken)
    return <span className="thumb thumb-mono" style={{ width: size, height: size }} aria-hidden>{name.slice(0, 1)}</span>;
  return <img className="thumb" src={image} alt="" width={size} height={size} referrerPolicy="no-referrer" loading="lazy" onError={() => setBroken(true)} />;
}

export function Score({ value }: { value: number }) {
  return (
    <span className="score" title={`${value}% similar`}>
      <span className="score-track"><span className="score-fill" style={{ width: `${value}%` }} /></span>
      <b>{value}%</b>
    </span>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <h3>{title}</h3>
      {children}
    </div>
  );
}

export function ErrorNote({ error }: { error?: string }) {
  return error ? <p className="error" role="alert">{error}</p> : null;
}

export { Finder } from "./Finder";

export function JobTray() {
  const jobs = useJobs();
  const visible = jobs.filter((j) => j.state !== "done" || j.warning).slice(0, 4);
  if (!visible.length) return null;
  return (
    <aside className="tray" aria-live="polite" aria-label="Background fetching">
      {visible.map((j) => (
        <div key={j.id} className={`tray-item tray-${j.state}`}>
          {(j.state === "queued" || j.state === "running") && <span className="spinner" aria-hidden />}
          <div>
            <p>{j.state === "queued" ? `Waiting: ${j.label}` : j.state === "running" ? j.step ?? j.label : j.state === "error" ? `${j.label} failed` : j.label}</p>
            {j.error && <p className="tray-detail">{j.error}</p>}
            {j.warning && <p className="tray-detail">{j.warning}</p>}
          </div>
          {(j.state === "error" || j.state === "done") && (
            <button className="btn-x" onClick={() => dismissJob(j.id)} aria-label="Dismiss">×</button>
          )}
        </div>
      ))}
    </aside>
  );
}
