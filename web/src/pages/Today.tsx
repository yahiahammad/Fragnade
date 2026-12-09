import { useState } from "react";
import { api, bumpData, enc, useApi } from "../api";
import { Empty, ErrorNote, Thumb } from "../components";
import { SLOT_LABEL } from "../look";

type Pick = { key: string; name: string; brand: string; score: number; reasons: string[]; image: string | null };
type Today = { season: string; time: string; picks: Pick[] };
type Wear = { id: number; key: string; name: string; brand: string; worn_on: string; occasion: string | null };

const OCCASIONS = [
  { id: "", label: "No plans" }, { id: "office", label: "Work" }, { id: "date", label: "A date" },
  { id: "evening", label: "Evening out" }, { id: "sport", label: "Gym or sport" }, { id: "casual", label: "Casual day" },
];

export function TodayPage() {
  const [occasion, setOccasion] = useState("");
  const [season, setSeason] = useState("");
  const [time, setTime] = useState("");
  const [weather, setWeather] = useState<{ temp: number; lat: number } | null>(null);
  const [weatherMsg, setWeatherMsg] = useState<string>();
  const q = new URLSearchParams();
  if (occasion) q.set("occasion", occasion);
  if (season) q.set("season", season);
  if (time) q.set("time", time);
  if (weather) {
    q.set("temp", String(weather.temp));
    q.set("lat", String(weather.lat));
  }
  const { data, error } = useApi<Today>(`/today?${q}`);
  const log = useApi<Wear[]>("/wears?limit=14");
  const [msg, setMsg] = useState<string>();

  const useWeather = () => {
    if (!navigator.geolocation) {
      setWeatherMsg("Location is unavailable in this browser or over this connection. Picks use the season only.");
      return;
    }
    setWeatherMsg("Asking your browser for your location…");
    navigator.geolocation.getCurrentPosition(
      async ({ coords }) => {
        try {
          // Open-Meteo: free, no key. Only rounded coordinates leave the machine.
          const lat = Math.round(coords.latitude * 10) / 10, lon = Math.round(coords.longitude * 10) / 10;
          const r = await fetch(`https://api.open-meteo.com/v1/forecast?latitude=${lat}&longitude=${lon}&current=temperature_2m`);
          const j = await r.json();
          setWeather({ temp: Math.round(j.current.temperature_2m), lat });
          setWeatherMsg(undefined);
        } catch {
          setWeatherMsg("Couldn't reach Open-Meteo. Picks use the season only.");
        }
      },
      () => setWeatherMsg("Location wasn't shared. Picks use the season only."),
    );
  };

  const wear = (p: Pick) =>
    api("/wears", { body: { key: p.key, occasion: occasion || null } }).then(() => { setMsg(`Logged ${p.name} for today.`); bumpData(); })
      .catch((e) => setMsg(e.message));

  const [top, ...rest] = data?.picks ?? [];
  return (
    <>
      <header className="page-head">
        <h1>What to wear today</h1>
        <p className="lede">
          {data ? `It's ${data.season}, ${data.time === "day" ? "daytime" : "evening"}${weather ? `, ${weather.temp}°C outside` : ""}.` : " "}
          {" "}Picks weigh the season, the hour, your plans and what you wore lately.
        </p>
      </header>
      <div className="toolbar">
        <div className="segmented" role="radiogroup" aria-label="Plans">
          {OCCASIONS.map((o) => (
            <button key={o.id} role="radio" aria-checked={occasion === o.id} onClick={() => setOccasion(o.id)}>{o.label}</button>
          ))}
        </div>
      </div>
      <div className="toolbar">
        <label className="select"><span>Season</span>
          <select value={season} onChange={(e) => setSeason(e.target.value)}>
            <option value="">Today's</option>
            {["winter", "spring", "summer", "fall"].map((s) => <option key={s} value={s}>{SLOT_LABEL[s]}</option>)}
          </select>
        </label>
        <label className="select"><span>Time</span>
          <select value={time} onChange={(e) => setTime(e.target.value)}>
            <option value="">Right now</option><option value="day">Day</option><option value="night">Night</option>
          </select>
        </label>
        {weather ? <button className="btn-link" onClick={() => setWeather(null)}>Ignore the weather</button>
          : <button className="btn btn-quiet" onClick={useWeather}>Use my local weather</button>}
        {weatherMsg && <span className="muted">{weatherMsg}</span>}
      </div>
      <ErrorNote error={error} />
      {msg && <p className="muted" role="status">{msg}</p>}
      {data && !top && <Empty title="Nothing to pick from"><p>Add the perfumes you own to your collection and today's picks appear here.</p></Empty>}
      {top && (
        <section className="today-top">
          <Thumb image={top.image} name={top.name} size={120} />
          <div>
            <p className="perfume-brand">{top.brand}</p>
            <h2 className="today-name"><a href={`#/p/${enc(top.key)}`}>{top.name}</a></h2>
            <ul className="reasons">{top.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
            <button className="btn btn-primary" onClick={() => wear(top)}>Wear it today</button>
          </div>
        </section>
      )}
      {rest.length > 0 && (
        <>
          <h3 className="section-title">Also good</h3>
          <ol className="today-rest" start={2}>
            {rest.slice(0, 5).map((p) => (
              <li key={p.key}>
                <a href={`#/p/${enc(p.key)}`}>{p.name}</a> <span className="muted">{p.brand}</span>
                {p.reasons.length > 0 && <span className="muted">. {p.reasons.join(" ")}</span>}
                <button className="btn-link" onClick={() => wear(p)}>Wear this</button>
              </li>
            ))}
          </ol>
        </>
      )}
      {log.data && log.data.length > 0 && (
        <>
          <h3 className="section-title">Recently worn</h3>
          <ul className="plain wear-log">
            {log.data.map((w) => (
              <li key={w.id}>
                <span>{w.worn_on}</span> <a href={`#/p/${enc(w.key)}`}>{w.name}</a>{w.occasion ? <span className="muted">, {w.occasion}</span> : null}
                <button className="btn-link" aria-label={`Remove ${w.name} on ${w.worn_on}`}
                  onClick={() => api(`/wears/${w.id}`, { method: "DELETE" }).then(bumpData).catch((e) => setMsg(e.message))}>Remove</button>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}
