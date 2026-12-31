"""Program Podaci u bazi: top-down pregled (ADR 0016).

Pobiranja -> domene pobiranja -> stranice i poddomene (hide/show
paneli) -> stranica (snimka lijevo, detalji desno). Svaki zaslon ima
pretraživanje i straničenje po 10. Samo prijavljeni; hr/en.
"""
import datetime
import html
import math
import json
import os
import sys
import urllib.parse

try:
    import i18n
except ImportError:
    from tvrdnje import i18n

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from api import podaci as api  # noqa: E402
from api import upravljanje as upravljanje_api  # noqa: E402

STATUSI = ("queued", "running", "paused", "done", "failed",
           "blocked_robots", "skipped", "cancelled")
STATUSI_POBIRANJA = ("draft", "active", "paused", "done")


def e(x):
    return html.escape(str(x if x is not None else ""))


def _spoji():
    import psycopg
    return psycopg.connect(os.environ["DATABASE_URL"])


def broj(vrijednost, lang):
    n = int(vrijednost or 0)
    return f"{n:,}".replace(",", "." if lang == "hr" else ",")


def datum(vrijednost, lang):
    if not vrijednost:
        return ""
    tekst = str(vrijednost)
    return tekst[:16].replace("T", " ")


def _trenutak(vrijednost):
    if isinstance(vrijednost, datetime.datetime):
        return vrijednost
    if not vrijednost:
        return None
    try:
        return datetime.datetime.fromisoformat(str(vrijednost))
    except ValueError:
        return None


def trajanje(pocetak, kraj):
    """Ukupno trajanje pobiranja (ADR 0053): '2d 12:45' (dani, sati:minute),
    kraće od dana samo sati i minute ('1:41'). Bez kraja (u tijeku) ili
    neispravnih datuma prazan tekst — ukupno još nije poznato."""
    p, k = _trenutak(pocetak), _trenutak(kraj)
    if p is None or k is None:
        return ""
    if (p.tzinfo is None) != (k.tzinfo is None):
        p = p.replace(tzinfo=None)
        k = k.replace(tzinfo=None)
    minute = int((k - p).total_seconds()) // 60
    if minute < 0:
        return ""
    dani, ostatak = divmod(minute, 24 * 60)
    sati, minute = divmod(ostatak, 60)
    if dani:
        return f"{dani}d {sati}:{minute:02d}"
    return f"{sati}:{minute:02d}"


def velicina(bajtova, lang):
    if bajtova is None:
        return "—"
    b = float(bajtova)
    for jedinica in ("B", "kB", "MB", "GB"):
        if b < 1024 or jedinica == "GB":
            tekst = f"{b:.0f}" if jedinica == "B" else f"{b:.1f}"
            if lang == "hr":
                tekst = tekst.replace(".", ",")
            return f"{tekst} {jedinica}"
        b /= 1024
    return f"{b:.1f} GB"


def _status(status, lang):
    if not status:
        return "—"
    kljuc = f"status_{status}"
    return e(i18n.t(kljuc, lang) if kljuc in i18n.PRIJEVODI else status)


def _filtri(putanja, polja, lang, skrivena=None):
    dijelovi = [f'<input type="hidden" name="{e(k)}" value="{e(v)}">'
                for k, v in (skrivena or {}).items()]
    for ime, oznaka, vrijednost, opcije in polja:
        if opcije is not None:
            opts = "".join(
                f'<option value="{e(v)}"{" selected" if str(v) == str(vrijednost) else ""}>'
                f'{e(o)}</option>' for v, o in opcije)
            dijelovi.append(
                f'<label>{e(oznaka)} <select name="{ime}">{opts}</select></label>')
        else:
            dijelovi.append(
                f'<label>{e(oznaka)} <input name="{ime}" '
                f'value="{e(vrijednost)}"></label>')
    return (f'<form class="filtri" method="get" action="{putanja}">'
            + "".join(dijelovi)
            + f'<button type="submit">{i18n.t("pretraga_oznaka", lang)}</button></form>')


def _tablica(zaglavlja, redovi, lang):
    if not redovi:
        return f'<p>{i18n.t("nema_rezultata", lang)}</p>'
    th = "".join(f"<th>{e(z)}</th>" for z in zaglavlja)
    return (f'<div class="tab-omot"><table><thead><tr>{th}</tr></thead>'
            f'<tbody>{"".join(redovi)}</tbody></table></div>')


def _stranicenje(par, rezultat, putanja, lang, parametar="page"):
    page, pages = rezultat["page"], rezultat["pages"]
    ukupno = (f'{i18n.t("ukupno_redova", lang)}: '
              f'{broj(rezultat["total"], lang)}')
    if pages <= 1:
        return f'<p class="meta">{ukupno}</p>'

    def veza(n, oznaka):
        p = dict(par); p[parametar] = str(n)
        return f'<a href="{putanja}?{urllib.parse.urlencode(p)}">{oznaka}</a>'

    dijelovi = []
    if page > 1:
        dijelovi.append(veza(page - 1, i18n.t("prethodna", lang)))
    dijelovi.append(f'{i18n.t("stranica_od", lang)} {page}/{pages} ({ukupno})')
    if page < pages:
        dijelovi.append(veza(page + 1, i18n.t("sljedeca", lang)))
    return '<p class="stranicenje">' + " · ".join(dijelovi) + "</p>"


def _mrvice(lang, *stavke):
    """stavke: [(url|None, oznaka)]"""
    dijelovi = [f'<a href="{e(u)}">{e(o)}</a>' if u else f"<strong>{e(o)}</strong>"
                for u, o in stavke]
    return '<p class="meta">' + " › ".join(dijelovi) + "</p>"


def _kartice(lang, stavke):
    return '<div class="kartice">' + "".join(
        f'<div class="kartica-stat"><div class="veliki">{broj(v, lang)}</div>'
        f'<div class="naziv">{e(n)}</div></div>' for n, v in stavke) + "</div>"


def _gumb_status(pobiranje, status, oznaka, povratak, lang):
    return (f'<form method="post" action="/upravljanje/val-status" '
            f'style="display:inline">'
            f'<input type="hidden" name="id" value="{pobiranje["id"]}">'
            f'<input type="hidden" name="status" value="{status}">'
            f'<input type="hidden" name="povratak" value="{e(povratak)}">'
            f'<button type="submit">{e(oznaka)}</button></form>')


def akcije_pobiranja(pobiranje, lang, povratak):
    """Upravljanje pobiranjem (prije program Valovi, ADR 0017)."""
    dijelovi = []
    if pobiranje["status"] == "paused":
        dijelovi.append(_gumb_status(pobiranje, "active",
                                     i18n.t("nastavi", lang), povratak, lang))
    elif pobiranje["status"] != "active":
        dijelovi.append(_gumb_status(pobiranje, "active",
                                     i18n.t("pokreni", lang), povratak, lang))
    if pobiranje["status"] == "active":
        dijelovi.append(_gumb_status(pobiranje, "paused",
                                     i18n.t("pauziraj", lang), povratak, lang))
    if pobiranje["status"] != "done":
        dijelovi.append(_gumb_status(pobiranje, "done",
                                     i18n.t("zavrsi", lang), povratak, lang))
    if pobiranje["status"] in ("draft", "paused"):
        dijelovi.append(
            f'<a href="/podaci/pobiranje/{pobiranje["id"]}/uredi">'
            f'{i18n.t("uredi_pobiranje", lang)}</a>')
    if pobiranje["status"] in ("draft", "paused", "done"):
        dijelovi.append(
            f'<details style="display:inline-block"><summary>'
            f'{i18n.t("obrisi_pobiranje", lang)}</summary>'
            f'<form method="post" action="/upravljanje/val-brisi" '
            f'onsubmit="var g=this.querySelector(\'button\');'
            f'g.disabled=true;g.textContent=\'{i18n.t("brise_se", lang)}\';'
            f'this.querySelector(\'.spinner\').hidden=false">'
            f'<input type="hidden" name="id" value="{pobiranje["id"]}">'
            f'<label>{i18n.t("obrisi_potvrda", lang)} '
            f'<input name="potvrda" required '
            f'placeholder="{e(pobiranje.get("name", ""))}"></label> '
            f'<button class="gumb-opasni" type="submit">'
            f'{i18n.t("obrisi", lang)}</button> '
            f'<span class="spinner" role="status" '
            f'aria-label="{i18n.t("brise_se", lang)}" hidden></span>'
            f'</form></details>')
    return " ".join(dijelovi)


