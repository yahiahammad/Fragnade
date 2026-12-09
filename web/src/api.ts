import { useCallback, useEffect, useState, useSyncExternalStore } from "react";

export type Group = "fresh" | "aquatic" | "warm" | "woody" | "floral" | "musky" | "other";
export type Accord = { name: string; strength: number; group: Group };
export type Status = "owned" | "wishlist" | null;

export type Card = {
  key: string; name: string; brand: string; url: string; source: string; image?: string | null;
  year?: number | null; family?: string | null; gender?: string | null; accords: Accord[];
  longevity: number | null; sillage: number | null; leans: string[]; origin?: string | null;
  status: Status; rating?: number | null; parfumo_suggest?: { url: string; name: string; confidence: number } | null;
  has_parfumo?: boolean; bottle_ml?: number | null; fill_pct?: number | null; price?: number | null;
  has_fragrantica?: boolean; fragrantica_suggest?: { url: string; name: string; confidence: number } | null;
  currency?: string | null; purchased_on?: string | null; tags?: string[]; note?: string | null;
  last_worn?: string | null; wear_count?: number;
};

export type Part = { name: string; score: number; weight: number; why: string };
export type Match = { key: string; name: string; brand: string; score: number; parts: Part[]; reasons: string[]; missing: string[] };
export type Verdict = {
  verdict: "redundant" | "fills a gap" | "adds variety"; headline: string; matches: Match[];
  adds: { slots: string[]; accords: string[] }; candidate: Card;
};

export type Job = {
  id: number; label: string; state: "queued" | "running" | "done" | "error"; step: string | null;
  result: any; error: string | null; warning?: string;
};

export type FindResult = {
  matches: { key: string; name: string; brand: string; url: string; source: string; fetched: number; status: Status; match: number }[];
  brand: string; brand_known?: boolean; lookup_ready?: boolean; warnings?: string[]; discovery_used?: boolean;
};

export type Sources = { fragrantica_enabled: boolean; discovery_enabled: boolean; discovery_mode?: "account" | "keyless" | "off"; discovery_usage?: { used: number; limit: number } };

export class ApiError extends Error {}

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown; form?: FormData } = {}): Promise<T> {
  const headers: Record<string, string> = { "X-Fragnade": "1" };
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  const res = await fetch(`/api${path}`, { method: opts.method ?? (body ? "POST" : "GET"), headers, body });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data?.detail;
    throw new ApiError(typeof d === "string" ? d : Array.isArray(d) ? d.map((x: any) => x.msg).join("; ") : `Request failed (${res.status})`);
  }
  return data as T;
}

export const enc = encodeURIComponent;

// ---- jobs: a tiny shared store so the tray and any waiting component see the same state ----

let jobs: Job[] = [];
const listeners = new Set<() => void>();
let version = 0; // bumps whenever a job finishes, so views refetch
const emit = () => listeners.forEach((l) => l());

function upsert(job: Job) {
  jobs = [job, ...jobs.filter((j) => j.id !== job.id)].slice(0, 8);
  emit();
}

export function dismissJob(id: number) {
  jobs = jobs.filter((j) => j.id !== id);
  emit();
}

/** Follow a queued job until it finishes. Resolves with the finished job; rejects on error. */
export async function follow(job: Job, onStep?: (j: Job) => void): Promise<Job> {
  upsert(job);
  let j = job;
  try {
    while (j.state === "queued" || j.state === "running") {
      await new Promise((r) => setTimeout(r, 700));
      j = await api<Job>(`/jobs/${j.id}`);
      upsert(j);
      onStep?.(j);
    }
  } catch (e) {
    // Polling can fail independently of the worker. Don't leave its last
    // queued/running snapshot spinning in the tray forever.
    j = { ...j, state: "error", error: String(e instanceof Error ? e.message : e) };
    upsert(j);
  }
  version++;
  emit();
  if (j.state === "error") throw new ApiError(j.error ?? "That didn't work.");
  return j;
}

export function bumpData() {
  version++;
  emit();
}

const subscribe = (l: () => void) => (listeners.add(l), () => void listeners.delete(l));
export const useJobs = () => useSyncExternalStore(subscribe, () => jobs);
export const useDataVersion = () => useSyncExternalStore(subscribe, () => version);

/** GET a path and refetch when it changes or any job finishes. */
export function useApi<T>(path: string | null) {
  const v = useDataVersion();
  const [state, setState] = useState<{ path: string | null; data?: T; error?: string; loading: boolean }>({ path, loading: !!path });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) { setState({ path, loading: false }); return; }
    let live = true;
    setState((s) => ({ ...(s.path === path ? s : {}), path, loading: true }));
    api<T>(path)
      .then((data) => live && setState({ path, data, loading: false }))
      .catch((e) => live && setState({ path, error: String(e.message ?? e), loading: false }));
    return () => {
      live = false;
    };
  }, [path, v, tick]);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { ...(state.path === path ? state : { data: undefined, error: undefined, loading: !!path }), reload };
}
