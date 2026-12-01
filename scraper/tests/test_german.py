from stagereport_scraper.sources import dbfv, nac
from stagereport_scraper.util import city_country, match_division, slugify, split_division


def test_match_division():
    divs = ["Männer Physique", "Muscular Männer Physique", "Fitness Figur", "Master Fitness Figur", "Classic Bodybuilding", "Bikini"]
    assert match_division("MÄNNER PHYSIQUE", divs) == "Männer Physique"
    assert match_division("Classic BB", divs) == "Classic Bodybuilding"
    assert match_division("Frauen Figur", divs) == "Fitness Figur"
    assert match_division("Bikini Fitness", divs) == "Bikini"
    assert match_division("Wellness", divs) is None


def test_slugify_umlauts():
    assert slugify("Int. Süddeutsche Meisterschaft") == "int_sueddeutsche_meisterschaft"
    assert slugify("Große Preis") == "grosse_preis"


def test_split_division():
    assert split_division("Männer Physique 1 - bis 175 cm") == ("Männer Physique", "bis 175 cm", "bis_175_cm")
    assert split_division("Body Master I (over 60)") == ("Body Master", "I (over 60)", "i_over_60")
    assert split_division("Classic Physique II") == ("Classic Physique", "II", "ii")
    assert split_division("Bodybuilding Il") == ("Bodybuilding", "II", "ii")
    assert split_division("Classic Physique l") == ("Classic Physique", "I", "i")
    assert split_division("Männer Physique Gesamtwertung") == ("Männer Physique", "Overall", "overall")
    assert split_division("GESAMTSIEG Männer Physique (5:3:1)") == ("Männer Physique", "Overall", "overall")
    assert split_division("GESAMTSIEGER - Männer Bodybuilding 5:4 nach Stechen") == ("Männer Bodybuilding", "Overall", "overall")
    assert split_division("*Gesamtsiegerstechen Classic Bodybuilding(7:2)") == ("Classic Bodybuilding", "Overall", "overall")
    assert split_division("* Gesamtsiegerinnenstechen Fittness Figur") == ("Fittness Figur", "Overall", "overall")
    assert match_division("Fittness Figur", ["Fitness Figur"]) == "Fitness Figur"
    assert split_division("Junioren") == ("Junioren", "Open", "open")
    assert split_division("Frauen bis 52 kg") == ("Frauen", "bis 52 kg", "bis_52_kg")
    assert split_division("Männer Physique I bis 175 cm") == ("Männer Physique", "bis 175 cm", "bis_175_cm")
    assert split_division("Muscular Männer Physique (open)") == ("Muscular Männer Physique", "Open", "open")
    assert split_division("Master Bikini Fitness (open) - über 35 Jahre") == ("Master Bikini Fitness", "über 35 Jahre", "ueber_35_jahre")


def test_city_country():
    assert city_country("Fontane Kulturzentrum, Königshorster Straße 6, 13439 Berlin Reinickendorf") == ("Berlin Reinickendorf", "Germany")
    assert city_country("Ort: Auxerre/Frankreich") == ("Auxerre", "France")
    assert city_country(None) == (None, "Germany")


DBFV_TERMINE = """
<p><strong>2. Halbjahr 2026</strong></p>
<p>17.10.2026 | Int. Deutsche Jugend- Junioren &amp; Masters Meisterschaft | Petersberg<br/>
<a href="x.jpg">Plakat</a> | <a href="y.pdf">Ablaufplan</a></p>
<p>1. Halbjahr 2027</p>
<p>08. – 11.04.2027 | FIBO | Köln</p>
"""


def test_dbfv_schedule():
    ev = dbfv.parse_schedule(DBFV_TERMINE)
    assert [(e.start_date, e.end_date, e.name, e.venue) for e in ev] == [
        ("2026-10-17", None, "Int. Deutsche Jugend- Junioren & Masters Meisterschaft", "Petersberg"),
        ("2027-04-08", "2027-04-11", "FIBO", "Köln"),
    ]
    assert ev[0].federation == "DBFV" and ev[0].country == "Germany"


DBFV_PDF_LINES = """\
                                                 DBFV e.V.
                                                 BLV-BFK e.V.
                              INT. BAYERISCHE MEISTERSCHAFT
                                     22.11.2026 - Gersthofen
                     O F F I Z I E L L E   E R G E B N I S L I S T E
                              Männer Physique 1 - bis 175 cm
Platz        Nr          Name                     Studio/Ort                         RD1    RD2    RD3    Ergebnis
  1          103     Faridullah Hafizi        Team BLV / BY                            5      5      0       5
  2          101     Mawin Safi               Team BLV / BY                           12     12      0      12
  7          100     Laszlo Rendes            Eddis Fitness / BY                      33      0      0       0
   Σ=3
                              Männer Physique 2 - bis 180 cm
Platz        Nr          Name                     Studio/Ort                         RD1    RD2    RD3    Ergebnis
  1          110     Joshua Eleby             groupfit Fitnessstudio / BY              5      5      0       5
                                 DBFV e.V.
                              INT. BAYERISCHE MEISTERSCHAFT
                              Frauen Bikini 1 - bis 163 cm
Platz        Nr          Name                     Studio/Ort                         RD1    RD2    RD3    Ergebnis
  1          201     Anna Beispiel            Gym / BY                                 5      5      0       5
""".splitlines()


