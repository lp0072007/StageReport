import { getJSON, loadResultsIndex, esc, safeUrl, parseDate, fmtDate, place, trophy, contestUrl, filterOptions, matchesFilter, slugify, athleteUrl, updateFavCount } from "./common.js";

const UP_PAGE = 8;
const RES_PAGE = 9;
const state = { q: "", upFilter: "all", resFilter: "all", upShown: UP_PAGE, resShown: RES_PAGE, events: [], results: [] };

function chips(items, active, attr) {
  const opts = filterOptions(items);
  return opts.length > 2 ? opts.map((o) =>
    `<button type="button" class="chip" aria-pressed="${o.key === active}" ${attr}="${esc(o.key)}">${esc(o.label)}</button>`).join("") : "";
}

const $ = (id) => document.getElementById(id);
const norm = (s) => String(s || "").toLowerCase();

// ---------- Hero: next competition + countdown ----------
function renderHero(e) {
  if (!e) return;
  $("hero").hidden = false;
  $("next-title").textContent = e.name;
  const range = e.end_date && e.end_date !== e.start_date
    ? `${fmtDate(e.start_date, { day: "numeric", month: "short" })} – ${fmtDate(e.end_date)}`
    : fmtDate(e.start_date, { weekday: "short", day: "numeric", month: "short", year: "numeric" });
  $("next-meta").textContent = [range, e.venue && e.venue !== e.city ? e.venue : null, place(e)].filter(Boolean).join(" · ");
  $("next-tags").innerHTML = [e.federation, e.category].filter(Boolean).map((t) => `<span class="tag">${esc(t)}</span>`).join("");
  $("next-link").href = safeUrl(e.url);
  $("next-ics").href = icsHref(e);

  const target = parseDate(e.start_date);
  const cells = Object.fromEntries([...document.querySelectorAll("#countdown b")].map((b) => [b.dataset.u, b]));
  const tick = () => {
    let s = Math.max(0, Math.floor((target - new Date()) / 1000));
    const d = Math.floor(s / 86400); s -= d * 86400;
    const h = Math.floor(s / 3600); s -= h * 3600;
    const m = Math.floor(s / 60); s -= m * 60;
    cells.d.textContent = d;
    cells.h.textContent = String(h).padStart(2, "0");
    cells.m.textContent = String(m).padStart(2, "0");
    cells.s.textContent = String(s).padStart(2, "0");
  };
  tick();
  setInterval(tick, 1000);
}

function icsHref(e) {
  const d = (iso) => iso.replaceAll("-", "");
  const end = parseDate(e.end_date || e.start_date);
  end.setDate(end.getDate() + 1);
  const endIso = `${end.getFullYear()}${String(end.getMonth() + 1).padStart(2, "0")}${String(end.getDate()).padStart(2, "0")}`;
  const ics = [
    "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//StageReport//EN", "BEGIN:VEVENT",
    `UID:${e.id}@stagereport`, `DTSTART;VALUE=DATE:${d(e.start_date)}`, `DTEND;VALUE=DATE:${endIso}`,
    `SUMMARY:${e.name.replace(/[,;\\]/g, " ")}`, `LOCATION:${place(e).replace(/[,;\\]/g, " ")}`, `URL:${e.url}`,
    "END:VEVENT", "END:VCALENDAR",
  ].join("\r\n");
  return "data:text/calendar;charset=utf-8," + encodeURIComponent(ics);
}

// ---------- Upcoming ----------
function shortCat(c) {
  if (!c) return "Other";
  return c.replace(/^IFBB Pro League\s*/i, "").trim() || c;
}

function renderFilters() {
  $("filters").innerHTML = chips(state.events, state.upFilter, "data-up");
}

function renderUpcoming() {
  const q = norm(state.q);
  const list = state.events.filter((e) =>
    matchesFilter(e, state.upFilter) &&
    (!q || norm(`${e.name} ${e.city} ${e.country} ${e.venue}`).includes(q)));
  const shown = list.slice(0, state.upShown);
  $("up-list").innerHTML = shown.length ? shown.map((e) => {
    const d = parseDate(e.start_date);
    return `<div class="event">
      <div class="event-date"><small>${d ? esc(d.toLocaleDateString("en-GB", { month: "short" }).toUpperCase()) : ""}</small><b>${d ? d.getDate() : "?"}</b></div>
      <div class="event-info"><strong>${esc(e.name)}</strong><span>${esc(place(e))} · ${esc(shortCat(e.category))}</span></div>
      <span class="badge badge-soft">${esc(e.federation)}</span>
      <a class="btn" href="${esc(safeUrl(e.url))}" target="_blank" rel="noopener">Details<span class="sr-only"> for ${esc(e.name)}</span></a>
    </div>`;
  }).join("") : `<div class="empty">No upcoming competitions match.</div>`;
  $("up-more").hidden = list.length <= state.upShown;
}