VRSTE = (("pobiranje", "poslovi_pobiranje", "job_crawl"),
         ("embedding", "poslovi_embedding", "job_embedding"),
         ("ocr", "poslovi_ocr", "job_ocr"),
         ("snimke", "poslovi_snimke", "job_screenshots"),
         ("lighthouse", "poslovi_lighthouse", "job_lighthouse"),
         ("tehnologije", "poslovi_tehnologije", "job_technologies"),
         ("w3c", "poslovi_w3c", "job_w3c"),
         ("postkvantna", "poslovi_postkvantna", "job_post_quantum"))


def _opseg_select(ime, vrijednost, lang):
    opcije = "".join(
        f'<option value="{v}"{" selected" if v == vrijednost else ""}>'
        f'{i18n.t("opseg_" + v, lang)}</option>'
        for v in ("naslovnice", "sve"))
    return f'<select name="{ime}">{opcije}</select>'


def polja_vrsta_poslova(lang, pobiranje=None):
    """Checkboxi vrsta poslova + opsezi; bez pobiranja zadano samo
    pobiranje domena (ADR 0019)."""
    dijelovi = [f'<fieldset class="vrste-poslova">'
                f"<legend>{i18n.t('vrste_poslova', lang)}</legend>"]
    for kljuc, oznaka, stupac in VRSTE:
        ukljuceno = (bool(pobiranje.get(stupac)) if pobiranje
                     else kljuc in ("pobiranje", "tehnologije"))
        dijelovi.append(
            f'<label><input type="checkbox" name="vrsta_{kljuc}" value="1"'
            f'{" checked" if ukljuceno else ""}> '
            f'{i18n.t(oznaka, lang)}</label>')
    dijelovi.append(
        f'<label>{i18n.t("opseg_snimke", lang)} '
        + _opseg_select("snimke_opseg",
                        (pobiranje or {}).get("screenshot_scope"), lang)
        + "</label>")
    dijelovi.append(
        f'<label>{i18n.t("opseg_lighthouse", lang)} '
        + _opseg_select("lighthouse_opseg",
                        (pobiranje or {}).get("lighthouse_scope"), lang)
        + "</label>")
    dijelovi.append(
        f'<label>{i18n.t("opseg_w3c", lang)} '
        + _opseg_select("w3c_opseg",
                        (pobiranje or {}).get("w3c_scope"), lang)
        + "</label></fieldset>")
    return "".join(dijelovi)


def obrazac_novo_pobiranje(lang):
    """Lijevo vrste poslova jedna ispod druge, desno naziv, razine,
    opis (textarea), domene i datoteka (odluka vlasnika 2026-12-31)."""
    return f"""<form class="obrazac" method="post" action="/upravljanje/val-novi" enctype="multipart/form-data">
<div class="obrazac-raspored">
<div class="obrazac-stupac">
{polja_vrsta_poslova(lang)}
<p class="meta">{i18n.t("vrste_napomena", lang)}</p>
</div>
<div class="obrazac-stupac">
<label>{i18n.t("naziv", lang)} <input name="naziv" required autofocus></label>
<label>{i18n.t("razine", lang)} <input name="razine" type="number" value="1" min="1" max="6"></label>
<label>{i18n.t("opis", lang)} <textarea name="opis" rows="3"></textarea></label>
<label>{i18n.t("domene_pojedinacno", lang)}
<textarea name="domene" rows="4"></textarea></label>
<label>{i18n.t("datoteka_domena", lang)}
<input type="file" name="datoteka" accept=".csv,.json,.txt"></label>
<p><a href="/podaci/predlozak.csv">{i18n.t("predlozak_csv", lang)}</a> ·
<a href="/podaci/predlozak.json">{i18n.t("predlozak_json", lang)}</a></p>
</div>
</div>
<p class="obrazac-gumbi"><button class="gumb-primarni" type="submit">{i18n.t("stvori", lang)}</button>
<a class="gumb-odustani" href="/podaci">{i18n.t("odustani", lang)}</a></p></form>"""


def ekran_novo_pobiranje(lang):
    """Novo pobiranje na zasebnom zaslonu s mogućnošću odustanka."""
    return f"""<h1>{i18n.t("novo_pobiranje", lang)}</h1>
{_mrvice(lang, ("/podaci", i18n.t("podaci_pobiranja", lang)),
         (None, i18n.t("novo_pobiranje", lang)))}
<section class="panel obrazac-panel">{obrazac_novo_pobiranje(lang)}</section>"""


def obrazac_uredi_pobiranje(pobiranje, lang):
    """Promjena podataka pobiranja; samo pauzirano ili nacrt (ADR 0021).
    Aktivno/završeno: napomena da prvo mora biti zaustavljeno."""
    if pobiranje["status"] not in ("draft", "paused"):
        return f'<p class="meta">{i18n.t("uredi_napomena", lang)}</p>'
    return f"""<form class="obrazac" method="post" action="/upravljanje/val-uredi">
<input type="hidden" name="id" value="{pobiranje["id"]}">
<div class="obrazac-raspored">
<div class="obrazac-stupac">
{polja_vrsta_poslova(lang, pobiranje)}
</div>
<div class="obrazac-stupac">
<label>{i18n.t("naziv", lang)}
<input name="naziv" required value="{e(pobiranje.get("name", ""))}"></label>
<label>{i18n.t("razine", lang)}
<input name="razine" type="number" min="1" max="6"
 value="{pobiranje.get("levels_crawling", 1)}"></label>
<label>{i18n.t("opis", lang)}
<textarea name="opis" rows="3">{e(pobiranje.get("description") or "")}</textarea></label>
</div>
</div>
<p class="obrazac-gumbi"><button class="gumb-primarni" type="submit">{i18n.t("spremi_promjene", lang)}</button>
<a class="gumb-odustani" href="/podaci/pobiranje/{pobiranje["id"]}">{i18n.t("odustani", lang)}</a></p></form>"""


def prikazi_uredi_pobiranje(pobiranje, lang, kategorije=()):
    """Uredi pobiranje na zasebnom zaslonu (odluka vlasnika 2026-12-31):
    detalji pobiranja nemaju dio za uređivanje ni uvoz domena; oboje je
    ovdje, kad je pobiranje u nacrtu ili pauzirano."""
    uvoz = ""
    if pobiranje["status"] in ("draft", "paused"):
        uvoz = (f'<section class="panel obrazac-panel">'
                f'{obrazac_uvoz_domena(pobiranje, kategorije, lang)}'
                f'</section>')
    return f"""<h1>{i18n.t("uredi_pobiranje", lang)}</h1>
{_mrvice(lang, ("/podaci", i18n.t("podaci_pobiranja", lang)),
         (f'/podaci/pobiranje/{pobiranje["id"]}', pobiranje["name"]),
         (None, i18n.t("uredi_pobiranje", lang)))}
<section class="panel obrazac-panel">{obrazac_uredi_pobiranje(pobiranje, lang)}</section>
{uvoz}"""


