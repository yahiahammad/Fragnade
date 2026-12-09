import type { Group } from "./api";

// Accord groups -> categorical hues. Validated with the dataviz palette checker on the
// app surface (#13201F): lightness band, chroma floor, CVD and normal-vision separation pass
// in this order. Order matters for adjacency: keep it.
export const GROUPS: { id: Group; label: string; color: string }[] = [
  { id: "fresh", label: "Fresh & aromatic", color: "#00a888" },
  { id: "warm", label: "Warm & sweet", color: "#e76624" },
  { id: "musky", label: "Musky & powdery", color: "#9887ef" },
  { id: "woody", label: "Woody & earthy", color: "#d28e05" },
  { id: "floral", label: "Floral & fruity", color: "#e24d8b" },
  { id: "aquatic", label: "Aquatic", color: "#338ced" },
];
export const OTHER = "#6f7f7b";

export const groupColor = (g: Group | string) => GROUPS.find((x) => x.id === g)?.color ?? OTHER;
export const groupLabel = (g: Group | string) => GROUPS.find((x) => x.id === g)?.label ?? "Other";

export const SLOT_LABEL: Record<string, string> = {
  winter: "Winter", spring: "Spring", summer: "Summer", fall: "Fall", day: "Day", night: "Night",
};

export function listJoin(items: string[], word = "and") {
  if (items.length <= 1) return items[0] ?? "";
  return `${items.slice(0, -1).join(", ")} ${word} ${items[items.length - 1]}`;
}

/** "Leans all year, day and night" rather than listing all four seasons. */
export function describeLeans(leans: string[]) {
  const seasons = ["winter", "spring", "summer", "fall"];
  const parts = seasons.every((s) => leans.includes(s))
    ? ["all year", ...leans.filter((s) => !seasons.includes(s))]
    : leans;
  return `Leans ${listJoin(parts.map((s) => SLOT_LABEL[s]?.toLowerCase() ?? s))}`;
}

export const pct = (x: number | null | undefined) => (x == null ? "–" : `${Math.round(x * 100)}%`);

export function scaleWord(x: number | null | undefined, words: string[]) {
  if (x == null) return null;
  return words[Math.min(words.length - 1, Math.floor(x * words.length))];
}
export const LONGEVITY_WORDS = ["Very weak", "Weak", "Moderate", "Long lasting", "Eternal"];
export const SILLAGE_WORDS = ["Intimate", "Moderate", "Strong", "Enormous"];