// ---------- Results ----------
function renderFedFilters() {
  $("fed-filters").innerHTML = chips(state.results, state.resFilter, "data-res");
}

function renderResults() {
  const q = norm(state.q);
  const list = state.results.filter((r) =>
    matchesFilter(r, state.resFilter) &&
    (!q || norm(`${r.name} ${r.location} ${r.country} ${r.winners.map((w) => w.athlete).join(" ")}`).includes(q)));
  const shown = list.slice(0, state.resShown);
  $("res-grid").innerHTML = shown.length ? shown.map((r) => {
    const meta = [fmtDate(r.date), r.location, r.federation, r.athletes ? `${r.athletes} athletes` : null].filter(Boolean).map(esc).join(" · ");
    if (r.external) {
      // results only exist on the federation's site (e.g. posted as images)
      const host = new URL(safeUrl(r.url)).hostname.replace(/^www\./, "");
      return `
    <a class="card" href="${esc(safeUrl(r.url))}" target="_blank" rel="noopener">
      <div><div class="muted" style="font-size:14px">${meta}</div><h3>${esc(r.name)}</h3></div>
      <p class="muted" style="margin:0;font-size:15px">Results are published as images on the federation's website.</p>
      <span class="go">Results on ${esc(host)} ↗</span>
    </a>`;
    }
    return `
    <a class="card" href="${contestUrl(r.id)}">
      <div><div class="muted" style="font-size:14px">${meta}</div><h3>${esc(r.name)}</h3></div>
      <ul class="winners">
        ${r.winners.slice(0, 4).map((w) => `<li>${trophy}<span class="div">${esc(w.division)}</span><span class="who">${esc(w.athlete)}</span></li>`).join("")}
      </ul>
      <span class="go">Full placings →</span>
    </a>`;
  }).join("") : `<div class="empty">No results match.</div>`;
  $("res-more").hidden = list.length <= state.resShown;
}

// ---------- Athlete search ----------
let athleteList = null; // [[key, name, shows, wins, words[]]], loaded on first search
let athleteListLoading = null;
async function renderAthletes() {
  const q = state.q;
  const words = slugify(q, " ").split(" ").filter(Boolean);
  if (q.trim().length < 3 || !words.length) { $("athletes").hidden = true; return; }
  if (!athleteList) {
    athleteListLoading ||= getJSON("athletes/search.json").then((raw) => {
      athleteList = (raw || []).map((a) => [...a, slugify(a[1], " ").split(" ")]);
    });
    await athleteListLoading;
    if (q !== state.q) return; // user kept typing; a newer call renders
  }
  const hits = athleteList.filter((a) => words.every((w) => a[4].some((n) => n.startsWith(w))));
  $("athletes").hidden = !hits.length;
  $("ath-count").textContent = hits.length > 12 ? `showing 12 of ${hits.length}` : "";
  $("ath-grid").innerHTML = hits.slice(0, 12).map(([key, name, shows, wins]) => `
    <a class="athlete-link" href="${athleteUrl(key)}"><strong>${esc(name)}</strong>
    <span>${shows} show${shows === 1 ? "" : "s"}${wins ? ` · ${wins} win${wins === 1 ? "" : "s"}` : ""}</span></a>`).join("");
}

// ---------- Events ----------
$("filters").addEventListener("click", (ev) => {
  const b = ev.target.closest("[data-up]");
  if (!b) return;
  state.upFilter = b.dataset.up; state.upShown = UP_PAGE;
  renderFilters(); renderUpcoming();
});
$("fed-filters").addEventListener("click", (ev) => {
  const b = ev.target.closest("[data-res]");
  if (!b) return;
  state.resFilter = b.dataset.res; state.resShown = RES_PAGE;
  renderFedFilters(); renderResults();
});
$("up-more").addEventListener("click", () => { state.upShown += UP_PAGE; renderUpcoming(); });
$("res-more").addEventListener("click", () => { state.resShown += RES_PAGE; renderResults(); });
$("q").addEventListener("input", (ev) => {
  state.q = ev.target.value; state.upShown = UP_PAGE; state.resShown = RES_PAGE;
  renderUpcoming(); renderResults(); renderAthletes();
});

// ---------- Load ----------
updateFavCount();
(async () => {
  const [up, results] = await Promise.all([getJSON("upcoming.json"), loadResultsIndex()]);
  const today = new Date(); today.setHours(0, 0, 0, 0);
  state.events = (up?.events || []).filter((e) => parseDate(e.end_date || e.start_date) >= today);
  state.results = results;
  if (up?.updated) $("updated").textContent = `updated ${fmtDate(up.updated)}`;
  renderHero(state.events[0]);
  renderFilters(); renderUpcoming();
  renderFedFilters(); renderResults();
})();