def ekran_uredi_pobiranje(lang, crawling_id):
    with _spoji() as conn:
        pobiranje = api.get_crawling(conn, crawling_id)
        if not pobiranje:
            return (f'<p class="greska">'
                    f'{i18n.t("podaci_nema_pobiranja", lang)}</p>')
        kategorije = upravljanje_api.list_categories(
            conn, per_page=100)["items"]
    return prikazi_uredi_pobiranje(pobiranje, lang, kategorije)


def obrazac_uvoz_domena(pobiranje, kategorije, lang):
    opcije = "".join(
        f'<option value="{e(k["code"])}">{e(k["name_hr"])}</option>'
        for k in kategorije)
    return f"""<h2>{i18n.t("uvoz_domena", lang)}</h2>
<form class="obrazac" method="post" action="/upravljanje/val-uvoz" enctype="multipart/form-data">
<input type="hidden" name="id" value="{pobiranje["id"]}">
<textarea name="domene" rows="3" cols="40"
 placeholder="{i18n.t("uvoz_domena", lang)}"></textarea>
<label>{i18n.t("datoteka_domena", lang)}
<input type="file" name="datoteka" accept=".csv,.json,.txt"></label>
<p><a href="/podaci/predlozak.csv">{i18n.t("predlozak_csv", lang)}</a> ·
<a href="/podaci/predlozak.json">{i18n.t("predlozak_json", lang)}</a></p>
<select name="kategorija">{opcije}</select>
<p class="obrazac-gumbi"><button class="gumb-primarni" type="submit">{i18n.t("uvezi", lang)}</button></p></form>"""


# ------------------------------------------------------------- pobiranja
# Boje točaka karte prema broju poslužitelja na lokaciji (ADR 0060):
# svjetlija = manje, tamnija crvena (Knjiga standarda) = više.
_KARTA_BOJE = ("#e88a8d", "#d94f54", "#cc2229", "#8f161c")


def _karta_boja(broj_posluzitelja, najvise):
    udio = broj_posluzitelja / najvise if najvise else 0
    if udio <= 0.25:
        return _KARTA_BOJE[0]
    if udio <= 0.5:
        return _KARTA_BOJE[1]
    if udio <= 0.75:
        return _KARTA_BOJE[2]
    return _KARTA_BOJE[3]


# Pojednostavljeni obrisi kopna za kartu bez vanjskih plocica
# (lokalni sadrzaj, CSP): Europa i Hrvatska istaknuta. Koordinate
# su (lon, lat); dovoljne da se karta prepozna, ne za mjerenje.
_KOPNO_EUROPA = (
    (-9.5, 43.0), (-9.0, 37.0), (-6.0, 36.0), (-2.0, 36.7),
    (3.0, 42.4), (7.5, 43.6), (10.0, 44.0), (12.3, 45.6),
    (13.6, 45.6), (14.4, 45.3), (15.0, 44.3), (15.9, 43.7),
    (16.4, 43.5), (17.1, 43.0), (18.1, 42.65), (19.4, 42.0),
    (19.4, 40.4), (21.7, 40.0), (22.4, 37.0), (23.7, 36.4),
    (24.0, 38.0), (26.0, 38.4), (27.0, 40.4), (28.0, 41.2),
    (28.6, 44.0), (30.0, 46.4), (31.9, 46.6), (33.0, 48.0),
    (35.0, 55.0), (30.0, 60.0), (28.0, 66.0), (25.0, 71.0),
    (18.0, 69.0), (12.0, 65.0), (5.0, 60.0), (5.0, 58.0),
    (8.0, 57.5), (8.0, 55.0), (8.0, 53.6), (5.0, 53.4),
    (3.0, 51.4), (1.5, 50.8), (-1.8, 49.7), (-4.8, 48.4),
    (-1.8, 46.0), (-1.2, 43.4))
_HRVATSKA = (
    (13.5, 45.5), (13.9, 45.65), (14.6, 45.65), (15.0, 45.8),
    (15.7, 45.9), (16.0, 46.2), (16.4, 46.55), (16.9, 46.3),
    (17.5, 46.0), (18.5, 45.9), (19.45, 45.85), (19.0, 45.2),
    (18.0, 45.1), (17.0, 45.4), (16.0, 45.3), (16.5, 44.8),
    (17.0, 43.9), (17.8, 43.3), (18.0, 42.7), (18.45, 42.45),
    (18.1, 42.65), (17.1, 43.0), (16.4, 43.5), (15.9, 43.7),
    (15.0, 44.1), (15.0, 44.9), (14.4, 45.3))


def _karta_lokacije(c):
    lokacije = []
    for lok in c.get("lokacije") or []:
        try:
            lat = float(lok["latitude"])
            lon = float(lok["longitude"])
        except (KeyError, TypeError, ValueError):
            continue
        lokacije.append({**lok, "lat": lat, "lon": lon,
                         "posluzitelja": int(lok.get("posluzitelja") or 0),
                         "domena": int(lok.get("domena") or 0)})
    return lokacije


