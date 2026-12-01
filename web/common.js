// Shared helpers for the StageReport pages. Plain browser JS, no build step.

// Data lives in data/ next to the site when deployed, or ../data/ when serving the repo locally.
const DATA_BASES = ["data/", "../data/"];
let dataBase = null;

export async function getJSON(path) {
  const bases = dataBase ? [dataBase] : DATA_BASES;
  for (const base of bases) {
    try {
      const r = await fetch(base + path, { cache: "no-cache" });
      if (r.ok) {
        dataBase = base;
        return await r.json();
      }
    } catch { /* try next base */ }
  }
  return null;
}

// Results indexes for this year and last year, newest first.
export async function loadResultsIndex() {
  const y = new Date().getFullYear();
  const years = [y, y - 1, y - 2];
  const idx = await Promise.all(years.map((yr) => getJSON(`results/${yr}/index.json`)));
  return idx.filter(Boolean).flatMap((i) => i.contests)
    .sort((a, b) => (b.date || "").localeCompare(a.date || ""));
}

export function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// Only allow http(s) links from scraped data.
export function safeUrl(u) {
  try {
    const url = new URL(u, location.href);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : "#";
  } catch { return "#"; }
}

export function parseDate(iso) {
  if (!iso) return null;
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}

export function fmtDate(iso, opts = { day: "numeric", month: "short", year: "numeric" }) {
  const d = parseDate(iso);
  return d ? d.toLocaleDateString("en-GB", opts) : "Date TBC";
}

export function place(e) {
  const where = e.city || e.location || e.venue;
  return [where, e.country].filter(Boolean).join(", ") || "Location TBC";
}

// Filter chips shared by both lists: "All", "Germany", then each federation.
export function filterOptions(items) {
  const feds = [...new Set(items.map((i) => i.federation).filter(Boolean))].sort();
  const opts = [{ key: "all", label: "All" }];
  if (items.some((i) => i.country === "Germany")) opts.push({ key: "country:Germany", label: "Germany" });
  return opts.concat(feds.map((f) => ({ key: `fed:${f}`, label: f })));
}

export function matchesFilter(item, key) {
  if (key === "all") return true;
  if (key.startsWith("country:")) return item.country === key.slice(8);
  return item.federation === key.slice(4);
}

export const trophy = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#f5b301" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0V4zM7 6H4a3 3 0 0 0 3 4M17 6h3a3 3 0 0 1-3 4"/></svg>`;

export function contestUrl(id) {
  return `contest.html?id=${encodeURIComponent(id)}`;
}
