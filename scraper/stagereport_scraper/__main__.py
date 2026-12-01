"""CLI.

    python -m stagereport_scraper upcoming
    python -m stagereport_scraper results --year 2026 [--org ifbb] [--limit 5] [--refresh]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import sys
from pathlib import Path

from .http import Blocked, PoliteClient
from .models import contest_from_dict, to_dict
from .sources import ifbbpro_schedule, npcnews_results

DATA = Path(__file__).resolve().parents[2] / "data"
log = logging.getLogger("stagereport")


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def cmd_upcoming(args, client: PoliteClient) -> int:
    events = ifbbpro_schedule.fetch_upcoming(client)
    events.sort(key=lambda e: (e.start_date, e.name))
    write_json(args.data / "upcoming.json", {"updated": dt.date.today().isoformat(), "events": [to_dict(e) for e in events]})
    log.info("upcoming: %d events", len(events))
    return 0


def rebuild_index(data: Path, year: int) -> int:
    ydir = data / "results" / str(year)
    summaries = []
    for f in sorted(ydir.glob("*.json")):
        if f.name == "index.json":
            continue
        summaries.append(contest_from_dict(json.loads(f.read_text(encoding="utf-8"))).summary())
    summaries.sort(key=lambda s: (s["date"] or "", s["name"]), reverse=True)
    write_json(ydir / "index.json", {"year": year, "contests": summaries})
    return len(summaries)


def cmd_results(args, client: PoliteClient) -> int:
    orgs = args.org or list(npcnews_results.ORGS)
    ydir = args.data / "results" / str(args.year)
    done = new = 0
    for org in orgs:
        slugs = npcnews_results.list_contests(client, args.year, org)
        log.info("%s %d: %d contests listed", org, args.year, len(slugs))
        for slug in slugs:
            out = ydir / f"{slug}.json"
            if out.exists() and not args.refresh:
                continue  # results are final once published
            if args.limit is not None and done >= args.limit:
                break
            done += 1
            try:
                contest = npcnews_results.fetch_contest(client, args.year, slug, org)
            except Blocked:
                log.warning("robots.txt blocks %s", slug)
                continue
            except Exception as e:  # keep going; one bad page shouldn't stop the run
                log.warning("failed %s: %s", slug, e)
                continue
            if not contest.divisions:
                log.info("no results yet: %s", slug)  # not saved, so retried next run
                continue
            write_json(out, to_dict(contest))
            new += 1
            log.info("saved %s (%s)", contest.id, contest.date)
    total = rebuild_index(args.data, args.year)
    log.info("results %d: %d new, %d in index", args.year, new, total)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="stagereport_scraper")
    p.add_argument("--data", type=Path, default=DATA, help="output folder (default: repo data/)")
    p.add_argument("--delay", type=float, default=10.0, help="min seconds between requests per site")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("upcoming", help="upcoming shows")
    r = sub.add_parser("results", help="past contest results")
    r.add_argument("--year", type=int, default=dt.date.today().year)
    r.add_argument("--org", action="append", choices=list(npcnews_results.ORGS))
    r.add_argument("--limit", type=int, help="max contests to fetch this run")
    r.add_argument("--refresh", action="store_true", help="re-fetch contests already saved")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    client = PoliteClient(min_delay=args.delay)
    return {"upcoming": cmd_upcoming, "results": cmd_results}[args.cmd](args, client)


if __name__ == "__main__":
    sys.exit(main())