def _karta_svg(lokacije, lang):
    """Velika karta za siroki zaslon (ADR 0061): more, obrisi kopna
    i Hrvatske, tocke s oznakama gradova; boja i velicina prema
    broju posluzitelja na lokaciji (ADR 0060)."""
    naslov = i18n.t("karta_posluzitelja", lang)
    sirina, visina, rub = 1280, 760, 56
    lon_min = min(l["lon"] for l in lokacije)
    lon_max = max(l["lon"] for l in lokacije)
    lat_min = min(l["lat"] for l in lokacije)
    lat_max = max(l["lat"] for l in lokacije)
    # ako je ijedna lokacija u Hrvatskoj/blizu, okvir obuhvaca cijelu
    # Hrvatsku da se obrisi vide i prepoznaju
    if any(12.0 <= l["lon"] <= 20.5 and 41.5 <= l["lat"] <= 47.0
           for l in lokacije):
        lon_min, lon_max = min(lon_min, 12.4), max(lon_max, 19.9)
        lat_min, lat_max = min(lat_min, 42.0), max(lat_max, 46.9)
    raspon_lon = max(lon_max - lon_min, 6.0)
    raspon_lat = max(lat_max - lat_min, 4.5)
    # omjer stranica okvira uz cos(lat): obrisi nisu rastegnuti
    omjer = (sirina - 2 * rub) / (visina - 2 * rub)
    cos_lat = max(math.cos(math.radians((lat_min + lat_max) / 2)), 0.2)
    raspon_lon = max(raspon_lon, raspon_lat * omjer / cos_lat)
    sredina_lon = (lon_min + lon_max) / 2
    sredina_lat = (lat_min + lat_max) / 2
    lon_min = max(-180.0, sredina_lon - raspon_lon * 0.58)
    lon_max = min(180.0, sredina_lon + raspon_lon * 0.58)
    lat_min = max(-85.0, sredina_lat - raspon_lat * 0.58)
    lat_max = min(85.0, sredina_lat + raspon_lat * 0.58)

    def x(lon):
        return rub + (lon - lon_min) / (lon_max - lon_min) * (sirina - 2 * rub)

    def y(lat):
        return visina - rub - (lat - lat_min) / (lat_max - lat_min) \
            * (visina - 2 * rub)

    def poligon(tocke, klasa):
        pts = " ".join(f"{x(lon):.1f},{y(lat):.1f}" for lon, lat in tocke)
        return f'<polygon points="{pts}" class="{klasa}"/>'

    def korak(raspon):
        for k in (0.5, 1, 2, 5, 10, 20, 30, 60):
            if raspon / k <= 8:
                return k
        return 60

    mreza = []
    k = korak(lon_max - lon_min)
    vrijednost = math.ceil(lon_min / k) * k
    while vrijednost <= lon_max:
        mreza.append(
            f'<line x1="{x(vrijednost):.1f}" y1="{rub}" '
            f'x2="{x(vrijednost):.1f}" y2="{visina - rub}" '
            f'class="karta-mreza"/>'
            f'<text x="{x(vrijednost):.1f}" y="{visina - rub + 24}" '
            f'class="karta-oznaka" text-anchor="middle">'
            f'{vrijednost:g}°</text>')
        vrijednost += k
    k = korak(lat_max - lat_min)
    vrijednost = math.ceil(lat_min / k) * k
    while vrijednost <= lat_max:
        mreza.append(
            f'<line x1="{rub}" y1="{y(vrijednost):.1f}" '
            f'x2="{sirina - rub}" y2="{y(vrijednost):.1f}" '
            f'class="karta-mreza"/>'
            f'<text x="{rub - 8}" y="{y(vrijednost) + 5:.1f}" '
            f'class="karta-oznaka" text-anchor="end">{vrijednost:g}°</text>')
        vrijednost += k
    najvise = max(l["posluzitelja"] for l in lokacije) or 1
    tocke = []
    for lok in sorted(lokacije, key=lambda l: l["posluzitelja"]):
        mjesto = ", ".join(str(v) for v in (lok.get("city_name"),
                                            lok.get("country_code")) if v)
        opis = (f'{mjesto} — {broj(lok["posluzitelja"], lang)} '
                f'{i18n.t("karta_posluzitelja_broj", lang)}, '
                f'{broj(lok["domena"], lang)} '
                f'{i18n.t("karta_domena_broj", lang)} '
                f'({lok["lat"]:.5f}, {lok["lon"]:.5f})')
        polumjer = 10 + 18 * math.sqrt(lok["posluzitelja"] / najvise)
        cx, cy = x(lok["lon"]), y(lok["lat"])
        sidro = "end" if cx > sirina - 260 else "start"
        dx = -(polumjer + 8) if sidro == "end" else polumjer + 8
        oznaka = (f'<text x="{cx + dx:.1f}" y="{cy + 7:.1f}" '
                  f'class="karta-ime" text-anchor="{sidro}">'
                  f'{e(mjesto)} · {broj(lok["posluzitelja"], lang)}</text>'
                  if mjesto else "")
        tocke.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" '
            f'r="{polumjer:.1f}" fill="{_karta_boja(lok["posluzitelja"], najvise)}" '
            f'fill-opacity="0.88" stroke="#fff" stroke-width="3">'
            f'<title>{e(opis)}</title></circle>{oznaka}')
    legenda = "".join(
        f'<span class="karta-tocka" style="background:{boja}"></span>'
        for boja in _KARTA_BOJE)
    redovi = []
    for lok in sorted(lokacije,
                      key=lambda l: (-l["posluzitelja"], -l["domena"])):
        mjesto = ", ".join(str(v) for v in (lok.get("city_name"),
                                            lok.get("country_name")
                                            or lok.get("country_code")) if v)
        redovi.append(
            f'<li><span class="karta-tocka" '
            f'style="background:{_karta_boja(lok["posluzitelja"], najvise)}">'
            f'</span>{e(mjesto or "—")} '
            f'<span class="meta">({lok["lat"]:.5f}, {lok["lon"]:.5f})</span>'
            f'<strong>{broj(lok["posluzitelja"], lang)} '
            f'{i18n.t("karta_posluzitelja_broj", lang)}</strong></li>')
    return f"""<p class="meta">{i18n.t("karta_opis", lang)}</p>
<svg class="karta karta-siroka" viewBox="0 0 {sirina} {visina}" role="img"
 aria-label="{e(naslov)}">
<defs><clipPath id="karta-okvir"><rect x="{rub}" y="{rub}"
 width="{sirina - 2 * rub}" height="{visina - 2 * rub}"/></clipPath></defs>
<rect x="{rub}" y="{rub}" width="{sirina - 2 * rub}"
 height="{visina - 2 * rub}" class="karta-more"/>
<g clip-path="url(#karta-okvir)">{poligon(_KOPNO_EUROPA, "karta-kopno")}{poligon(_HRVATSKA, "karta-hrvatska")}{''.join(mreza)}{''.join(tocke)}</g>
<rect x="{rub}" y="{rub}" width="{sirina - 2 * rub}"
 height="{visina - 2 * rub}" class="karta-rub"/>
</svg>
<p class="karta-legenda">{i18n.t("karta_manje", lang)} {legenda}
{i18n.t("karta_vise", lang)}</p>
<ul class="karta-lokacije">{''.join(redovi)}</ul>"""


def _karta_posluzitelja(c, lang):
    """Panel pobiranja: poveznica na kartu u novom programu na
    sirokom zaslonu (ADR 0061); karta u uskom panelu nije bila
    vidljiva/prepoznatljiva."""
    return (f'<p class="karta-panel"><a class="gumb-odustani karta-gumb" '
            f'href="/podaci/pobiranje/{c["id"]}/karta" target="_blank" '
            f'rel="noopener">{i18n.t("karta_otvori", lang)}</a></p>')


def prikazi_kartu(lang, pobiranje, lokacije):
    """Novi program: karta posluzitelja jednog pobiranja preko
    cijele sirine zaslona (ADR 0061)."""
    c = {**pobiranje, "lokacije": lokacije}
    parsirane = _karta_lokacije(c)
    sadrzaj = (_karta_svg(parsirane, lang) if parsirane else
               f'<p class="meta">{i18n.t("karta_nema_lokacija", lang)}</p>')
    return f"""<h1>{i18n.t("karta_posluzitelja", lang)} — {e(pobiranje["name"])}</h1>
{_mrvice(lang, ("/podaci", i18n.t("podaci_pobiranja", lang)),
         (f'/podaci/pobiranje/{pobiranje["id"]}', pobiranje["name"]),
         (None, i18n.t("karta_posluzitelja", lang)))}
<section class="panel karta-zaslon">{sadrzaj}</section>"""


def ekran_karta(lang, crawling_id):
    with _spoji() as conn:
        pobiranje = api.get_crawling(conn, crawling_id)
        if not pobiranje:
            return (f'<p class="greska">'
                    f'{i18n.t("podaci_nema_pobiranja", lang)}</p>')
        lokacije = api.lokacije_pobiranja(conn, [crawling_id]).get(
            crawling_id, [])
    return prikazi_kartu(lang, pobiranje, lokacije)

