import { getJSON, esc, safeUrl, fmtDate, place, parseDate, athleteKey, athleteUrl, updateFavCount } from "./common.js";

updateFavCount();

const $ = (id) => document.getElementById(id);
// "open" -> "Open", "class a" -> "Class A"; leaves "bis 175 cm" readable.
const cap = (s) => String(s).replace(/^\p{Ll}/u, (ch) => ch.toUpperCase()).replace(/\s([a-z])$/, (m, ch) => " " + ch.toUpperCase());
const id = new URLSearchParams(location.search).get("id") || "";
const state = { contest: null, div: 0, cls: 0 };

function mainClassIndex(div) {
  const i = div.classes.findIndex((c) => c.slug === "open");
  if (i >= 0) return i;
  const ranked = div.classes.findIndex((c) => c.placings.some((p) => p.place === 1));
  return ranked >= 0 ? ranked : 0;
}

function winnerOf(div) {
  const overall = div.classes.find((c) => c.slug.includes("overall") && c.placings.length);
  if (overall) return overall.placings[0].athlete;
  const main = div.classes[mainClassIndex(div)];
  return main?.placings.find((p) => p.place === 1)?.athlete || null;
}

function athleteLink(p, cls = "") {
  const key = athleteKey(state.contest.org, p.athlete_id, p.athlete);
  return key
    ? `<a class="${cls}" href="${athleteUrl(key)}">${esc(p.athlete)}</a>`
    : `<span class="${cls}">${esc(p.athlete)}</span>`;
}

function render() {
  const c = state.contest;
  const div = c.divisions[state.div];
  const cls = div.classes[state.cls];

  $("tabs").innerHTML = c.divisions.map((d, i) =>
    `<button type="button" class="tab" role="tab" aria-selected="${i === state.div}" data-div="${i}">${esc(d.name)}</button>`).join("");

  $("classes").innerHTML = div.classes.length > 1 ? div.classes.map((k, i) =>
    `<button type="button" class="chip" aria-pressed="${i === state.cls}" data-cls="${i}">${esc(cap(k.name))}</button>`).join("") : "";

  $("pl-title").textContent = `Full placings – ${div.name}`;

  const ranked = cls.placings.filter((p) => p.place != null).sort((a, b) => a.place - b.place);
  const medals = ["1st", "2nd", "3rd"];
  $("podium").innerHTML = ranked.length >= 1 ? ranked.slice(0, 3).map((p, i) => `
    <div class="podium-card ${i === 0 ? "first" : ""}">
      <span class="medal m${i + 1}">${medals[i]}</span>
      ${athleteLink(p, "name")}
      <span class="muted" style="font-size:14px">${esc(div.name)} · ${esc(cap(cls.name))}</span>
    </div>`).join("") : "";

  const hasClub = cls.placings.some((p) => p.club);
  $("club-col").hidden = !hasClub;
  $("rows").innerHTML = cls.placings.map((p) => `
    <tr><td class="place ${p.place && p.place <= 3 ? "p" + p.place : ""}">${p.place ?? "–"}</td><td>${athleteLink(p)}</td>${hasClub ? `<td class="muted">${esc(p.club || "")}</td>` : ""}</tr>`).join("");
}

function renderSide(c, upcoming) {
  const athletes = c.divisions.reduce((n, d) => n + d.classes.reduce((m, k) => m + k.placings.length, 0), 0);
  $("info").insertAdjacentHTML("beforeend", [
    ["Federation", c.federation], ["Date", fmtDate(c.date)], ["Location", place(c)], ["Divisions", c.divisions.length], ["Placings", athletes],
  ].map(([k, v]) => `<div class="kv"><span>${esc(k)}</span><span>${esc(v)}</span></div>`).join(""));

  // Overall/open winner per division; for divisions split into classes without one, each class winner.
  const rows = c.divisions.flatMap((d) => {
    const w = winnerOf(d);
    if (w) return [[d.name, w]];
    return d.classes.map((k) => [`${d.name} · ${cap(k.name)}`, k.placings.find((p) => p.place === 1)?.athlete]).filter((r) => r[1]);
  });
  $("winners").insertAdjacentHTML("beforeend", rows.map(([k, v]) =>
    `<div class="kv"><span>${esc(k)}</span><span>${esc(v)}</span></div>`).join(""));

  const today = new Date(); today.setHours(0, 0, 0, 0);
  const next = (upcoming?.events || []).find((e) => parseDate(e.start_date) >= today);
  if (next) {
    $("next").hidden = false;
    $("next").insertAdjacentHTML("beforeend", `
      <div style="font-weight:600">${esc(next.name)}</div>
      <div class="muted" style="font-size:14px">${esc(fmtDate(next.start_date))} · ${esc(place(next))}</div>
      <a href="./#upcoming" style="font-weight:600;font-size:15px">See upcoming shows →</a>`);
  }
}

$("tabs").addEventListener("click", (ev) => {
  const b = ev.target.closest("[data-div]");
  if (!b) return;
  state.div = Number(b.dataset.div);
  state.cls = mainClassIndex(state.contest.divisions[state.div]);
  render();
});
$("tabs").addEventListener("keydown", (ev) => {
  if (ev.key !== "ArrowRight" && ev.key !== "ArrowLeft") return;
  const n = state.contest.divisions.length;
  state.div = (state.div + (ev.key === "ArrowRight" ? 1 : n - 1)) % n;
  state.cls = mainClassIndex(state.contest.divisions[state.div]);
  render();
  $("tabs").querySelector(`[data-div="${state.div}"]`).focus();
});
$("classes").addEventListener("click", (ev) => {
  const b = ev.target.closest("[data-cls]");
  if (!b) return;
  state.cls = Number(b.dataset.cls);
  render();
});

(async () => {
  const ok = /^\d{4}\/[a-z0-9_-]+$/.test(id);
  const [c, upcoming] = await Promise.all([ok ? getJSON(`results/${id}.json`) : null, getJSON("upcoming.json")]);
  if (!c || !c.divisions?.length) {
    $("title").textContent = "Competition not found";
    $("main").innerHTML = `<div class="empty">We couldn't find results for this competition. <a href="./#results">Back to all results</a></div>`;
    $("source").hidden = true;
    return;
  }
  state.contest = c;
  state.cls = mainClassIndex(c.divisions[0]);
  document.title = `${c.name} results – Stage Report`;
  $("title").textContent = c.name;
  $("meta").textContent = [fmtDate(c.date, { weekday: "short", day: "numeric", month: "short", year: "numeric" }),
    c.location || c.country ? place(c) : null, c.federation].filter(Boolean).join(" · ");
  $("source").href = safeUrl(c.url);
  if (/\.pdf$/i.test(c.url)) $("source").textContent = "Official results (PDF)";
  if (c.source) {
    $("source-foot").textContent = c.source;
    $("source-foot").href = safeUrl(new URL(c.url).origin);
  }
  render();
  renderSide(c, upcoming);
})();