def test_dbfv_pdf_lines():
    c = dbfv.parse_result_lines(DBFV_PDF_LINES, pdf_url="https://www.dbfv.de/x.pdf")
    assert c.name == "Int. Bayerische Meisterschaft"
    assert (c.date, c.location, c.country, c.federation) == ("2026-11-22", "Gersthofen", "Germany", "DBFV")
    assert c.id == "2026/dbfv_2026_11_22_int_bayerische_meisterschaft"
    assert [d.name for d in c.divisions] == ["Männer Physique", "Frauen Bikini"]
    mp = c.divisions[0]
    assert [k.name for k in mp.classes] == ["bis 175 cm", "bis 180 cm"]
    first = mp.classes[0].placings
    assert [(p.place, p.athlete, p.club) for p in first] == [
        (1, "Faridullah Hafizi", "Team BLV / BY"), (2, "Mawin Safi", "Team BLV / BY"), (7, "Laszlo Rendes", "Eddis Fitness / BY")]
    assert c.divisions[1].classes[0].placings[0].athlete == "Anna Beispiel"


DBFV_DM_LINES = """\
                             Deutscher Bodybuilding- und Fitnessverband e.V.
                                        INT. DEUTSCHE MEISTERSCHAFT
                                                         28.11.2026, WIESLOCH
                           O F F I Z I E L L E   E R G E B N I S L I S T E
                                         MÄNNER PHYSIQUE I BIS 175 CM
Platz   Nr                Name                             Studio/Ort                Geboren      Gewicht/     R1    R2     R3     R4     Ergebnis
                                                                                                   Größe
 1      136  Faridullah Hafizi                   / Team BLV, BY                                       /        7      6      0      0         6
 2      139  Malvin Kirchner                     / Nutrition Lounge, NRW                              /        9      9      0      0         9
 Σ=2
                                        MÄNNER PHYSIQUE II BIS 180 CM
Platz   Nr                Name                             Studio/Ort                Geboren      Gewicht/     R1    R2     R3     R4     Ergebnis
                                                                                                   Größe
 1      151  Daniel Stumpe                       / Ost                                                /        7      0      0      0         7
 2      141 Alexander Jäger                      / Gym80 Ergolding                                    /         7      7      0      0
 Σ=2
                                 GESAMTSIEGER MÄNNER PHYSIQUE (8:1)
Platz   Nr                Name                              Studio/Ort                Geboren       Gewicht/    R1     R2     R3     R4
                                                                                                     Größe
        136  Faridullah Hafizi                                                                         /
 Σ=1
""".splitlines()

DBFV_2005_LINES = """\
Ergebnisliste
46. Deutsche Meisterschaft 2005
7. Mai 2005 in Germering
Platz   Startnr. Name                              Ort                       Platzziffer
Frauen-Fitness-Leistung
1       2        Monika Jühlen                     Darmstadt
Frauen bis 52 kg
1       12       Sabine Clot                       Mainz                     14
2       13       Tina Schüßler                     Weilheim                  23
""".splitlines()

DBFV_MULTILINE_TITLE = """\
                                                      BAYERISCHE
                                     BODYBUILDING & FITNESS
                                                 MEISTERSCHAFT
                                                     03.05.2026 - Gersthofen
                                                         BLV-BFK e.V.
                                        Männer Physique 1 - bis 175 cm
Platz     Nr                   Name                                     Studio/Ort                         RD1      RD2     RD3     Ergebnis
 1         92   Ali Reza Shahidani                     Team BLV (München) / (Bayern)                         5       0        0         5
""".splitlines()


def test_dbfv_dm_layout():
    c = dbfv.parse_result_lines(DBFV_DM_LINES, pdf_url="u")
    assert (c.name, c.date, c.location) == ("Int. Deutsche Meisterschaft", "2026-11-28", "Wiesloch")
    (mp,) = c.divisions
    assert mp.name == "Männer Physique"
    assert [k.name for k in mp.classes] == ["bis 175 cm", "bis 180 cm", "Overall"]
    assert [(p.place, p.athlete, p.club) for p in mp.classes[0].placings] == [
        (1, "Faridullah Hafizi", "Team BLV, BY"), (2, "Malvin Kirchner", "Nutrition Lounge, NRW")]
    assert [p.athlete for p in mp.classes[1].placings] == ["Daniel Stumpe", "Alexander Jäger"]  # single space after Nr
    assert mp.winner() == "Faridullah Hafizi"