def _panel_pobiranja(c, lang, sada=None):
    """Jedan panel pobiranja: zaglavlje, statistika, napredak, akcije."""
    if c.get("enddate"):
        kraj_html = (f'{i18n.t("podaci_kraj", lang)}: '
                     f'{e(datum(c["enddate"], lang))}')
        ukupno = trajanje(c.get("startdate"), c.get("enddate"))
        if ukupno:
            kraj_html += f' · {i18n.t("podaci_trajanje", lang)}: {ukupno}'
    elif c.get("status") == "active":
        # u tijeku: umjesto "u tijeku" koliko dugo do sada radi
        # (ADR 0054); vremena u bazi su UTC pa je i "sada" UTC
        dosada = trajanje(c.get("startdate"),
                          sada or datetime.datetime.now(datetime.timezone.utc))
        kraj_html = (f'{i18n.t("podaci_traje", lang)}: {dosada}' if dosada
                     else f'{i18n.t("podaci_kraj", lang)}: '
                          f'{i18n.t("podaci_u_tijeku", lang)}')
    else:
        kraj_html = (f'{i18n.t("podaci_kraj", lang)}: '
                     f'{i18n.t("podaci_u_tijeku", lang)}')
    ukupno_poslova = (int(c.get("gotove") or 0) + int(c.get("u_redu") or 0)
                      + int(c.get("u_tijeku") or 0)
                      + int(c.get("pale") or 0))
    postotak = (round(100 * int(c.get("gotove") or 0) / ukupno_poslova)
                if ukupno_poslova else 0)
    statistika = "".join(
        f'<div class="stat"><div class="stat-naziv">{e(naziv)}</div>'
        f'<div class="stat-broj">{e(vrijednost)}</div></div>'
        for naziv, vrijednost in (
            (i18n.t("podaci_domene", lang), broj(c["domene"], lang)),
            (i18n.t("podaci_poddomene", lang), broj(c["poddomene"], lang)),
            (i18n.t("podaci_stranice", lang), broj(c["stranice"], lang)),
            (i18n.t("podaci_dokumenti", lang), broj(c["dokumenti"], lang)),
            (i18n.t("podaci_resursi", lang), broj(c["resursi"], lang)),
            (i18n.t("razine", lang), broj(c["levels_crawling"], lang)),
            (i18n.t("podaci_disk", lang),
             velicina(c.get("disk_bajtova") or 0, lang))))
    vrste = "".join(
        f'<span class="oznaka">{i18n.t(oznaka, lang)}</span>'
        for _kljuc, oznaka, stupac in VRSTE if c.get(stupac))
    vrste_html = f'<p class="vrste">{vrste}</p>' if vrste else ""
    opis = f' · {e(c["description"])}' if c.get("description") else ""
    return f"""<section class="panel panel-pobiranje">
<div class="panel-zaglavlje">
<h3><a href="/podaci/pobiranje/{c["id"]}">{e(c["name"])}</a></h3>
<span class="status-oznaka s-pobiranje-{e(c["status"])}">{_status(c["status"], lang)}</span>
</div>
<p class="meta">#{c["id"]}{opis}</p>
<p class="meta">{i18n.t("podaci_pocetak", lang)}: {datum(c["startdate"], lang)} ·
{kraj_html}</p>
{vrste_html}
<div class="panel-statistika">{statistika}</div>
{_karta_posluzitelja(c, lang)}
<div class="napredak" role="progressbar" aria-valuenow="{postotak}"
 aria-valuemin="0" aria-valuemax="100"><div style="width:{postotak}%"></div></div>
<p class="meta">{broj(c["gotove"], lang)} {i18n.t("podaci_gotove", lang)} ·
{broj(c["u_redu"], lang)} {i18n.t("podaci_u_redu", lang)} ·
{broj(c["pale"], lang)} {i18n.t("podaci_pale", lang)} ({postotak}%)</p>
<div class="panel-podnozje">{akcije_pobiranja(c, lang, "/podaci")}</div>
</section>"""


def prikazi_pobiranja(par, lang, rez, sada=None):
    paneli = "".join(_panel_pobiranja(c, lang, sada) for c in rez["items"])
    if not paneli:
        paneli = f'<p>{i18n.t("nema_rezultata", lang)}</p>'
    else:
        paneli = f'<div class="paneli-pobiranja">{paneli}</div>'
    return f"""<h1>{i18n.t("nav_podaci", lang)}</h1>
<p class="meta">{i18n.t("podaci_opis", lang)}</p>
<h2>{i18n.t("podaci_pobiranja", lang)}</h2>
{_filtri("/podaci", [("q", i18n.t("podaci_pretraga_pobiranja", lang),
                       par.get("q", ""), None),
                      ("status", i18n.t("status", lang), par.get("status", ""),
                       [("", i18n.t("sve", lang))]
                       + [(s, i18n.t(f"status_{s}", lang))
                          for s in STATUSI_POBIRANJA])], lang)}
{paneli}
{_stranicenje(par, rez, "/podaci", lang)}
<p><a class="gumb-primarni" href="/podaci/novo">{i18n.t("novo_pobiranje", lang)}</a></p>"""


def ekran_pobiranja(par, lang):
    with _spoji() as conn:
        rez = api.list_crawlings(conn, search=par.get("q", ""),
                                 status=par.get("status", ""),
                                 page=int(par.get("page", 1) or 1))
    return prikazi_pobiranja(par, lang, rez)


# ---------------------------------------------------------------- domene
def prikazi_domene(par, lang, pobiranje, rez):
    putanja = f'/podaci/pobiranje/{pobiranje["id"]}'
    redovi = []
    for d in rez["items"]:
        redovi.append(
            f'<tr><td><a href="/podaci/domena/{d["id"]}">'
            f'<strong>{e(d["host"])}</strong></a>'
            f'<br><span class="meta">{e(d["realurl"] or "")}</span></td>'
            f'<td>{_status(d["status"], lang)}</td>'
            f'<td>{e(d["source"] or "")}</td>'
            f'<td>{broj(d["stranice"], lang)}</td>'
            f'<td>{broj(d["poddomene"], lang)}</td>'
            f'<td>{broj(d["dokumenti"], lang)}</td>'
            f'<td>{broj(d["resursi"], lang)}</td></tr>')
    return f"""<h1>{i18n.t("nav_podaci", lang)}</h1>
{_mrvice(lang, ("/podaci", i18n.t("podaci_pobiranja", lang)),
         (None, pobiranje["name"]))}
<p class="meta">{_status(pobiranje["status"], lang)} · {i18n.t("razine", lang)} {pobiranje["levels_crawling"]} · {datum(pobiranje["startdate"], lang)} – {datum(pobiranje["enddate"], lang) or i18n.t("podaci_u_tijeku", lang)}</p>
<p>{akcije_pobiranja(pobiranje, lang, putanja)}</p>
<h2>{i18n.t("podaci_domene", lang)}</h2>
{_filtri(putanja, [("q", i18n.t("podaci_pretraga_domene", lang),
                     par.get("q", ""), None),
                    ("status", i18n.t("status", lang), par.get("status", ""),
                     [("", i18n.t("sve", lang))]
                     + [(s, i18n.t(f"status_{s}", lang)) for s in STATUSI])], lang)}
{_tablica([i18n.t("domena", lang), i18n.t("status", lang),
           i18n.t("izvor", lang), i18n.t("podaci_stranice", lang),
           i18n.t("podaci_poddomene", lang), i18n.t("podaci_dokumenti", lang),
           i18n.t("podaci_resursi", lang)], redovi, lang)}
{_stranicenje(par, rez, putanja, lang)}"""


def ekran_domene(par, lang, crawling_id):
    with _spoji() as conn:
        pobiranje = api.get_crawling(conn, crawling_id)
        if not pobiranje:
            return f'<p class="greska">{i18n.t("podaci_nema_pobiranja", lang)}</p>'
        rez = api.list_crawling_domains(
            conn, crawling_id, search=par.get("q", ""),
            status=par.get("status", ""),
            page=int(par.get("page", 1) or 1))
    return prikazi_domene(par, lang, pobiranje, rez)


# ------------------------------------------- domena: stranice i poddomene
def _lh_tekst(stranica):
    ocjene = [stranica.get(f"lh_{k}") for k in
              ("performance", "accessibility", "best_practices", "seo")]
    if all(o is None for o in ocjene):
        return "—"
    return " / ".join("—" if o is None else str(int(o)) for o in ocjene)


