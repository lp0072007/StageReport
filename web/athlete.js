import { getJSON, esc, safeUrl, fmtDate, contestUrl, athleteShard, isFavorite, toggleFavorite, updateFavCount, starIcon } from "./common.js";

updateFavCount();

function renderFavButton(name) {
  const on = isFavorite(key);
  const b = $("fav-btn");
  b.hidden = false;
  b.setAttribute("aria-pressed", String(on));
  b.innerHTML = `${starIcon(on)}<span style="margin-left:8px">${on ? "In favorites" : "Add to favorites"}</span>`;
  b.onclick = () => { toggleFavorite(key, name); renderFavButton(name); };
}

const $ = (id) => document.getElementById(id);
const key = new URLSearchParams(location.search).get("k") || "";
const cap = (s) => String(s).replace(/^\p{Ll}/u, (ch) => ch.toUpperCase());

function notFound() {
  $("name").textContent = "Athlete not found";
  $("main").innerHTML = `<div class="empty">We couldn't find this athlete. <a href="./">Back to the home page</a></div>`;
}

function ordinal(n) {
  const s = ["th", "st", "nd", "rd"], v = n % 100;
  return n + (s[(v - 20) % 10] || s[v] || s[0]);
}

(async () => {
  if (!/^(npc-\d+|n-[a-z0-9-]+)$/.test(key)) return notFound();
  const shard = await getJSON(`athletes/s/${athleteShard(key)}.json`);
  const a = shard?.[key];
  if (!a) return notFound();

  // contest names/dates/federations come from the per-year indexes
  const years = [...new Set(a.r.map((r) => r[0].slice(0, 4)))];
  const indexes = await Promise.all(years.map((y) => getJSON(`results/${y}/index.json`)));
  const contests = new Map(indexes.filter(Boolean).flatMap((i) => i.contests).map((c) => [c.id, c]));

  document.title = `${a.n} – Stage Report`;
  $("name").textContent = a.n;
  const feds = [...new Set(a.r.map((r) => contests.get(r[0])?.federation).filter(Boolean))];
  const shows = new Set(a.r.map((r) => r[0])).size;
  $("meta").textContent = [`${shows} show${shows === 1 ? "" : "s"}`, feds.join(", ")].filter(Boolean).join(" · ");
  if (a.u) { $("profile").href = safeUrl(a.u); $("profile").hidden = false; }
  renderFavButton(a.n);
  $("name-note").hidden = !key.startsWith("n-");

  const placed = a.r.map((r) => r[3]).filter((p) => p != null);
  const stats = [
    ["Shows", shows],
    ["Wins", placed.filter((p) => p === 1).length],
    ["Top 3", placed.filter((p) => p <= 3).length],
    ["Best placing", placed.length ? ordinal(Math.min(...placed)) : "–"],
  ];
  $("stats").innerHTML = stats.map(([k, v]) => `<div class="stat"><b>${esc(v)}</b><span>${esc(k)}</span></div>`).join("");

  // newest first; contests missing from the index (shouldn't happen) still show by id
  const rows = a.r.map((r) => ({ r, c: contests.get(r[0]) }))
    .sort((x, y) => (y.c?.date || y.r[0]).localeCompare(x.c?.date || x.r[0]));
  $("rows").innerHTML = rows.map(({ r: [id, division, cls, place], c }) => `
    <tr>
      <td class="muted" style="white-space:nowrap">${esc(c ? fmtDate(c.date) : id.slice(0, 4))}</td>
      <td><a href="${contestUrl(id)}">${esc(c?.name || id)}</a><div class="muted" style="font-size:13px">${esc([c?.location, c?.federation].filter(Boolean).join(" · "))}</div></td>
      <td>${esc(division)}${cls && cls !== "Open" && cls !== "open" ? ` · ${esc(cap(cls))}` : ""}</td>
      <td class="place ${place && place <= 3 ? "p" + place : ""}">${place ?? "–"}</td>
    </tr>`).join("");
})();
