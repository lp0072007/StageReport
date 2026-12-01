import json
import shutil
import subprocess
from pathlib import Path

import pytest

from stagereport_scraper import athletes
from stagereport_scraper.models import ContestClass, ContestResult, Division, Placing, to_dict

NAMES = ["Faridullah Hafizi", "Tina Schüßler", "Jürgen Müller-Weiß", "Łukasz Żak", "Émile  O'Neil", "李 Wei"]


def _contest(cid, org, date, placings, external=False):
    return ContestResult(cid, cid, date, int(date[:4]), org, org.upper(), "u", "s",
                         divisions=[Division("Open", [ContestClass("open", "Open", placings)])], external=external)


def test_keys():
    assert athletes.athlete_key("ifbb", "45546", "Derek Lunsford") == "npc-45546"
    assert athletes.athlete_key("dbfv", None, "Tina Schüßler") == "n-tina-schuessler"
    assert athletes.athlete_key("dbfv", "123", "X Y") == "n-x-y"  # ids only trusted from npcnewsonline
    assert 0 <= athletes.shard("npc-45546") < athletes.SHARDS


def test_build(tmp_path):
    res = tmp_path / "results" / "2026"
    res.mkdir(parents=True)
    for c in [
        _contest("2026/a", "ifbb", "2026-03-01", [Placing(1, "Old Name", "7", "https://x/7"), Placing(2, "B", "8", None)]),
        _contest("2026/b", "ifbb", "2026-09-01", [Placing(3, "New Name", "7", "https://x/7b")]),
        _contest("2026/c", "dbfv", "2026-05-01", [Placing(1, "Tina Schüßler", None, None, club="Gym")]),
        _contest("2026/d", "gnbf", "2026-06-01", [], external=True),
    ]:
        (tmp_path / "results" / f"{c.id}.json").write_text(json.dumps(to_dict(c)), encoding="utf-8")
    assert athletes.build(tmp_path) == 3
    search = json.loads((tmp_path / "athletes" / "search.json").read_text(encoding="utf-8"))
    assert search[0] == ["npc-7", "New Name", 2, 1]  # most shows first; latest name wins
    a = json.loads((tmp_path / "athletes" / "s" / f"{athletes.shard('npc-7')}.json").read_text(encoding="utf-8"))["npc-7"]
    assert a["u"] == "https://x/7b"
    assert a["r"] == [["2026/b", "Open", "Open", 3], ["2026/a", "Open", "Open", 1]]  # newest first


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_js_matches_python():
    """web/common.js must compute the same keys and shards, or athlete links break."""
    common = Path(__file__).resolve().parents[2] / "web" / "common.js"
    script = (
        f"import {{ athleteKey, athleteShard }} from {json.dumps(common.as_uri())};"
        f"const names = {json.dumps(NAMES)};"
        "const out = names.map((n) => { const k = athleteKey('dbfv', null, n); return [k, k && athleteShard(k)]; });"
        "out.push(['npc-45546', athleteShard('npc-45546')], [athleteKey('npc', '12', 'x'), athleteShard('npc-12')]);"
        "console.log(JSON.stringify(out));"
    )
    js = json.loads(subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True).stdout)
    py = [[k, k and athletes.shard(k)] for k in (athletes.athlete_key("dbfv", None, n) for n in NAMES)]
    py += [["npc-45546", athletes.shard("npc-45546")], ["npc-12", athletes.shard("npc-12")]]
    assert js == py