def _w3c_tekst(stranica, lang):
    if stranica.get("w3c_greske") is None:
        return "—"
    valjano = (i18n.t("podaci_valjano", lang) if stranica.get("w3c_valjano")
               else i18n.t("podaci_nije_valjano", lang))
    return (f'{valjano} · {broj(stranica["w3c_greske"], lang)} '
            f'{i18n.t("w3c_greske", lang)} · '
            f'{broj(stranica.get("w3c_upozorenja"), lang)} '
            f'{i18n.t("w3c_upozorenja", lang)}')


def _stat_vrijednost(v, lang):
    if v is None or v == "" or v == [] or v == {}:
        return "—"
    if isinstance(v, bool):
        return i18n.t("stat_da" if v else "stat_ne", lang)
    if isinstance(v, (list, tuple)):
        return "<br>".join(e(x) for x in v)
    if isinstance(v, dict):
        return "<br>".join(f"{e(k)}: {e(x)}" for k, x in v.items())
    if isinstance(v, str) and v[:1] in "{[":
        try:
            return _stat_vrijednost(json.loads(v), lang)
        except ValueError:
            pass
    if hasattr(v, "strftime"):
        return e(v.strftime("%Y-%m-%d %H:%M"))
    return e(datum(v, lang) if "T" in str(v)[:20] and ":" in str(v) else v)


def _pq_polja(domena, lang):
    """Zadnje postkvantno mjerenje domene (domain_pq_tls, ADR 0052).

    Bez mjerenja jedna jasna napomena umjesto niza crtica."""
    if not domena.get("pq_measured_at") and not domena.get("pq_mjerenja"):
        return [("stat_pq_podrzano", i18n.t("stat_pq_nema", lang))]
    podrzano = domena.get("pq_supported")
    return [
        ("stat_pq_podrzano",
         i18n.t("pq_podrzano", lang) if podrzano
         else i18n.t("pq_nije", lang)),
        ("stat_pq_grupe", domena.get("pq_groups")),
        ("stat_pq_dogovorena", domena.get("pq_negotiated_group")),
        ("stat_pq_ispitivane", domena.get("pq_probed_groups")),
        ("stat_pq_tls", domena.get("pq_tls_version")),
        ("stat_pq_cipher", domena.get("pq_cipher")),
        ("stat_pq_host", domena.get("pq_hostname")),
        ("stat_pq_port", domena.get("pq_port")),
        ("stat_pq_mjereno", domena.get("pq_measured_at")),
        ("stat_pq_mjerenja", domena.get("pq_mjerenja")),
        ("stat_pq_cert_subjekt", domena.get("pq_cert_subject")),
        ("stat_pq_cert_izdavatelj", domena.get("pq_cert_issuer")),
        ("stat_pq_cert_od", domena.get("pq_cert_not_before")),
        ("stat_pq_cert_do", domena.get("pq_cert_not_after")),
        ("stat_pq_cert_potpis", domena.get("pq_cert_signature_algorithm")),
        ("stat_pq_cert_kljuc", domena.get("pq_cert_public_key_algorithm")),
        ("stat_pq_cert_velicina", domena.get("pq_cert_key_size")),
        ("stat_pq_cert_san", domena.get("pq_cert_san")),
        ("stat_pq_greska", domena.get("pq_error")),
    ]


def _panel_statistike_domene(domena, lang):
    """Svi podaci crawling_domain + zadnje postkvantno mjerenje
    (domain_pq_tls) u zatvorenom show/hide panelu (ADR 0038/0052)."""
    grupe = [
        ("stat_posao", [
            ("stat_id", domena.get("id")),
            ("stat_domena", domena.get("domainname")),
            ("podaci_pobiranje", domena.get("pobiranje")),
            ("stat_realurl", domena.get("realurl")),
            ("stat_status", domena.get("status")),
            ("stat_izvor", domena.get("source")),
            ("stat_kategorija", domena.get("kategorija")),
            ("stat_prioritet", domena.get("priority")),
            ("stat_pokusaji", domena.get("attempts")),
            ("stat_zakljucao", domena.get("locked_by")),
            ("stat_zakljucano", domena.get("locked_at")),
            ("podaci_pocetak", domena.get("startdate")),
            ("podaci_kraj", domena.get("enddate")),
            ("stat_zadnja_greska", domena.get("last_error")),
            ("stat_napomene", domena.get("remarks")),
            ("stat_tip_domene", domena.get("domain_type")),
            ("stat_tld", domena.get("tld")),
            ("stat_poddomena", domena.get("is_subdomain")),
            ("stat_aliasi", ", ".join(domena.get("aliasi") or []) or None),
            ("stat_stvoreno", domena.get("created_at")),
            ("stat_provjereno", domena.get("domain_stats_checked_at")),
            ("stat_tehnologije_provjereno",
             domena.get("technologies_checked_at")),
        ]),
        ("stat_http", [
            ("stat_http_greska",
             domena.get("remarks")
             if domena.get("status_code") is None
             or "SSL" in (domena.get("remarks") or "") else None),
            ("stat_status_kod", domena.get("status_code")),
            ("stat_status_razlog", domena.get("status_reason")),
            ("stat_odziv", domena.get("response_time_ms")),
            ("stat_kodiranje", domena.get("detected_encoding")),
            ("stat_velicina", velicina(domena.get("content_length_bytes"), lang)
             if domena.get("content_length_bytes") is not None else None),
            ("stat_preusmjeravanja", domena.get("redirect_chain")),
            ("stat_server", domena.get("server_header")),
            ("stat_content_type", domena.get("content_type_header")),
            ("stat_zaglavlja", domena.get("response_headers_jsonb")),
            ("stat_kolacici", domena.get("cookies_jsonb")),
            ("stat_ipv4", domena.get("ipv4_address")),
            ("stat_ipv6", domena.get("ipv6_address")),
        ]),
        ("stat_geo", [
            ("stat_geo_ip", domena.get("geo_ip")),
            ("stat_geo_lat", domena.get("geo_latitude")),
            ("stat_geo_lon", domena.get("geo_longitude")),
            ("stat_geo_drzava", " ".join(x for x in (
                domena.get("geo_country_name"),
                f"({domena['geo_country_code']})"
                if domena.get("geo_country_code") else None) if x) or None),
            ("stat_geo_grad", domena.get("geo_city_name")),
            ("stat_geo_zona", domena.get("geo_time_zone")),
            ("stat_geo_izvor", domena.get("geo_source")
             if domena.get("geo_latitude") is not None else None),
        ]),
        ("stat_whois", [
            ("stat_registrirano", domena.get("registered_at_carnet")),
            ("stat_tip_registranta", domena.get("registrant_type")),
            ("stat_registrant", domena.get("registrant_name")),
            ("stat_adresa", domena.get("registrant_address")),
            ("stat_whois_server", domena.get("whois_server")),
            ("stat_registrar_url", domena.get("registrar_url")),
            ("stat_whois_azurirano", domena.get("whois_updated_at")),
            ("stat_whois_istice", domena.get("whois_expiration_at")),
            ("stat_name_servers", domena.get("name_servers")),
            ("stat_whois_dump", domena.get("whois_full_dump_jsonb")),
        ]),
        ("stat_dns", [
            ("stat_ns", domena.get("ns_records")),
            ("stat_mx", domena.get("mx_records")),
            ("stat_txt", domena.get("txt_records")),
            ("stat_spf", domena.get("spf_record")),
            ("stat_dmarc", domena.get("dmarc_record")),
            ("stat_dnssec", domena.get("dnssec_enabled")),
            ("stat_ip_adrese", domena.get("resolved_ips")),
        ]),
        ("stat_postkvantna", _pq_polja(domena, lang)),
    ]
    dijelovi = []
    for naslov, polja in grupe:
        redovi = "".join(
            f"<tr><th>{e(i18n.t(kljuc, lang))}</th>"
            f"<td>{_stat_vrijednost(vrijednost, lang)}</td></tr>"
            for kljuc, vrijednost in polja)
        dijelovi.append(
            f"<h3>{e(i18n.t(naslov, lang))}</h3>"
            f'<table class="detalji">{redovi}</table>')
    return f"""<details class="panel">
<summary><h2 style="display:inline">{i18n.t("podaci_statistika_domene", lang)}</h2></summary>
{"".join(dijelovi)}
</details>"""


