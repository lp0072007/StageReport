import {
  getJSON, esc, safeUrl, fmtDate, parseDate, place, contestUrl, athleteUrl, athleteShard,
  getFavorites, removeFavorite, updateFavCount, starIcon,
} from "./common.js";

const $ = (id) => document.getElementById(id);
const cap = (s) => String(s).replace(/^\p{Ll}/u, (ch) => ch.toUpperCase());
const RECENT_PAGE = 15;
let recentShown = RECENT_PAGE;

updateFavCount();

async function load() {
  const favs = getFavorites();
  $("empty").hidden = favs.length > 0;
  for (const id of ["fav-section", "recent-section", "up-section"]) $(id).hidden = !favs.length;
  if (!favs.length) return;

  // athlete data: one request per shard that holds a favorite
  const shardIds = [...new Set(favs.map((f) => athleteShard(f.k)))];
  const shards = await Promise.all(shardIds.map((s) => getJSON(`athletes/s/${s}.json`)));
  const all = Object.assign({}, ...shards.filter(Boolean));
  const athletes = favs.map((f) => ({ key: f.k, a: all[f.k] || { n: f.n, r: [] } }));

  // contest names/dates for every year any favorite competed in
  const years = [...new Set(athletes.flatMap(({ a }) => a.r.map((r) => r[0].slice(0, 4))))];
  const idx = await Promise.all(years.map((y) => getJSON(`results/${y}/index.json`)));
  const contests = new Map(idx.filter(Boolean).flatMap((i) => i.contests).map((c) => [c.id, c]));
  const dateOf = (id) => contests.get(id)?.date || id.slice(0, 4);

  // ---- cards ----
  $("fav-grid").innerHTML = athletes.map(({ key, a }) => {
    const shows = new Set(a.r.map((r) => r[0])).size;
    const wins = a.r.filter((r) => r[3] === 1).length;
    const last = [...a.r].sort((x, y) => dateOf(y[0]).localeCompare(dateOf(x[0])))[0];
    const lastC = last && contests.get(last[0]);
    return `
      <div class="card" style="gap:12px">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px">
          <a href="${athleteUrl(key)}" style="color:inherit;text-decoration:none"><h3 style="margin:0">${esc(a.n)}</h3></a>
          <button class="btn" type="button" data-remove="${esc(key)}" style="min-height:44px;padding:0 12px" aria-label="Remove ${esc(a.n)} from favorites">${starIcon(true)}</button>
        </div>
        <div class="muted" style="font-size:14px">${shows} show${shows === 1 ? "" : "s"}${wins ? ` · ${wins} win${wins === 1 ? "" : "s"}` : ""}</div>
        ${last ? `<div style="font-size:15px">Latest: <strong>${last[3] ? `${last[3]}.` : "–"}</strong> ${esc(last[1])} at <a href="${contestUrl(last[0])}">${esc(lastC?.name || last[0])}</a> <span class="muted">(${esc(lastC ? fmtDate(lastC.date) : last[0].slice(0, 4))})</span></div>` : `<div class="muted">No results in our data yet.</div>`}
      </div>`;
  }).join("");

  // ---- recent results, all favorites merged ----
  const rows = athletes.flatMap(({ key, a }) => a.r.map((r) => ({ key, name: a.n, r, c: contests.get(r[0]) })))
    .sort((x, y) => dateOf(y.r[0]).localeCompare(dateOf(x.r[0])));
  const renderRecent = () => {
    $("recent-rows").innerHTML = rows.slice(0, recentShown).map(({ key, name, r: [id, division, cls, plc], c }) => `
      <tr>
        <td class="muted" style="white-space:nowrap">${esc(c ? fmtDate(c.date) : id.slice(0, 4))}</td>
        <td><a href="${athleteUrl(key)}">${esc(name)}</a></td>
        <td><a href="${contestUrl(id)}">${esc(c?.name || id)}</a></td>
        <td>${esc(division)}${cls && cls.toLowerCase() !== "open" ? ` · ${esc(cap(cls))}` : ""}</td>
        <td class="place ${plc && plc <= 3 ? "p" + plc : ""}">${plc ?? "–"}</td>
      </tr>`).join("") || `<tr><td colspan="5" class="muted">No results yet.</td></tr>`;
    $("recent-more").hidden = rows.length <= recentShown;
  };
  $("recent-more").onclick = () => { recentShown += RECENT_PAGE; renderRecent(); };
  renderRecent();

  // ---- upcoming shows in the federations they compete in ----
  const feds = new Set(athletes.flatMap(({ a }) => a.r.map((r) => contests.get(r[0])?.federation).filter(Boolean)));
  const up = await getJSON("upcoming.json");
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const upcoming = (up?.events || []).filter((e) =>
    parseDate(e.end_date || e.start_date) >= today &&
    (feds.has(e.federation) || (feds.has("NPC Worldwide") && /NPC Worldwide/i.test(e.category || ""))));
  $("up-list").innerHTML = upcoming.slice(0, 10).map((e) => {
    const d = parseDate(e.start_date);
    return `<div class="event">
      <div class="event-date"><small>${esc(d.toLocaleDateString("en-GB", { month: "short" }).toUpperCase())}</small><b>${d.getDate()}</b></div>
      <div class="event-info"><strong>${esc(e.name)}</strong><span>${esc(place(e))}</span></div>
      <span class="badge badge-soft">${esc(e.federation)}</span>
      <a class="btn" href="${esc(safeUrl(e.url))}" target="_blank" rel="noopener">Details<span class="sr-only"> for ${esc(e.name)}</span></a>
    </div>`;
  }).join("") || `<div class="empty">No upcoming shows listed for ${esc([...feds].join(", ") || "their federations")} right now.</div>`;
}

$("fav-grid").addEventListener("click", (ev) => {
  const b = ev.target.closest("[data-remove]");
  if (!b) return;
  removeFavorite(b.dataset.remove);
  load();
});

load();
