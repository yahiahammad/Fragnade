import { useEffect, useState } from "react";
import { JobTray } from "./components";
import { CheckPage } from "./pages/Check";
import { ForYouPage } from "./pages/ForYou";
import { InsightsPage } from "./pages/Insights";
import { LayeringPage } from "./pages/Layering";
import { PerfumePage } from "./pages/Perfume";
import { ShelfPage } from "./pages/Shelf";
import { TodayPage } from "./pages/Today";
import { Icon, type IconName } from "./icons";

export const go = (path: string) => {
  window.location.hash = path;
};

function useRoute() {
  const read = () => window.location.hash.replace(/^#/, "") || "/";
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const on = () => {
      setRoute(read());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}

const NAV: { path: string; label: string; icon: IconName }[] = [
  { path: "/", label: "Collection", icon: "collection" },
  { path: "/wishlist", label: "Wishlist", icon: "heart" },
  { path: "/check", label: "Should I buy it?", icon: "compare" },
  { path: "/for-you", label: "For you", icon: "spark" },
  { path: "/today", label: "Wear today", icon: "sun" },
  { path: "/layering", label: "Layering", icon: "layers" },
  { path: "/insights", label: "Insights", icon: "insights" },
];

export default function App() {
  const route = useRoute();
  const [path, query = ""] = route.split("?");
  const params = new URLSearchParams(query);
  const [, first, ...rest] = path.split("/");
  let arg: string | undefined;
  let malformed = false;
  try { arg = rest.length ? decodeURIComponent(rest.join("/")) : undefined; }
  catch { malformed = true; }
  const notFound = <p>That page doesn't exist. <a href="#/">Go to your collection</a>.</p>;

  let page;
  switch (malformed ? "not-found" : first) {
    case "":
      page = <ShelfPage key="owned" status="owned" />;
      break;
    case "wishlist":
      page = <ShelfPage key="wishlist" status="wishlist" />;
      break;
    case "p":
      page = arg ? <PerfumePage key={arg} perfumeKey={arg} /> : notFound;
      break;
    case "check":
      page = <CheckPage key={arg ?? "none"} perfumeKey={arg} />;
      break;
    case "for-you":
      page = <ForYouPage seed={params.get("seed") ?? undefined} />;
      break;
    case "today":
      page = <TodayPage />;
      break;
    case "layering":
      page = <LayeringPage />;
      break;
    case "insights":
      page = <InsightsPage />;
      break;
    default:
      page = notFound;
  }
  const active = "/" + (first === "p" ? "" : first);

  return (
    <div className="shell">
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById("main")?.focus(); }}>Skip to content</a>
      <nav className="rail" aria-label="Sections">
        <a className="wordmark" href="#/" aria-label="Fragnade home"><span className="brand-mark" aria-hidden><span /><span /><span /></span>fragnade<span className="brand-period">.</span></a>
        <p className="rail-tagline">A shelf of your own.</p>
        <ul>
          {NAV.map((n) => (
            <li key={n.path}>
              <a href={`#${n.path}`} aria-current={active === n.path ? "page" : undefined}><Icon name={n.icon} /><span>{n.label}</span>{active === n.path && <span className="nav-dot" />}</a>
            </li>
          ))}
        </ul>
        <div className="rail-foot"><Icon name="lock" size={17} /><div><strong>Yours, privately.</strong><p>Your collection stays<br />on this computer.</p></div></div>
      </nav>
      <main id="main" tabIndex={-1}>{page}</main>
      <JobTray />
    </div>
  );
}