def prikazi_domenu(par, lang, domena, stranice, poddomene):
    putanja = f'/podaci/domena/{domena["id"]}'
    redovi_stranica = []
    for p in stranice["items"]:
        redovi_stranica.append(
            f'<tr><td><a href="/podaci/stranica/{p["id"]}">'
            f'<strong>{e(p["title"] or p["url"])}</strong></a>'
            f'<br><span class="meta">{e(p["url"])}</span></td>'
            f'<td>{p["level"]}</td>'
            f'<td>{e(str(p["status_code"] or "—"))}</td>'
            f'<td>{broj(p["dokumenti"], lang)}</td>'
            f'<td>{_lh_tekst(p)}</td>'
            f'<td>{_w3c_tekst(p, lang)}</td></tr>')
    panel_stranice = f"""<details class="panel" open>
<summary><h2 style="display:inline">{i18n.t("podaci_stranice", lang)} ({broj(stranice["total"], lang)})</h2></summary>
{_filtri(putanja, [("sq", i18n.t("podaci_pretraga_stranice", lang),
                     par.get("sq", ""), None)], lang,
          skrivena={"pq": par.get("pq", "")} if par.get("pq") else None)}
{_tablica([i18n.t("naslov_stranice", lang), i18n.t("razina", lang), "HTTP",
           i18n.t("podaci_dokumenti", lang), "Lighthouse", "W3C"],
          redovi_stranica, lang)}
{_stranicenje(par, stranice, putanja, lang, parametar="sp")}
</details>"""

    redovi_poddomena = []
    for s in poddomene["items"]:
        if s.get("klikabilna"):
            naziv = (f'<a href="/podaci/domena/{s["crawling_domain_id"]}">'
                     f'<strong>{e(s["host"])}</strong></a>')
            status = _status(s.get("status"), lang)
        else:
            naziv = f'<strong>{e(s["host"])}</strong>'
            status = (i18n.t("podaci_ne_pobire_se", lang)
                      if not s["host"].endswith(".hr")
                      else _status(s.get("status"), lang))
        redovi_poddomena.append(
            f'<tr><td>{naziv}</td><td>{status}</td>'
            f'<td>{broj(s.get("nalaza"), lang)}</td></tr>')
    panel_poddomene = f"""<details class="panel" open>
<summary><h2 style="display:inline">{i18n.t("podaci_poddomene", lang)} ({broj(poddomene["total"], lang)})</h2></summary>
{_filtri(putanja, [("pq", i18n.t("podaci_pretraga_poddomene", lang),
                     par.get("pq", ""), None)], lang,
          skrivena={"sq": par.get("sq", "")} if par.get("sq") else None)}
{_tablica([i18n.t("domena", lang), i18n.t("status", lang),
           i18n.t("podaci_nalaza", lang)], redovi_poddomena, lang)}
{_stranicenje(par, poddomene, putanja, lang, parametar="pp")}
</details>"""

    return f"""<h1>{e(domena["host"])}</h1>
{_mrvice(lang, ("/podaci", i18n.t("podaci_pobiranja", lang)),
         (f'/podaci/pobiranje/{domena["crawling_id"]}', domena["pobiranje"]),
         (None, domena["host"]))}
<p class="meta">{_status(domena["status"], lang)} · {e(domena["realurl"] or "")}</p>
{_kartice(lang, [(i18n.t("podaci_stranice", lang), domena["stranice"]),
                  (i18n.t("podaci_poddomene", lang), poddomene["total"]),
                  (i18n.t("podaci_dokumenti", lang), domena["dokumenti"]),
                  (i18n.t("podaci_resursi", lang), domena["resursi"])])}
{_panel_statistike_domene(domena, lang)}
<div class="raspored-stupac">{panel_stranice}{panel_poddomene}</div>"""


def ekran_domena(par, lang, cd_id):
    with _spoji() as conn:
        domena = api.get_crawling_domain(conn, cd_id)
        if not domena:
            return f'<p class="greska">{i18n.t("podaci_nema_domene", lang)}</p>'
        stranice = api.list_domain_pages(
            conn, cd_id, search=par.get("sq", ""),
            page=int(par.get("sp", 1) or 1))
        poddomene = api.list_subdomains(
            conn, domena, search=par.get("pq", ""),
            page=int(par.get("pp", 1) or 1))
    return prikazi_domenu(par, lang, domena, stranice, poddomene)


# --------------------------------------------------------------- stranica
def _redak(oznaka, vrijednost):
    return f'<tr><th>{e(oznaka)}</th><td>{vrijednost}</td></tr>'


