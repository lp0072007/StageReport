"""Builds athlete data for the website from all saved results.

Output (compact JSON, rebuilt after every scrape):
  data/athletes/search.json   [[key, name, shows, wins], ...]  — loaded when someone searches
  data/athletes/s/<n>.json    {key: {"n": name, "u": profile url, "r": [[contest id, division, class, place], ...]}}
                              512 shards; the website computes the shard from the key (see shard()).

Keys: npcnewsonline athletes have a stable id -> "npc-<id>". Other sources (DBFV, NAC) list names only,
so those athletes are grouped by name -> "n-<slug>". The same rule lives in web/common.js (athleteKey).
"""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from pathlib import Path

from .util import slugify

NPC_ORGS = {"ifbb", "npc", "npcw", "cpa"}
SHARDS = 512
log = logging.getLogger("stagereport")


def athlete_key(org: str, athlete_id: str | None, name: str) -> str | None:
    if athlete_id and org in NPC_ORGS:
        return f"npc-{athlete_id}"
    slug = slugify(name, "-")
    return f"n-{slug}" if slug else None


def shard(key: str) -> int:
    """32-bit FNV-1a of the (ASCII) key, mod SHARDS. Mirrored in web/common.js (athleteShard)."""
    h = 0x811C9DC5
    for ch in key.encode("ascii"):
        h ^= ch
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h % SHARDS


def build(data: Path) -> int:
    athletes: dict[str, dict] = {}
    latest: dict[str, str] = {}  # key -> date of the result the shown name/url came from
    for f in sorted((data / "results").glob("[0-9][0-9][0-9][0-9]/*.json")):
        if f.name == "index.json":
            continue
        c = json.loads(f.read_text(encoding="utf-8"))
        if c.get("external"):
            continue
        date = c.get("date") or ""
        for d in c["divisions"]:
            for k in d["classes"]:
                for p in k["placings"]:
                    key = athlete_key(c["org"], p.get("athlete_id"), p["athlete"])
                    if not key:
                        continue
                    a = athletes.setdefault(key, {"n": p["athlete"], "u": p.get("url"), "r": []})
                    if date >= latest.get(key, ""):
                        latest[key] = date
                        a["n"] = p["athlete"]
                        a["u"] = p.get("url") or a["u"]
                    a["r"].append([c["id"], d["name"], k["name"], p.get("place")])

    shards: dict[int, dict] = defaultdict(dict)
    search = []
    for key, a in athletes.items():
        a["r"].sort(key=lambda r: r[0], reverse=True)  # ids start with the year
        if not a["u"]:
            del a["u"]
        shards[shard(key)][key] = a
        shows = len({r[0] for r in a["r"]})
        wins = sum(1 for r in a["r"] if r[3] == 1)
        search.append([key, a["n"], shows, wins])
    search.sort(key=lambda s: (-s[2], -s[3], s[1]))

    out = data / "athletes"
    (out / "s").mkdir(parents=True, exist_ok=True)
    for old in (out / "s").glob("*.json"):
        if int(old.stem) not in shards:
            old.unlink()
    for n, content in shards.items():
        _write(out / "s" / f"{n}.json", {k: content[k] for k in sorted(content)})
    _write(out / "search.json", search)
    log.info("athletes: %d (%d shards)", len(athletes), len(shards))
    return len(athletes)


def _write(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
