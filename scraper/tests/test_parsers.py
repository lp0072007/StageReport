from stagereport_scraper.sources import ifbbpro_schedule, npcnews_results

CONTEST_HTML = """
<html><body>
<header class="entry-header"><h1 class="entry-title">NPC Test Championships</h1>
<span class="entry-date">June 20, 2026</span></header>
<table class="contest_table"><tr>
<td class="men-td"><h2 class="division-title"> MEN'S BODYBUILDING <a class="backtotop" href="#">^</a></h2>
  <a data-person="yes" data-parent="award" class="12 open" href="/awards"><span> </span> Men's Awards</a>
  <div class="competitor-class overall" data-slug="overall-winner">overall winner</div>
  <a data-person="yes" data-parent="overall-winner" class="501 overall-winner" href="/a/jane"><span> </span> Alex Stone</a>
  <div class="competitor-class overall" data-slug="heavyweight">heavyweight</div>
  <a data-person="yes" data-parent="heavyweight" class="501 heavyweight" href="/a/jane"><span> 1 </span> Alex Stone</a>
  <a data-person="yes" data-parent="heavyweight" class="777 heavyweight" href="/a/bo"><span> 2 </span> Bo Lee</a>
</td>
<td><h2 class="division-title">212</h2>
  <div class="competitor-class overall" data-slug="open">open</div>
  <a data-person="yes" data-parent="open" class="9 open" href="/a/c"><span> 1 </span> Cy Park</a>
</td>
<td><h2 class="division-title">FITNESS</h2>
  <div class="competitor-class overall" data-slug="open">open</div>
</td>
</tr></table>
</body></html>
"""


def test_parse_contest():
    c = npcnews_results.parse_contest(CONTEST_HTML, year=2026, slug="npc_test", org="npc", url="u")
    assert c.name == "NPC Test Championships"
    assert c.date == "2026-06-20"
    assert c.federation == "NPC"
    assert [d.name for d in c.divisions] == ["Men's Bodybuilding", "212"]  # empty Fitness dropped
    mbb = c.divisions[0]
    assert [cl.slug for cl in mbb.classes] == ["overall-winner", "heavyweight"]  # awards ignored
    assert mbb.classes[0].placings[0].place is None
    hw = mbb.classes[1].placings
    assert [(p.place, p.athlete, p.athlete_id) for p in hw] == [(1, "Alex Stone", "501"), (2, "Bo Lee", "777")]
    assert mbb.winner() == "Alex Stone"
    assert c.divisions[1].winner() == "Cy Park"
    s = c.summary()
    assert s["athletes"] == 4 and len(s["winners"]) == 2


def test_winner_prefers_open_over_masters():
    from stagereport_scraper.models import ContestClass, Division, Placing
    d = Division("Men's Physique", [
        ContestClass("masters-40", "masters 40", [Placing(1, "Old Guy", None, None)]),
        ContestClass("open", "open", [Placing(1, "Open Champ", None, None)]),
    ])
    assert d.winner() == "Open Champ"
    split = Division("X", [ContestClass("class-a", "a", [Placing(1, "A", None, None)]),
                           ContestClass("class-b", "b", [Placing(1, "B", None, None)])])
    assert split.winner() is None
    from stagereport_scraper.models import ContestResult
    c = ContestResult("2026/x", "X", None, 2026, "npc", "NPC", "u", "s", divisions=[split, d])
    assert c.winners() == [{"division": "Men's Physique", "athlete": "Open Champ"},
                           {"division": "X · a", "athlete": "A"}, {"division": "X · b", "athlete": "B"}]


def test_parse_contest_list_skips_org_pages():
    html = """<a href="https://contests.npcnewsonline.com/contests/2026/ifbb">IFBB</a>
    <a href="https://contests.npcnewsonline.com/contests/2026/ifbb_mr_olympia">O</a>
    <a href="https://contests.npcnewsonline.com/contests/2026/ifbb_mr_olympia">dup</a>
    <a href="https://contests.npcnewsonline.com/contests/2025/ifbb_mr_olympia">old</a>
    <a href="https://contests.npcnewsonline.com/contests/2026/ifbb_mr_olympia/pndy/x">athlete</a>"""
    assert npcnews_results.parse_contest_list(html, 2026) == ["ifbb_mr_olympia"]


def test_parse_event():
    e = ifbbpro_schedule.parse_event({
        "id": 1, "title": "2026 Taiwan Pro &amp; Bikini", "url": "https://x",
        "start_date": "2026-12-04 00:00:00", "end_date": "2026-12-06 23:59:59",
        "venue": {"venue": "Kaohsiung", "city": "Kaohsiung", "country": "Taiwan"},
        "categories": [{"name": "IFBB Pro League PRO"}],
    })
    assert e.name == "2026 Taiwan Pro & Bikini"
    assert (e.start_date, e.end_date, e.country) == ("2026-12-04", "2026-12-06", "Taiwan")
    assert e.category == "IFBB Pro League PRO"


def test_parse_event_without_venue():
    e = ifbbpro_schedule.parse_event({"id": 2, "title": "TBA", "start_date": "2027-01-01 00:00:00", "venue": []})
    assert e.city is None and e.venue is None