def prikazi_stranicu(par, lang, stranica, dokumenti, resursi=None):
    putanja = f'/podaci/stranica/{stranica["id"]}'
    snimka = stranica.get("snimka")
    if snimka and snimka.get("status") == "ok":
        snimka_url = snimka.get("url") or f'/snimka/{snimka["id"]}'
        meta_snimke = " · ".join(x for x in [
            datum(snimka.get("ts"), lang),
            (f'{snimka["sirina"]}×{snimka["visina"]}'
             if snimka.get("sirina") and snimka.get("visina") else ""),
            velicina(snimka.get("velicina"), lang)
            if snimka.get("velicina") else ""] if x and x != "—")
        lijevo = f"""<h2>{i18n.t("podaci_snimka", lang)}</h2>
<a href="{e(snimka_url)}" target="_blank" rel="noopener">
<img class="snimka" src="{e(snimka_url)}"
 alt="{e(i18n.t("podaci_snimka", lang))} {e(stranica["host"])}" loading="lazy"></a>
<p class="meta">{e(meta_snimke)}</p>"""
    else:
        lijevo = f"""<h2>{i18n.t("podaci_snimka", lang)}</h2>
<p>{i18n.t("podaci_nema_snimke", lang)}</p>"""

    tehnologije = stranica.get("tehnologije") or []
    if tehnologije:
        tech = ", ".join(
            e(t["technology_name"])
            + (f' {e(t["version"])}' if t.get("version") else "")
            + f' <span class="meta">({e(t["category_name"])})</span>'
            for t in tehnologije)
    else:
        tech = e(i18n.t("podaci_nema_tehnologija", lang))

    w3c = stranica.get("w3c")
    if w3c:
        w3c_tekst = (
            f'{i18n.t("podaci_valjano", lang) if w3c.get("html_valid") else i18n.t("podaci_nije_valjano", lang)}'
            f' · HTML {broj(w3c.get("html_errors"), lang)} {i18n.t("w3c_greske", lang)}, '
            f'{broj(w3c.get("html_warnings"), lang)} {i18n.t("w3c_upozorenja", lang)}'
            f' · CSS {broj(w3c.get("css_errors"), lang)} {i18n.t("w3c_greske", lang)}, '
            f'{broj(w3c.get("css_warnings"), lang)} {i18n.t("w3c_upozorenja", lang)}')
    else:
        w3c_tekst = e(i18n.t("podaci_nema_w3c", lang))

    lh = stranica.get("lighthouse")
    if lh and lh.get("performance") is not None:
        lh_tekst = (
            f'Performance {int(lh["performance"])} · '
            f'Accessibility {int(lh["accessibility"])} · '
            f'Best practices {int(lh["best_practices"])} · '
            f'SEO {int(lh["seo"])}')
        if lh.get("lcp_ms") is not None:
            lh_tekst += f'<br><span class="meta">LCP {broj(lh["lcp_ms"], lang)} ms</span>'
    else:
        lh_tekst = e(i18n.t("podaci_nema_lighthouse", lang))

    detalji = "".join([
        _redak(i18n.t("naslov_stranice", lang),
               f'<strong>{e(stranica["title"] or "—")}</strong>'),
        _redak("URL", f'<a href="{e(stranica["url"])}" target="_blank" rel="noopener noreferrer">{e(stranica["url"])}</a>'),
        _redak(i18n.t("status", lang),
               e(str(stranica["status_code"] or "—"))),
        _redak(i18n.t("velicina", lang),
               e(velicina(stranica.get("html_bytes"), lang))
               + (f' · {e(i18n.t("datoteka_obrisana", lang))}'
                  if stranica.get("file_deleted_at") else "")),
        _redak(i18n.t("razina", lang), e(str(stranica["level"]))),
        _redak(i18n.t("jezik_stranice", lang), e(stranica.get("lang") or "—")),
        _redak(i18n.t("podaci_tehnologije", lang), tech),
        _redak("W3C", w3c_tekst),
        _redak("Lighthouse", lh_tekst),
        _redak(i18n.t("podaci_dokumenti", lang),
               broj(stranica.get("dokumenti"), lang)),
        _redak(i18n.t("podaci_resursi", lang),
               f'<a href="#resursi">{broj(stranica.get("resursi"), lang)}</a>'),
        _redak(i18n.t("zadnje_pobiranje", lang),
               e(datum(stranica.get("timestamp"), lang))),
    ])
    desno = f"""<h2>{i18n.t("podaci_detalji", lang)}</h2>
<div class="tab-omot"><table><tbody>{detalji}</tbody></table></div>"""

    redovi_dokumenata = []
    for d in dokumenti["items"]:
        redovi_dokumenata.append(
            f'<tr><td><a href="{e(d["resource_url"])}">{e(d["resource_url"])}</a></td>'
            f'<td>{e(d["file_type"] or "")}</td>'
            f'<td>{e(velicina(d.get("file_size_bytes"), lang))}</td>'
            f'<td>{e(d.get("tekst_status") or "—")} '
            f'({broj(d.get("char_count"), lang)} {i18n.t("znakova", lang)})'
            + (f' · {e(i18n.t("datoteka_obrisana", lang))}'
               if d.get("file_deleted_at") else "")
            + '</td></tr>')
    panel_dokumenti = f"""<details class="panel" open>
<summary><h2 style="display:inline">{i18n.t("podaci_dokumenti", lang)} ({broj(dokumenti["total"], lang)})</h2></summary>
{_filtri(putanja, [("q", i18n.t("podaci_pretraga_dokumenta", lang),
                     par.get("q", ""), None)], lang)}
{_tablica([i18n.t("datoteka", lang), i18n.t("tip", lang),
           i18n.t("velicina", lang), i18n.t("tekst_status", lang)],
          redovi_dokumenata, lang)}
{_stranicenje(par, dokumenti, putanja, lang)}
</details>"""

    resursi = resursi or {"items": [], "total": 0, "page": 1, "pages": 1}
    redovi_resursa = []
    for r in resursi["items"]:
        redovi_resursa.append(
            f'<tr><td><a href="{e(r["resource_url"])}" target="_blank" '
            f'rel="noopener noreferrer">{e(r["resource_url"])}</a></td>'
            f'<td>{e(r.get("resource_type") or "")}</td>'
            f'<td>{e(r.get("file_type") or "")}</td>'
            f'<td>{e(velicina(r.get("file_size_bytes"), lang))}</td>'
            f'<td>{e(str(r.get("status_code") or "—"))}'
            + (f' · {e(i18n.t("datoteka_obrisana", lang))}'
               if r.get("file_deleted_at") else "")
            + '</td></tr>')
    panel_resursi = f"""<details class="panel" id="resursi" open>
<summary><h2 style="display:inline">{i18n.t("podaci_resursi", lang)} ({broj(resursi["total"], lang)})</h2></summary>
{_filtri(putanja, [("rq", i18n.t("podaci_pretraga_resursa", lang),
                     par.get("rq", ""), None)], lang)}
{_tablica([i18n.t("datoteka", lang), i18n.t("podaci_vrsta_resursa", lang),
           i18n.t("tip", lang), i18n.t("velicina", lang),
           i18n.t("status", lang)], redovi_resursa, lang)}
{_stranicenje(par, resursi, putanja, lang, parametar="rpage")}
</details>"""

    redovi_w3c = "".join(
        f'<tr><td>{e(g["kind"].upper())}</td><td>{e(g["type"])}</td>'
        f'<td>{e(g["message"])}'
        + (f'<br><span class="meta">{e(g["resource_url"])}</span>'
           if g.get("resource_url") else "")
        + (f'<br><code>{e(g["extract"])}</code>' if g.get("extract") else "")
        + f'</td><td style="text-align:right">'
          f'{g["line_no"] if g.get("line_no") is not None else "—"}'
          f'/{g["column_no"] if g.get("column_no") is not None else "—"}'
          f'</td></tr>'
        for g in stranica.get("w3c_greske_detalji") or [])
    panel_w3c = ""
    if redovi_w3c:
        panel_w3c = f"""<details class="panel">
<summary><h2 style="display:inline">{i18n.t("w3c_detalji", lang)} ({broj(len(stranica.get("w3c_greske_detalji") or []), lang)})</h2></summary>
{_tablica([i18n.t("vrsta", lang), i18n.t("tip", lang),
           i18n.t("poruka", lang), i18n.t("w3c_redak", lang)],
          [redovi_w3c], lang)}
</details>"""

    return f"""<h1>{e(stranica["title"] or stranica["url"])}</h1>
{_mrvice(lang, ("/podaci", i18n.t("podaci_pobiranja", lang)),
         (f'/podaci/pobiranje/{stranica["crawling_id"]}', stranica["pobiranje"]),
         (f'/podaci/domena/{stranica["crawling_domain_id"]}', stranica["host"]),
         (None, stranica["title"] or stranica["url"]))}
<div class="detalji"><div class="panel">{lijevo}</div>
<div class="panel">{desno}</div></div>
<div style="margin-top:1.4rem">{panel_dokumenti}</div>
<div style="margin-top:1.4rem">{panel_resursi}</div>
<div style="margin-top:1.4rem">{panel_w3c}</div>"""


def ekran_stranica(par, lang, page_id):
    with _spoji() as conn:
        stranica = api.get_page(conn, page_id)
        if not stranica:
            return f'<p class="greska">{i18n.t("podaci_nema_stranice", lang)}</p>'
        dokumenti = api.list_page_documents(
            conn, page_id, search=par.get("q", ""),
            page=int(par.get("page", 1) or 1))
        resursi = api.list_page_resources(
            conn, page_id, search=par.get("rq", ""),
            page=int(par.get("rpage", 1) or 1))
    return prikazi_stranicu(par, lang, stranica, dokumenti, resursi)
