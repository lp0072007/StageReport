"""CLI.

    python -m stagereport_scraper upcoming
    python -m stagereport_scraper results [--source npcnews|dbfv|nac] [--year 2026] [--org ifbb] [--limit 5] [--refresh]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import sys
from pathlib import Path

from . import athletes
from .http import Blocked, PoliteClient
from .models import ContestResult, contest_from_dict, to_dict
from .sources import dbfv, gnbf, ifbbpro_schedule, nac, npcnews_results, wnbf_de
from .state import SeenStore

DATA = Path(__file__).resolve().parents[2] / "data"
log = logging.getLogger("stagereport")

# name -> (fetch(client, data_dir), id prefix of its events)
UPCOMING_SOURCES = {
    "ifbbpro": (lambda c, d: ifbbpro_schedule.fetch_upcoming(c), ifbbpro_schedule.SOURCE),
    "dbfv": (lambda c, d: dbfv.fetch_upcoming(c), dbfv.SOURCE),
    "nac": (lambda c, d: nac.fetch_upcoming(c), nac.SOURCE),
    "gnbf": (gnbf.fetch_upcoming, gnbf.SOURCE),
    "wnbf_de": (lambda c, d: wnbf_de.fetch_upcoming(c), wnbf_de.SOURCE),
}
RESULT_SOURCES = ["npcnews", "dbfv", "nac", "gnbf"]


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- upcoming

def cmd_upcoming(args, client: PoliteClient) -> int:
    out = args.data / "upcoming.json"
    previous = json.loads(out.read_text(encoding="utf-8"))["events"] if out.exists() else []
    events = []
    today = dt.date.today().isoformat()
    for name, (fetch, prefix) in UPCOMING_SOURCES.items():
        if args.only and name not in args.only:
            got_dicts = [p for p in previous if p["id"].startswith(prefix + ":")]
            events.extend(got_dicts)
            continue
        try:
            got = fetch(client, args.data)
            log.info("upcoming %s: %d events", name, len(got))
            events.extend(to_dict(e) for e in got)
        except Exception as e:  # keep last run's events for a source that is down
            kept = [p for p in previous if p["id"].startswith(prefix + ":")]
            log.warning("upcoming %s failed (%s); keeping %d old events", name, e, len(kept))
            events.extend(kept)
    events = [e for e in events if (e.get("end_date") or e["start_date"]) >= today]
    events.sort(key=lambda e: (e["start_date"], e["name"]))
    write_json(out, {"updated": today, "events": events})
    log.info("upcoming: %d events total", len(events))
    return 0


# ---------------------------------------------------------------- results

def save_contest(data: Path, contest: ContestResult) -> None:
    write_json(data / "results" / f"{contest.id}.json", to_dict(contest))
    log.info("saved %s (%s)", contest.id, contest.date)


def rebuild_indexes(data: Path) -> None:
    for ydir in sorted((data / "results").glob("[0-9][0-9][0-9][0-9]")):
        summaries = []
        for f in sorted(ydir.glob("*.json")):
            if f.name != "index.json":
                summaries.append(contest_from_dict(json.loads(f.read_text(encoding="utf-8"))).summary())
        summaries.sort(key=lambda s: (s["date"] or "", s["name"]), reverse=True)
        write_json(ydir / "index.json", {"year": int(ydir.name), "contests": summaries})
        log.info("index %s: %d contests", ydir.name, len(summaries))


class Budget:
    """--limit: max fetches per run across sources."""

    def __init__(self, limit: int | None):
        self.left = limit

    def take(self) -> bool:
        if self.left is None:
            return True
        if self.left <= 0:
            return False
        self.left -= 1
        return True


def results_npcnews(args, client: PoliteClient, budget: Budget) -> None:
    ydir = args.data / "results" / str(args.year)
    for org in args.org or list(npcnews_results.ORGS):
        slugs = npcnews_results.list_contests(client, args.year, org)
        log.info("npcnews %s %d: %d contests listed", org, args.year, len(slugs))
        for slug in slugs:
            if (ydir / f"{slug}.json").exists() and not args.refresh:
                continue  # results are final once published
            if not budget.take():
                return
            try:
                contest = npcnews_results.fetch_contest(client, args.year, slug, org)
            except Blocked:
                log.warning("robots.txt blocks %s", slug)
                continue
            except Exception as e:  # one bad page shouldn't stop the run
                log.warning("failed %s: %s", slug, e)
                continue
            if contest.divisions:
                save_contest(args.data, contest)
            else:
                log.info("no results yet: %s", slug)  # not saved, so retried next run


def results_dbfv(args, client: PoliteClient, budget: Budget) -> None:
    seen = SeenStore(args.data, "dbfv")
    try:
        pdfs = dbfv.list_result_pdfs(client.get(dbfv.ERGEBNISSE).text)
        log.info("dbfv: %d result PDFs listed", len(pdfs))
        for url in pdfs:
            if not args.refresh and not seen.should_fetch(url):
                continue
            if not budget.take():
                break
            try:
                contest = dbfv.fetch_result(client, url)
            except Exception as e:
                log.warning("dbfv failed %s: %s", url, e)
                seen.mark(url, "error")
                continue
            if contest:
                save_contest(args.data, contest)
                seen.mark(url, "ok", contest.id)
            else:
                log.info("dbfv: no placings found in %s", url)
                seen.mark(url, "empty")  # no event date given, so SeenStore won't retry it
    finally:
        seen.save()


def results_nac(args, client: PoliteClient, budget: Budget) -> None:
    seen = SeenStore(args.data, "nac")
    today = dt.date.today().isoformat()
    years = [args.year] if args.year_given else [args.year, args.year - 1]
    try:
        for year in years:
            shows = nac.list_year(client, year)
            log.info("nac %d: %d shows listed", year, len(shows))
            for url, name, date in shows:
                if date > today:
                    continue
                if not args.refresh and not seen.should_fetch(url, event_date=date):
                    continue
                if not budget.take():
                    return
                try:
                    contest = nac.fetch_details(client, url, name, date)
                except Exception as e:
                    log.warning("nac failed %s: %s", url, e)
                    seen.mark(url, "error")
                    continue
                if contest:
                    save_contest(args.data, contest)
                    seen.mark(url, "ok", contest.id)
                else:
                    log.info("nac: no results yet for %s", name)
                    seen.mark(url, "empty")
    finally:
        seen.save()


def results_gnbf(args, client: PoliteClient, budget: Budget) -> None:
    """GNBF posts results as images: save each results post as an 'external' entry that links there."""
    for posts in gnbf.fetch_results_pages(client):
        new = [p for p in posts if args.refresh or not (args.data / "results" / f"{p.id}.json").exists()]
        for contest in new:
            save_contest(args.data, contest)
        if not new:  # everything on this page is already saved, so older pages are too
            return
        if not budget.take():
            return


def cmd_results(args, client: PoliteClient) -> int:
    budget = Budget(args.limit)
    runners = {"npcnews": results_npcnews, "dbfv": results_dbfv, "nac": results_nac, "gnbf": results_gnbf}
    for source in args.source or RESULT_SOURCES:
        try:
            runners[source](args, client, budget)
        except Exception as e:  # a site being down shouldn't stop the other sources
            log.warning("results %s failed: %s", source, e)
    rebuild_indexes(args.data)
    athletes.build(args.data)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="stagereport_scraper")
    p.add_argument("--data", type=Path, default=DATA, help="output folder (default: repo data/)")
    p.add_argument("--delay", type=float, default=10.0, help="min seconds between requests per site")
    sub = p.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("upcoming", help="upcoming shows")
    u.add_argument("--only", action="append", choices=list(UPCOMING_SOURCES), help="refresh only these sources")
    r = sub.add_parser("results", help="past contest results")
    r.add_argument("--source", action="append", choices=RESULT_SOURCES)
    r.add_argument("--year", type=int)
    r.add_argument("--org", action="append", choices=list(npcnews_results.ORGS), help="npcnews only")
    r.add_argument("--limit", type=int, help="max contests to fetch this run")
    r.add_argument("--refresh", action="store_true", help="re-fetch contests already saved")
    args = p.parse_args(argv)
    if args.cmd == "results":
        args.year_given = args.year is not None
        args.year = args.year or dt.date.today().year

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    client = PoliteClient(min_delay=args.delay)
    return {"upcoming": cmd_upcoming, "results": cmd_results}[args.cmd](args, client)


if __name__ == "__main__":
    sys.exit(main())
