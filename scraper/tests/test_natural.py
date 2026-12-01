from stagereport_scraper.sources import gnbf, wnbf_de

SITEMAP = """<?xml version="1.0"?><urlset>
<url><loc>https://gnbf.net/events/</loc><lastmod>2026-11-17T14:49:35+00:00</lastmod></url>
<url><loc>https://gnbf.net/events/1st-gnbf-german-open-2026/</loc><lastmod>2026-10-17T09:46:37+00:00</lastmod></url>
<url><loc>https://gnbf.net/events/6-posing-workshop-in-berlin/</loc><lastmod>2026-08-11T16:48:14+00:00</lastmod></url>
<url><loc>https://gnbf.net/events/natural-romania-2027/</loc><lastmod>2026-10-28T14:05:04+00:00</lastmod></url>
</urlset>"""

EVENT = """<html><head><script type="application/ld+json">
{"@context": "http://schema.org", "@type": "Event", "startDate": "2026-11-28", "endDate": "2026-11-28",
 "location": {"@type": "Place", "name": "Stadthalle Walsrode, Walsrode", "address": ""}}
</script></head><body><h1>1st GNBF German Open 2026</h1></body></html>"""

RESULTS_PAGE = """
<article><h2 class="entry-title"><a href="https://gnbf.net/ergebnisse-der-10th-gnbf-2026/">Ergebnisse der 10th GNBF International German Championship 2026</a></h2>
<div class="post-data"><p>Wettbewerbsname: Ort: Stadthalle Walsrode, Germany | DEVeranstalter: GNBF e.V. Datum: 19.09.2026 + 20.09.2026 Finale</p></div>
<span class="published">21.09.2026</span></article>
<article><h2 class="entry-title"><a href="https://gnbf.net/ergebnisse-inba/">Ergebnisse der INBA/PNBA European Championships 2023</a></h2>
<div class="post-data"><p>Ort: Am Messeplatz 1, 76726... mehr lesen</p></div>
<span class="published">16.10.2023</span></article>
"""

WNBF_HOME = """<nav><a href="/de/competitions/iron-walhalla-pro-2022-1">Iron Walhalla Pro 2026</a>
<a href="https://www.wnbf-germany.de/de/competitions/deutsche-meisterschaft-2025">DEUTSCHE MEISTERSCHAFT 2026</a>
<a href="/de/competitions/iron-walhalla-pro-2022-1">dup</a></nav>"""

WNBF_PAGE = """<body><h1>Iron Walhalla Pro 2026</h1><p>Registriere dich jetzt für unsere Iron Walhalla Pro V am</p>
<p>18.Oktober 2026</p><h3>WANN?</h3><p>SONNTAG, 1. November 2026</p>
<h3>WO?</h3><p>Loisachhalle Wolfratshausen - Hammerschmiedweg 6, 82515 Wolfratshausen</p></body>"""


def test_gnbf_sitemap_skips_workshops_and_listing():
    urls = [u for u, _ in gnbf.parse_sitemap(SITEMAP)]
    assert urls == ["https://gnbf.net/events/1st-gnbf-german-open-2026/", "https://gnbf.net/events/natural-romania-2027/"]


def test_gnbf_event():
    e = gnbf.parse_event(EVENT, "https://gnbf.net/events/1st-gnbf-german-open-2026/")
    assert (e.name, e.start_date, e.end_date, e.city, e.country, e.federation) == (
        "1st GNBF German Open 2026", "2026-11-28", None, "Walsrode", "Germany", "GNBF")


def test_gnbf_foreign_events_get_their_country():
    def ev(name, venue):
        return gnbf.parse_event(EVENT.replace("Stadthalle Walsrode, Walsrode", venue).replace("1st GNBF German Open 2026", name), "u")
    e = ev("INBA PNBA Natural Olympia 2027", "USA")
    assert (e.city, e.country, e.federation) == (None, "USA", "INBA/PNBA")
    assert ev("TDVG – 1. Natural Classic", "Türkei").country == "Turkey"
    t = ev("TDVG – 1. Natural Classic", "Gaziantep, Türkei")
    assert (t.city, t.country) == ("Gaziantep", "Turkey")
    assert ev("Dutch Championships", "").country == "Netherlands"
    assert ev("INTERNATIONAL PRO/AM", "").country is None
    assert ev("11th GNBF International German Championship 2027", "Kamener Stadthalle").country == "Germany"


def test_gnbf_results_posts():
    a, b = gnbf.parse_results_page(RESULTS_PAGE)
    assert (a.name, a.date, a.location, a.external, a.federation) == (
        "10th GNBF International German Championship 2026", "2026-09-19", "Walsrode", True, "GNBF")
    assert a.id.startswith("2026/gnbf_2026_09_19_10th_gnbf")
    assert (b.date, b.federation, b.location) == ("2023-10-16", "INBA/PNBA", None)  # no "Datum:" -> post date; cut-off address
    assert a.summary()["external"] is True and a.summary()["winners"] == []


def test_wnbf():
    comps = wnbf_de.list_competitions(WNBF_HOME)
    assert comps == [("https://www.wnbf-germany.de/de/competitions/iron-walhalla-pro-2022-1", "Iron Walhalla Pro 2026"),
                     ("https://www.wnbf-germany.de/de/competitions/deutsche-meisterschaft-2025", "DEUTSCHE MEISTERSCHAFT 2026")]
    e = wnbf_de.parse_competition(WNBF_PAGE, comps[0][0], comps[0][1])
    assert (e.name, e.start_date, e.city, e.federation) == ("Iron Walhalla Pro 2026", "2026-11-01", "Wolfratshausen", "WNBF Germany")
    e2 = wnbf_de.parse_competition(WNBF_PAGE.replace("<h1>Iron Walhalla Pro 2026</h1>", ""), comps[1][0], comps[1][1])
    assert e2.name == "Deutsche Meisterschaft 2026"