def test_dbfv_2005_layout():
    c = dbfv.parse_result_lines(DBFV_2005_LINES, pdf_url="u")
    assert (c.name, c.date, c.location) == ("46. Deutsche Meisterschaft 2005", "2005-05-07", "Germering")
    assert [d.name for d in c.divisions] == ["Frauen-Fitness-Leistung", "Frauen"]
    assert c.divisions[1].classes[0].name == "bis 52 kg"
    assert [(p.place, p.athlete, p.club) for p in c.divisions[1].classes[0].placings] == [
        (1, "Sabine Clot", "Mainz"), (2, "Tina Schüßler", "Weilheim")]


def test_dbfv_multiline_title():
    c = dbfv.parse_result_lines(DBFV_MULTILINE_TITLE, pdf_url="u")
    assert c.name == "Bayerische Bodybuilding & Fitness Meisterschaft"
    assert c.divisions[0].classes[0].placings[0].club == "Team BLV (München) / (Bayern)"


def test_dbfv_pdf_without_date_is_skipped():
    assert dbfv.parse_result_lines(["Some flyer", "no results here"], pdf_url="u") is None


def test_dbfv_list_pdfs():
    html = '<a href="http://www.dbfv.de/wp-content/uploads/22.11.2026-Ergebnisse-X.pdf">a</a><a href="/Plakat.pdf">b</a>'
    assert dbfv.list_result_pdfs(html) == ["https://www.dbfv.de/wp-content/uploads/22.11.2026-Ergebnisse-X.pdf"]


NAC_TERMINE = """
<div class="event layout_upcoming">
  <time class="date" datetime="2027-05-01T15:00:00+02:00"><span>01.</span></time>
  <a href="termine/details/Ost-2027.html" title="Ostdeutsche Meisterschaft Frühjahr 2027 (Samstag, 01.05.2027, 15:00–20:00)">
    Ostdeutsche Meisterschaft Frühjahr 2027 </a>
  <p class="location">Ort: Stadthalle Walsrode, Robert-Koch-Straße 1, 29664 Walsrode</p>
</div>"""

NAC_DETAILS = """
<div class="event layout_list">
<h2><a href="" title="Int. Deutsche Meisterschaft - Herbst 2025 (08.11.2025 13:00–21:00)"></a></h2>
<p class="time"><time datetime="2025-11-08T13:00:00+01:00">08.11.2025</time></p>
<p class="location">Fontane Kulturzentrum, Königshorster Straße 6, 13439 Berlin Reinickendorf</p>
<div class="ce_text block">
<h2><strong>08.11.2025 (laut aktueller Wertungslisten)</strong></h2>
<p>&nbsp;</p>
<p>Body Master I (over 60)</p>
<p>1. Udo Haase</p><p>2. Manfred Schilke</p>
<p>(Ralph Becker-Heins. Jens Dörrie)</p>
<p>Body I</p>
<p>1. Manuel Höfling *</p><p>2. Marcel Buddenberg</p>
<p>(Maximilian Beck, Daniel Sturm DNF, )</p>
<p>Junioren</p>
<p>1. Fabian Schroth.</p>
</div></div>"""


def test_nac_schedule():
    (e,) = nac.parse_schedule(NAC_TERMINE)
    assert (e.name, e.start_date, e.city, e.country) == ("Ostdeutsche Meisterschaft Frühjahr 2027", "2027-05-01", "Walsrode", "Germany")
    assert e.url == "https://www.nac-germany.de/termine/details/Ost-2027.html"


def test_nac_details():
    c = nac.parse_details(NAC_DETAILS, url="u")
    assert (c.name, c.date, c.location, c.federation) == ("Int. Deutsche Meisterschaft - Herbst 2025", "2025-11-08", "Berlin Reinickendorf", "NAC")
    assert [d.name for d in c.divisions] == ["Body Master", "Body", "Junioren"]
    bm = c.divisions[0].classes[0]
    assert [(p.place, p.athlete) for p in bm.placings] == [(1, "Udo Haase"), (2, "Manfred Schilke"), (None, "Ralph Becker-Heins"), (None, "Jens Dörrie")]
    body = c.divisions[1].classes[0].placings
    assert body[0].athlete == "Manuel Höfling" and body[-1].athlete == "Daniel Sturm"
    assert c.divisions[2].classes[0].placings[0].athlete == "Fabian Schroth"
    assert c.divisions[1].winner() == "Manuel Höfling"
