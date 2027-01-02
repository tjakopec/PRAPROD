"""Program Podaci u bazi: top-down pregled (ADR 0016).

Pobiranja -> domene pobiranja -> stranice i poddomene (hide/show
paneli) -> stranica (snimka lijevo, detalji desno). Svaki zaslon ima
pretraživanje i straničenje po 10. Samo prijavljeni; hr/en.
"""
import datetime
import hashlib
import html
import math
import json
import os
import sys
import urllib.parse

try:
    import dns_posta_procjena
    import i18n
    import postkvantna_procjena
except ImportError:
    from tvrdnje import dns_posta_procjena
    from tvrdnje import i18n
    from tvrdnje import postkvantna_procjena

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from api import podaci as api  # noqa: E402
from api import upravljanje as upravljanje_api  # noqa: E402

# Hash JS-a karte u URL-u (kao CSS, ADR 0025): promjena sadrzaja
# daje novi URL, pa preglednik ne drzi staru verziju u cacheu.
try:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "static", "karta-posluzitelja.js"),
              "rb") as _f:
        KARTA_JS_HASH = hashlib.sha256(_f.read()).hexdigest()[:12]
except OSError:
    KARTA_JS_HASH = "0"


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
            + f'<button type="submit">{i18n.t("trazi", lang)}</button></form>')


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


def _gumb_zavrsi(pobiranje, lang, povratak):
    """Završi (ADR 0114): omogućeno samo na pauziranom pobiranju,
    inače vidljiv ali onemogućen gumb. Klik na pauziranom otvara
    modalni panel potvrde s brojem neodrađenih domena."""
    if pobiranje["status"] != "paused":
        return (f'<button type="submit" disabled class="gumb-onemogucen" '
                f'title="{e(i18n.t("zavrsi_samo_pauzirano", lang))}">'
                f'{e(i18n.t("zavrsi", lang))}</button>')
    modal_id = f'zavrsi-modal-{pobiranje["id"]}'
    neodradene = pobiranje.get("neodradene")
    if neodradene is None:
        neodradene = (pobiranje.get("u_redu") or 0) + \
            (pobiranje.get("u_tijeku") or 0)
    tekst = i18n.t("zavrsi_potvrda_tekst", lang).format(
        broj=broj(neodradene, lang))
    return (
        f'<button type="button" '
        f'onclick="document.getElementById(\'{modal_id}\').showModal()">'
        f'{e(i18n.t("zavrsi", lang))}</button>'
        f'<dialog id="{modal_id}" class="zavrsi-modal">'
        f'<h2>{e(i18n.t("zavrsi_potvrda_naslov", lang))}</h2>'
        f'<p>{e(tekst)}</p>'
        f'<form method="post" action="/upravljanje/val-status" '
        f'style="display:inline">'
        f'<input type="hidden" name="id" value="{pobiranje["id"]}">'
        f'<input type="hidden" name="status" value="done">'
        f'<input type="hidden" name="povratak" value="{e(povratak)}">'
        f'<button type="submit">{e(i18n.t("zavrsi", lang))}</button></form> '
        f'<form method="dialog" style="display:inline">'
        f'<button type="submit">{e(i18n.t("odustani", lang))}</button>'
        f'</form></dialog>')


def akcije_pobiranja(pobiranje, lang, povratak):
    """Upravljanje pobiranjem (prije program Valovi, ADR 0017)."""
    dijelovi = []
    if pobiranje["status"] == "paused":
        dijelovi.append(_gumb_status(pobiranje, "active",
                                     i18n.t("nastavi", lang), povratak, lang))
    elif pobiranje["status"] == "done":
        # ADR 0116: završeno se ne pokreće ponovno, ide Novi nacrt.
        dijelovi.append(
            f'<button type="submit" disabled class="gumb-onemogucen" '
            f'title="{e(i18n.t("zavrseno_ne_pokrece", lang))}">'
            f'{e(i18n.t("pokreni", lang))}</button>')
    elif pobiranje["status"] != "active":
        dijelovi.append(_gumb_status(pobiranje, "active",
                                     i18n.t("pokreni", lang), povratak, lang))
    if pobiranje["status"] == "active":
        dijelovi.append(_gumb_status(pobiranje, "paused",
                                     i18n.t("pauziraj", lang), povratak, lang))
    if pobiranje["status"] != "done":
        dijelovi.append(_gumb_zavrsi(pobiranje, lang, povratak))
    # Novi nacrt desno od Završi (ADR 0106): kopija u nacrtu.
    dijelovi.append(
        f'<form method="post" action="/upravljanje/val-novi-nacrt" '
        f'style="display:inline">'
        f'<input type="hidden" name="id" value="{pobiranje["id"]}">'
        f'<button type="submit">{i18n.t("novi_nacrt", lang)}</button></form>')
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
         ("postkvantna", "poslovi_postkvantna", "job_post_quantum"),
         ("semantika", "poslovi_semantika", "job_semantics"),
         ("sigurnost", "poslovi_sigurnost", "job_security_privacy"),
         ("graf", "poslovi_graf", "job_link_graph"),
         ("portovi", "poslovi_portovi", "job_port_scan"),
         ("preglednik", "poslovi_preglednik",
          "job_browser_security"),
         ("ai", "poslovi_ai", "job_ai_readiness"),
         ("mrezna", "poslovi_mrezna", "job_network_dns"),
         ("odrzivost", "poslovi_odrzivost", "job_green_web"))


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
        + "</label>")
    dijelovi.append(
        f'<label>{i18n.t("opseg_preglednik", lang)} '
        + _opseg_select(
            "preglednik_opseg",
            (pobiranje or {}).get("browser_security_scope"), lang)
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
<label>{i18n.t("broj_niti", lang)} <input name="niti" type="number" value="10" min="1" max="128"></label>
<label><input name="zadnja_razina_samo_poddomene" type="checkbox" value="1"> {i18n.t("zadnja_razina_samo_poddomene", lang)}</label>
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
<label>{i18n.t("broj_niti", lang)}
<input name="niti" type="number" min="1" max="128"
 value="{pobiranje.get("thread_count", 10)}"></label>
<label><input name="zadnja_razina_samo_poddomene" type="checkbox" value="1"{" checked" if pobiranje.get("last_level_subdomains_only") else ""}> {i18n.t("zadnja_razina_samo_poddomene", lang)}</label>
<label>{i18n.t("opis", lang)}
<textarea name="opis" rows="3">{e(pobiranje.get("description") or "")}</textarea></label>
</div>
</div>
<p class="obrazac-gumbi"><button class="gumb-primarni" type="submit">{i18n.t("spremi_promjene", lang)}</button>
<a class="gumb-odustani" href="/podaci/pobiranje/{pobiranje["id"]}">{i18n.t("odustani", lang)}</a></p></form>"""


def prikazi_uredi_pobiranje(pobiranje, lang, kategorije=(), domene=None,
                            par=None):
    """Uredi pobiranje na zasebnom zaslonu (odluka vlasnika 2026-12-31):
    detalji pobiranja nemaju dio za uređivanje ni uvoz domena; oboje je
    ovdje, kad je pobiranje u nacrtu ili pauzirano."""
    popis_domena = ""
    if pobiranje["status"] == "draft" and domene is not None:
        par = par or {}
        redovi = []
        for d in domene["items"]:
            redovi.append(
                f'<tr><td>{e(d["domainname"])}</td>'
                f'<td>{e(d.get("kategorija") or "")}</td>'
                f'<td><form method="post" '
                f'action="/upravljanje/val-domena-brisi" '
                f'style="display:inline">'
                f'<input type="hidden" name="id" '
                f'value="{pobiranje["id"]}">'
                f'<input type="hidden" name="posao_id" value="{d["id"]}">'
                f'<button class="gumb-opasni" type="submit">'
                f'{i18n.t("obrisi_domenu", lang)}</button></form></td></tr>')
        popis_domena = (
            f'<section class="panel"><h2>'
            f'{i18n.t("podaci_domene", lang)}</h2>'
            + _filtri(f'/podaci/pobiranje/{pobiranje["id"]}/uredi',
                      [("q_domene", i18n.t("domena", lang),
                        par.get("q_domene", ""), None)], lang)
            + _tablica([i18n.t("domena", lang),
                        i18n.t("kategorija", lang),
                        i18n.t("akcije", lang)], redovi, lang)
            + _stranicenje(par, domene,
                           f'/podaci/pobiranje/{pobiranje["id"]}/uredi',
                           lang, parametar="page_domene")
            + "</section>")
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
{popis_domena}
{uvoz}"""


def ekran_uredi_pobiranje(lang, crawling_id, par=None):
    par = par or {}
    with _spoji() as conn:
        pobiranje = api.get_crawling(conn, crawling_id)
        if not pobiranje:
            return (f'<p class="greska">'
                    f'{i18n.t("podaci_nema_pobiranja", lang)}</p>')
        kategorije = upravljanje_api.list_categories(
            conn, per_page=100)["items"]
        domene = None
        if pobiranje["status"] == "draft":
            try:
                stranica = int(par.get("page_domene", "1") or 1)
            except ValueError:
                stranica = 1
            domene = upravljanje_api.list_jobs(
                conn, search=par.get("q_domene", ""),
                wave_id=crawling_id, page=stranica, per_page=10,
                samo_pocetne=True)
    return prikazi_uredi_pobiranje(pobiranje, lang, kategorije,
                                   domene=domene, par=par)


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
                         "domena": int(lok.get("domena") or 0),
                         "domene_popis": [str(d) for d in
                                          lok.get("domene_popis") or []
                                          if d]})
    return lokacije


def _karta_cloud(cloud, lang):
    """Popis domena na cloud sustavu ispod karte (ADR 0070): ne
    crtaju se kao točke jer anycast IP rubnog poslužitelja nije
    lokacija ustanove (Cloudflare -> San Francisco)."""
    if not cloud:
        return ""
    dijelovi = []
    for sustav in cloud:
        naziv = (sustav.get("cloud_name_en") if lang == "en"
                 else sustav.get("cloud_name_hr")) \
            or sustav.get("cloud_name_hr") or sustav.get("cloud_code")
        domene = [str(d) for d in sustav.get("domene_popis") or [] if d]
        dijelovi.append(
            f'<li><strong>{e(naziv)}</strong> — '
            f'{broj(sustav.get("domena") or len(domene), lang)} '
            f'{i18n.t("karta_domena_broj", lang)}'
            + (f'<br><span class="meta">{e(", ".join(domene))}</span>'
               if domene else "")
            + "</li>")
    return f"""<h2>{i18n.t("karta_cloud_naslov", lang)}</h2>
<p class="meta">{i18n.t("karta_cloud_opis", lang)}</p>
<ul class="karta-lokacije">{''.join(dijelovi)}</ul>"""


def _karta_leaflet(lokacije, lang, cloud=None):
    """Velika karta za siroki zaslon (ADR 0062): Leaflet 1.9.4 iz
    lokalnih asseta (tvrdnje/static/leaflet-1.9.4), plocice
    OpenStreetMap; tocke s oznakama gradova, boja i velicina prema
    broju posluzitelja na lokaciji (ADR 0060). Popis lokacija ispod
    karte ostaje i bez JavaScripta. Klik na krug pokazuje domene/
    poddomene lokacije (do tri); vise od tri ima poveznicu
    "Vidi sve" koja otvara modalni panel s cijelim popisom i
    nazivom lokacije u zaglavlju (ADR 0066). Nazivi lokacija s
    brojem domena uz krugove pocetno se ne vide; ukljucuju se
    checkboxom "Naziv lokacije" na vrhu karte, krugovi se vide
    cijelo vrijeme (ADR 0108). Trazilica na vrhu karte filtrira
    lokacije po dijelu naziva domene: gumb "Filtriraj" ostavlja
    samo lokacije s domenom koja sadrzi uneseni dio naziva,
    prazan upis vraca sve lokacije (ADR 0112)."""
    najvise = max(l["posluzitelja"] for l in lokacije) or 1
    podaci = []
    redovi = []
    redni = 0
    for lok in sorted(lokacije,
                      key=lambda l: (-l["posluzitelja"], -l["domena"])):
        mjesto = ", ".join(str(v) for v in (lok.get("city_name"),
                                            lok.get("country_code")) if v)
        opis = (f'{mjesto} — {broj(lok["posluzitelja"], lang)} '
                f'{i18n.t("karta_posluzitelja_broj", lang)}, '
                f'{broj(lok["domena"], lang)} '
                f'{i18n.t("karta_domena_broj", lang)} '
                f'({lok["lat"]:.5f}, {lok["lon"]:.5f})')
        mjesto_puno = ", ".join(
            str(v) for v in (lok.get("city_name"),
                             lok.get("country_name")
                             or lok.get("country_code")) if v)
        podaci.append({
            "lat": lok["lat"], "lon": lok["lon"],
            "naziv": mjesto_puno or mjesto or "—",
            "mjesto": mjesto,
            "domene": lok["domene_popis"],
            "vidi_sve": i18n.t("karta_vidi_sve", lang),
            "boja": _karta_boja(lok["posluzitelja"], najvise),
            "polumjer": round(10 + 18 * math.sqrt(
                lok["posluzitelja"] / najvise), 1),
            "oznaka": (f'{mjesto} · {broj(lok["domena"], lang)}'
                       if mjesto else ""),
            "opis": opis})
        redovi.append(
            f'<li data-karta-indeks="{redni}"><span class="karta-tocka" '
            f'style="background:{_karta_boja(lok["posluzitelja"], najvise)}">'
            f'</span>{e(mjesto_puno or "—")} '
            f'<span class="meta">({lok["lat"]:.5f}, {lok["lon"]:.5f})</span>'
            f'<strong>{broj(lok["posluzitelja"], lang)} '
            f'{i18n.t("karta_posluzitelja_broj", lang)}</strong></li>')
        redni += 1
    legenda = "".join(
        f'<span class="karta-tocka" style="background:{boja}"></span>'
        for boja in _KARTA_BOJE)
    json_podaci = json.dumps(podaci, ensure_ascii=False).replace(
        "</", "<\\/")
    return f"""<p class="meta">{i18n.t("karta_opis", lang)}</p>
<div class="karta-opcije">
<p class="karta-filtar"><label for="karta-filtar-domene">
{i18n.t("karta_filtar_domene", lang)}</label>
<input type="search" id="karta-filtar-domene" autocomplete="off">
<button type="button" id="karta-filtriraj" class="gumb-primarni">
{i18n.t("karta_filtriraj", lang)}</button></p>
<p class="meta" id="karta-filtar-status" role="status"
 data-nema="{e(i18n.t("karta_filtar_nema", lang))}"></p>
<p><label for="karta-naziv-lokacije">
<input type="checkbox" id="karta-naziv-lokacije">
{i18n.t("karta_naziv_lokacije", lang)}</label></p></div>
<link rel="stylesheet" href="/static/leaflet-1.9.4/leaflet.css">
<div id="karta-leaflet" class="karta karta-siroka" role="img"
 aria-label="{e(i18n.t("karta_posluzitelja", lang))}"></div>
<div id="karta-modal" class="karta-modal" hidden role="dialog"
 aria-modal="true" aria-labelledby="karta-modal-naziv">
<div class="karta-modal-panel">
<header class="karta-modal-zaglavlje">
<h2 id="karta-modal-naziv"></h2>
<button type="button" id="karta-modal-zatvori" class="gumb-odustani"
 aria-label="{e(i18n.t("karta_zatvori", lang))}">×</button>
</header>
<ul id="karta-modal-popis" class="karta-modal-popis"></ul>
</div></div>
<script type="application/json" id="karta-podaci">{json_podaci}</script>
<script src="/static/leaflet-1.9.4/leaflet.js"></script>
<script src="/static/karta-posluzitelja.js?v={KARTA_JS_HASH}"></script>
<p class="karta-legenda">{i18n.t("karta_manje", lang)} {legenda}
{i18n.t("karta_vise", lang)}</p>
<ul class="karta-lokacije">{''.join(redovi)}</ul>
{_karta_cloud(cloud, lang)}
<p class="meta"><a href="https://www.ip2location.com" target="_blank"
 rel="noopener">{i18n.t("karta_geo_izvor", lang)}</a>
 (CC BY-SA 4.0)</p>"""


def _karta_posluzitelja(c, lang):
    """Panel pobiranja: poveznica na kartu u novom programu na
    sirokom zaslonu (ADR 0061); karta u uskom panelu nije bila
    vidljiva/prepoznatljiva."""
    # Obična poveznica, ne gumb (ADR 0102).
    return (f'<p class="karta-panel"><a class="karta-poveznica" '
            f'href="/podaci/pobiranje/{c["id"]}/karta" target="_blank" '
            f'rel="noopener">{i18n.t("karta_otvori", lang)}</a></p>')


def prikazi_kartu(lang, pobiranje, lokacije, cloud=None):
    """Novi program: karta posluzitelja jednog pobiranja preko
    cijele sirine zaslona (ADR 0061, Leaflet ADR 0062). Domene na
    cloud sustavu navode se ispod karte, ne kao točke (ADR 0070)."""
    c = {**pobiranje, "lokacije": lokacije}
    parsirane = _karta_lokacije(c)
    if parsirane:
        sadrzaj = _karta_leaflet(parsirane, lang, cloud)
    else:
        sadrzaj = (f'<p class="meta">'
                   f'{i18n.t("karta_nema_lokacija", lang)}</p>'
                   + _karta_cloud(cloud, lang))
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
        cloud = api.cloud_domene_pobiranja(conn, [crawling_id]).get(
            crawling_id, [])
    return prikazi_kartu(lang, pobiranje, lokacije, cloud)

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
    # Sva statistika u jednom hide/show panelu "Statistika" kao
    # vrste poslova, inicijalno zatvorenom (details bez open,
    # ADR 0085); pojedinačne stavke nisu zasebni paneli.
    statistika = "".join(
        f'<div class="stat"><span class="stat-naziv">{e(naziv)}</span>'
        f'<div class="stat-broj">{e(vrijednost)}</div></div>'
        for naziv, vrijednost in (
            (i18n.t("podaci_domene", lang), broj(c["domene"], lang)),
            (i18n.t("podaci_poddomene", lang), broj(c["poddomene"], lang)),
            (i18n.t("podaci_stranice", lang), broj(c["stranice"], lang)),
            (i18n.t("podaci_dokumenti", lang), broj(c["dokumenti"], lang)),
            (i18n.t("podaci_resursi", lang), broj(c["resursi"], lang)),
            (i18n.t("razine", lang), broj(c["levels_crawling"], lang)),
            (i18n.t("niti", lang), broj(c.get("thread_count", 10), lang)),
            (i18n.t("podaci_disk", lang),
             velicina(c.get("disk_bajtova") or 0, lang))))
    vrste = "".join(
        f'<span class="oznaka">{i18n.t(oznaka, lang)}</span>'
        for _kljuc, oznaka, stupac in VRSTE if c.get(stupac))
    # Vrste poslova u hide/show panelu, inicijalno skrivene
    # (details bez open, ADR 0083).
    vrste_html = (
        f'<details class="vrste-poslova-panel">'
        f'<summary>{i18n.t("vrste_poslova", lang)}</summary>'
        f'<p class="vrste">{vrste}</p></details>') if vrste else ""
    opis = f' · {e(c["description"])}' if c.get("description") else ""
    # Raspored (ADR 0102): opis desno od naziva, podaci o vremenu
    # desno u zaglavlju; Karta poslužitelja obična poveznica;
    # Pauziraj/Završi u istom redu s kartom i napretkom, skroz
    # desno, pa je linija napretka uža za prostor gumba.
    return f"""<section class="panel panel-pobiranje">
<div class="panel-zaglavlje">
<h3><a href="/podaci/pobiranje/{c["id"]}">{e(c["name"])}</a></h3>
<span class="panel-opis meta">#{c["id"]}{opis}</span>
<span class="panel-vrijeme meta">{i18n.t("podaci_pocetak", lang)}: {datum(c["startdate"], lang)} ·
{kraj_html}</span>
<span class="status-oznaka s-pobiranje-{e(c["status"])}">{_status(c["status"], lang)}</span>
</div>
{vrste_html}
<details class="statistika-panel"><summary>{i18n.t("nav_statistika", lang)}</summary>
<div class="panel-statistika">{statistika}</div></details>
<div class="karta-napredak-red">
{_karta_posluzitelja(c, lang)}
<div class="napredak" role="progressbar" aria-valuenow="{postotak}"
 aria-valuemin="0" aria-valuemax="100"><div style="width:{postotak}%"></div></div>
<p class="meta">{broj(c["gotove"], lang)} {i18n.t("podaci_gotove", lang)} ·
{broj(c["u_redu"], lang)} {i18n.t("podaci_u_redu", lang)} ·
{broj(c["pale"], lang)} {i18n.t("podaci_pale", lang)} ({postotak}%)</p>
<div class="panel-akcije-red">{akcije_pobiranja(c, lang, "/podaci")}</div>
</div>
</section>"""


def prikazi_pobiranja(par, lang, rez, sada=None):
    paneli = "".join(_panel_pobiranja(c, lang, sada) for c in rez["items"])
    if not paneli:
        paneli = f'<p>{i18n.t("nema_rezultata", lang)}</p>'
    else:
        paneli = f'<div class="paneli-pobiranja">{paneli}</div>'
    # Vrh zaslona (ADR 0103): ukupan broj pobiranja skroz gore
    # desno od opisa; gumb filtra je „Traži“, a „Novo pobiranje“
    # desno od njega na desnoj strani (prije je bio na dnu).
    ukupno = rez.get("ukupno_sve", rez["total"])
    return f"""<div class="naslov-red"><h1>{i18n.t("nav_podaci", lang)}</h1>
<p class="meta">{i18n.t("podaci_opis", lang)}</p>
<span class="ukupno-pobiranja meta">{i18n.t("podaci_ukupno_pobiranja", lang)}: {broj(ukupno, lang)}</span></div>
<div class="filtri-red">{_filtri("/podaci", [("q", i18n.t("podaci_pretraga_pobiranja", lang),
                       par.get("q", ""), None),
                      ("status", i18n.t("status", lang), par.get("status", ""),
                       [("", i18n.t("sve", lang))]
                       + [(s, i18n.t(f"status_{s}", lang))
                          for s in STATUSI_POBIRANJA])], lang)}
<a class="gumb-primarni novo-pobiranje-gumb" href="/podaci/novo">{i18n.t("novo_pobiranje", lang)}</a></div>
{paneli}
{_stranicenje(par, rez, "/podaci", lang)}"""


def ekran_pobiranja(par, lang):
    with _spoji() as conn:
        rez = api.list_crawlings(conn, search=par.get("q", ""),
                                 status=par.get("status", ""),
                                 page=int(par.get("page", 1) or 1))
    return prikazi_pobiranja(par, lang, rez)


# ---------------------------------------------------------------- domene
def _panel_nedostupne_lokacije(nedostupne, lang):
    """Zatvoren show/hide panel prije popisa Domena (ADR 0079):
    domene/poddomene na cloud sustavu, IP na koji upućuju i cloud
    sustav. Lokacija poslužitelja iza cloud sustava ne moze se
    znati (ADR 0070), pa se ne crta na karti nego se navodi ovdje.
    Panel je na početku zatvoren (details bez open)."""
    nedostupne = nedostupne or []
    redovi = []
    for d in nedostupne:
        naziv = (d.get("cloud_name_en") if lang == "en"
                 else d.get("cloud_name_hr")) \
            or d.get("cloud_name_hr") or d.get("cloud_code") or ""
        redovi.append(
            f'<tr><td><strong>{e(d.get("host") or "")}</strong></td>'
            f'<td>{e(d.get("ip_address") or "")}</td>'
            f'<td>{e(naziv)}</td></tr>')
    sadrzaj = (
        _tablica([i18n.t("domena", lang), i18n.t("ip_adresa", lang),
                  i18n.t("stat_cloud", lang)], redovi, lang)
        if redovi else
        f'<p>{i18n.t("nedostupne_lokacije_nema", lang)}</p>')
    return f"""<details class="panel">
<summary><h2 style="display:inline">{i18n.t("nedostupne_lokacije", lang)} ({broj(len(nedostupne), lang)})</h2></summary>
<p class="meta">{i18n.t("nedostupne_lokacije_opis", lang)}</p>
{sadrzaj}
</details>"""


def prikazi_domene(par, lang, pobiranje, rez, nedostupne=None):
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
<p class="meta">{_status(pobiranje["status"], lang)} · {i18n.t("razine", lang)} {pobiranje["levels_crawling"]} · {i18n.t("niti", lang)} {pobiranje.get("thread_count", 10)} · {datum(pobiranje["startdate"], lang)} – {datum(pobiranje["enddate"], lang) or i18n.t("podaci_u_tijeku", lang)}</p>
<p>{akcije_pobiranja(pobiranje, lang, putanja)}</p>
{_panel_nedostupne_lokacije(nedostupne, lang)}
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
        nedostupne = api.nedostupne_lokacije_pobiranja(
            conn, crawling_id)
    return prikazi_domene(par, lang, pobiranje, rez, nedostupne)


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


def _pq_nalazi_html(domena, lang):
    """Ocjena + razlozi/slabe točke postkvantne spremnosti (ADR 0087):
    svaki nalaz s razinom, zašto je slaba točka, što napraviti i
    izvorom (NSA/NIST/ENISA), hr/en."""
    p = postkvantna_procjena.procjeni(domena, lang)
    stavke = "".join(
        f'<li><strong>[{e(n["razina_tekst"])}] {e(n["naslov"])}</strong>'
        f'<br>{e(i18n.t("pq_zasto", lang))}: {e(n["zasto"])}'
        f'<br>{e(i18n.t("pq_sto", lang))}: {e(n["sto"])}'
        f'<br><span class="meta">{e(i18n.t("pq_izvor", lang))}: '
        f'{e(n["izvor"])}</span></li>'
        for n in p["nalazi"])
    return (f'<p><strong>{e(i18n.t("pq_ocjena", lang))}: '
            f'{e(p["ocjena_tekst"])}</strong></p>'
            f'<h4>{e(i18n.t("pq_nalazi", lang))}</h4>'
            f'<ul>{stavke}</ul>')


def _posta_nalazi_html(domena, lang):
    """Ocjena + nalazi DNS sigurnosti pošte (ADR 0099): svaki nalaz
    s razinom, zašto je slaba točka, što napraviti i izvorom, hr/en."""
    p = dns_posta_procjena.procjeni(domena, lang)
    stavke = "".join(
        f'<li><strong>[{e(n["razina_tekst"])}] {e(n["naslov"])}</strong>'
        f'<br>{e(i18n.t("pq_zasto", lang))}: {e(n["zasto"])}'
        f'<br>{e(i18n.t("pq_sto", lang))}: {e(n["sto"])}'
        f'<br><span class="meta">{e(i18n.t("pq_izvor", lang))}: '
        f'{e(n["izvor"])}</span></li>'
        for n in p["nalazi"])
    return (f'<p><strong>{e(i18n.t("posta_ocjena", lang))}: '
            f'{e(p["ocjena_tekst"])}</strong></p>'
            f'<h4>{e(i18n.t("posta_nalazi", lang))}</h4>'
            f'<ul>{stavke}</ul>')


def _cloud_polja(domena, lang):
    """Oznaka cloud sustava na domeni (ADR 0070): sustav iz
    šifrarnika (s domene ili s IP-a), izvor detekcije i napomena
    da se izvorni poslužitelj iza cloud sustava ne može znati."""
    naziv = None
    if domena.get("cloud_code"):
        naziv = (domena.get("cloud_name_en") if lang == "en"
                 else domena.get("cloud_name_hr")) \
            or domena.get("cloud_name_hr") or domena["cloud_code"]
    elif domena.get("geo_cloud_code"):
        naziv = (domena.get("geo_cloud_name_en") if lang == "en"
                 else domena.get("geo_cloud_name_hr")) \
            or domena.get("geo_cloud_name_hr") \
            or domena["geo_cloud_code"]
    if not naziv:
        return None, [("stat_cloud_sustav", None),
                      ("stat_cloud_izvor", None),
                      ("stat_cloud_provjereno",
                       domena.get("cloud_checked_at"))]
    izvor = domena.get("cloud_detection_source")
    izvor_tekst = {"zaglavlje": i18n.t("cloud_izvor_zaglavlje", lang),
                   "ip-raspon": i18n.t("cloud_izvor_raspon", lang)
                   }.get(izvor, izvor)
    return naziv, [("stat_cloud_sustav", naziv),
                   ("stat_cloud_izvor", izvor_tekst),
                   ("stat_cloud_provjereno",
                    domena.get("cloud_checked_at"))]


def _portovi_panel_html(domena, lang):
    """Skeniranje portova (ADR 0109): hide/show panel u Statistici
    domene, zasad bez filtriranja. Otvoreni portovi s opisom iz
    šifrarnika; filtered ishod (vatrozid zabranjuje čitanje) je
    podatak, ne greška."""
    sken = domena.get("port_sken")
    naslov = i18n.t("stat_portovi", lang)
    if not sken:
        tijelo = f"<p>{e(i18n.t('portovi_nema', lang))}</p>"
        return (f'<details class="panel"><summary><h3 '
                f'style="display:inline">{e(naslov)}</h3></summary>'
                f'{tijelo}</details>')
    status_kljuc = "portovi_status_" + str(sken.get("status") or "")
    status = i18n.t(status_kljuc, lang)
    if status == status_kljuc:
        status = str(sken.get("status") or "")
    sazetak = (
        f"{sken.get('tcp_open') or 0} / "
        f"{sken.get('tcp_filtered') or 0} / "
        f"{sken.get('tcp_closed') or 0} · "
        f"{sken.get('udp_open') or 0} (+"
        f"{sken.get('udp_open_filtered') or 0} open|filtered) / "
        f"{sken.get('udp_filtered') or 0} / "
        f"{sken.get('udp_closed') or 0}")
    polja = [
        ("portovi_ip", sken.get("ip_address")),
        ("portovi_status", status),
        ("portovi_sazetak", sazetak),
        ("portovi_provjereno", sken.get("finished_at")
         or sken.get("started_at")),
        ("portovi_trajanje", sken.get("duration_s")),
        ("portovi_napomena", sken.get("note")),
    ]
    redovi = "".join(
        f"<tr><th>{e(i18n.t(kljuc, lang))}</th>"
        f"<td>{_stat_vrijednost(vrijednost, lang)}</td></tr>"
        for kljuc, vrijednost in polja)
    portovi = domena.get("portovi") or []
    if portovi:
        redovi_portova = []
        for p in portovi:
            naziv = (p.get("name_en") if lang == "en"
                     else p.get("name_hr")) or p.get("service") or ""
            opis = (p.get("description_en") if lang == "en"
                    else p.get("description_hr")) or ""
            detalj = " · ".join(x for x in (
                p.get("state"), p.get("service"),
                p.get("evidence")) if x)
            redovi_portova.append(
                f"<tr><th>{e(p.get('port_number'))}/"
                f"{e(p.get('protocol'))} {e(naziv)}</th>"
                f"<td>{e(detalj)}"
                + (f"<br>{e(opis)}" if opis else "")
                + "</td></tr>")
        otvoreni = (f"<h4>{e(i18n.t('portovi_otvoreni', lang))} "
                    f"({len(portovi)})</h4>"
                    f'<table class="detalji">'
                    f'{"".join(redovi_portova)}</table>')
    else:
        otvoreni = f"<p>{e(i18n.t('portovi_nema_otvorenih', lang))}</p>"
    return (f'<details class="panel"><summary><h3 '
            f'style="display:inline">{e(naslov)}</h3></summary>'
            f'<table class="detalji">{redovi}</table>'
            f'{otvoreni}</details>')


def _mrezna_panel_html(domena, lang):
    """Mrežna i DNS infrastruktura (ADR 0125): hide/show panel u
    Statistici domene — DNS sigurnost pošte objedinjena s IPv6,
    ASN/pružateljem, cloud sustavom i HTTP/2 + HTTP/3 najavom."""
    zapis = domena.get("mrezna_dns")
    naslov = i18n.t("stat_mrezna", lang)
    if not zapis:
        tijelo = f"<p>{e(i18n.t('mrezna_nema', lang))}</p>"
        return (f'<details class="panel"><summary><h3 '
                f'style="display:inline">{e(naslov)}</h3></summary>'
                f'{tijelo}</details>')

    def popis(vrijednost):
        if isinstance(vrijednost, (list, tuple)):
            return ", ".join(str(v) for v in vrijednost) or None
        return vrijednost

    asn = None
    if zapis.get("asn"):
        asn = f"AS{zapis['asn']}"
        if zapis.get("asn_name"):
            asn += f" {zapis['asn_name']}"
    cloud = (zapis.get("cloud_name_en") if lang == "en"
             else zapis.get("cloud_name_hr"))
    http3 = zapis.get("http3")
    if http3 and zapis.get("http3_method"):
        http3 = f"{http3} ({zapis['http3_method']})"
    polja = [
        ("mrezna_status", zapis.get("status")),
        ("mrezna_ipv4", popis(zapis.get("ipv4_addresses"))),
        ("mrezna_ipv6", popis(zapis.get("ipv6_addresses"))),
        ("mrezna_ipv6_dostupno", zapis.get("ipv6_reachable")),
        ("mrezna_asn", asn),
        ("mrezna_drzava", zapis.get("asn_country")),
        ("mrezna_prefiks", zapis.get("ip_prefix")),
        ("mrezna_cloud", cloud),
        ("mrezna_dnssec", zapis.get("dnssec_enabled")),
        ("mrezna_spf", zapis.get("spf_record")),
        ("mrezna_dkim", popis(zapis.get("dkim_selectors"))),
        ("mrezna_dmarc", zapis.get("dmarc_record")),
        ("mrezna_mta_sts", zapis.get("mta_sts_record")),
        ("mrezna_tls_rpt", zapis.get("tls_rpt_record")),
        ("mrezna_bimi", zapis.get("bimi_record")),
        ("mrezna_caa", popis(zapis.get("caa_records"))),
        ("mrezna_ns", popis(zapis.get("ns_records"))),
        ("mrezna_mx", popis(zapis.get("mx_records"))),
        ("mrezna_http2", zapis.get("http2")),
        ("mrezna_http3", http3),
        ("mrezna_provjereno", zapis.get("checked_at")),
        ("mrezna_napomena", " · ".join(
            x for x in (zapis.get("note"),
                        zapis.get("ipv6_note")) if x) or None),
        ("mrezna_greska", zapis.get("error")),
    ]
    redovi = "".join(
        f"<tr><th>{e(i18n.t(kljuc, lang))}</th>"
        f"<td>{_stat_vrijednost(vrijednost, lang)}</td></tr>"
        for kljuc, vrijednost in polja)
    return (f'<details class="panel"><summary><h3 '
            f'style="display:inline">{e(naslov)}</h3></summary>'
            f'<table class="detalji">{redovi}</table></details>')


def _preglednik_panel_html(domena, lang):
    """Sigurnost preglednika (ADR 0112): hide/show panel u
    Statistici domene. Nalaz na stranici, flag na domeni,
    snimka dokaza samo za nalaz; voditelj potvrđuje/odbija
    nalaz prije javnog objavljivanja (akcija je samo za
    voditelja, provjerava se na poslužitelju)."""
    nalazi = domena.get("preglednik_nalazi") or []
    pravi = [n for n in nalazi if n.get("status") == "nalaz"]
    naslov = i18n.t("stat_preglednik", lang)
    if not nalazi:
        tijelo = f"<p>{e(i18n.t('preglednik_nema', lang))}</p>"
        return (f'<details class="panel"><summary><h3 '
                f'style="display:inline">{e(naslov)}</h3></summary>'
                f'{tijelo}</details>')
    redovi = [f"<tr><th>{e(i18n.t('preglednik_provjereno', lang))}"
              f"</th><td>{domena.get('preglednik_provjereno') or 0}"
              f"</td></tr>",
              f"<tr><th>{e(i18n.t('preglednik_nalaza', lang))}</th>"
              f"<td>{len(pravi)}</td></tr>"]
    for n in pravi:
        naziv = (n.get("name_en") if lang == "en"
                 else n.get("name_hr")) or n.get("threat_name") or ""
        opis = (n.get("description_en") if lang == "en"
                else n.get("description_hr")) or ""
        status_kljuc = ("preglednik_potvrda_"
                        + str(n.get("confirmation_status") or "ceka"))
        status = i18n.t(status_kljuc, lang)
        if status == status_kljuc:
            status = str(n.get("confirmation_status") or "")
        detalj = " · ".join(x for x in (
            n.get("method"), n.get("evidence"),
            n.get("screenshot_path")) if x)
        gumbi = ""
        if n.get("confirmation_status") == "ceka":
            for odluka, kljuc in (
                    ("potvrdjeno", "preglednik_potvrdi"),
                    ("odbijeno", "preglednik_odbij")):
                gumbi += (
                    f'<form method="post" '
                    f'action="/upravljanje/preglednik-nalaz" '
                    f'style="display:inline">'
                    f'<input type="hidden" name="id" '
                    f'value="{n["id"]}">'
                    f'<input type="hidden" name="odluka" '
                    f'value="{odluka}">'
                    f'<input type="hidden" name="domena_id" '
                    f'value="{domena["id"]}">'
                    f'<button type="submit">'
                    f'{e(i18n.t(kljuc, lang))}</button></form> ')
        redovi.append(
            f"<tr><th>{e(naziv)}</th><td>{e(n.get('url') or '')}"
            f"<br>{e(status)}"
            + (f"<br><span class=\"meta\">{e(detalj)}</span>"
               if detalj else "")
            + (f"<br>{e(opis)}" if opis else "")
            + (f"<br>{gumbi}" if gumbi else "")
            + "</td></tr>")
    greske = [n for n in nalazi if n.get("status") == "greska"]
    if greske:
        redovi.append(
            f"<tr><th>{e(i18n.t('preglednik_greske', lang))}</th>"
            f"<td>{len(greske)}</td></tr>")
    return (f'<details class="panel"><summary><h3 '
            f'style="display:inline">{e(naslov)}</h3></summary>'
            f'<table class="detalji">{"".join(redovi)}</table>'
            f'</details>')


def _panel_statistike_domene(domena, lang):
    """Svi podaci crawling_domain + zadnje postkvantno mjerenje
    (domain_pq_tls) u zatvorenom show/hide panelu (ADR 0038/0052)."""
    cloud_naziv, cloud_polja = _cloud_polja(domena, lang)
    # Na cloud sustavu geolokacija IP-a (npr. San Francisco) nije
    # lokacija ustanove pa se grad/koordinate ne prikazuju.
    geo_polja = [("stat_geo_ip", domena.get("geo_ip"))]
    if not cloud_naziv:
        geo_polja += [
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
        ]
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
            ("stat_dns_pokusaji", domena.get("dns_attempts")
             if domena.get("dns_attempts") else None),
            ("stat_dns_prvi_pad", domena.get("dns_first_failed_at")),
            ("stat_dns_sljedeci", domena.get("dns_next_attempt_at")
             if domena.get("status") == "queued" else None),
            ("stat_dns_greska", domena.get("dns_last_error")),
            ("stat_zakljucao", domena.get("locked_by")),
            ("stat_zakljucano", domena.get("locked_at")),
            ("podaci_pocetak", domena.get("startdate")),
            ("podaci_kraj", domena.get("enddate")),
            ("stat_zadnja_greska", domena.get("last_error")),
            ("stat_napomene", (domena.get("remarks") or "").replace(
                upravljanje_api.NAPOMENA_PREKINUTA,
                i18n.t("domena_prekinuta_covjek", lang)) or None),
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
        ("stat_geo", geo_polja),
        ("stat_cloud", cloud_polja),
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
            ("stat_txt", domena.get("txt_records")),
            ("stat_ip_adrese", domena.get("resolved_ips")),
        ]),
        ("stat_dns_posta", [
            ("stat_mx", domena.get("mx_records")),
            ("stat_spf", domena.get("spf_record")),
            ("stat_dkim", domena.get("dkim_selectors")),
            ("stat_dmarc", domena.get("dmarc_record")),
            ("stat_mta_sts", domena.get("mta_sts_record")),
            ("stat_mta_sts_policy", domena.get("mta_sts_policy")),
            ("stat_tls_rpt", domena.get("tls_rpt_record")),
            ("stat_bimi", domena.get("bimi_record")),
            ("stat_dnssec", domena.get("dnssec_enabled")),
            ("stat_caa", domena.get("caa_records")),
            ("stat_posta_provjereno",
             domena.get("mail_security_checked_at")),
        ]),
        ("stat_postkvantna", _pq_polja(domena, lang)),
    ]
    # tehnologije naslovnice s dokazom (ADR 0078)
    teh_redovi = []
    for teh in domena.get("tehnologije") or []:
        kategorija = (teh.get("category_en") if lang == "en"
                      else teh.get("category_hr")) \
            or teh.get("category_en") or teh.get("category_hr") or ""
        naziv = teh.get("technology_name") or ""
        if teh.get("version"):
            naziv += f" {teh['version']}"
        dokaz = teh.get("evidence_text") or ""
        teh_redovi.append(
            f"<tr><th>{e(naziv)}</th><td>{e(kategorija)}"
            f" · {teh.get('confidence_score') or 100} %"
            + (f"<br><span class=\"meta\">{e(dokaz)}</span>"
               if dokaz else "")
            + "</td></tr>")
    if not teh_redovi:
        teh_redovi = [f"<tr><td>{e(i18n.t('teh_nema', lang))}</td></tr>"]
    dijelovi = []
    for naslov, polja in grupe:
        redovi = "".join(
            f"<tr><th>{e(i18n.t(kljuc, lang))}</th>"
            f"<td>{_stat_vrijednost(vrijednost, lang)}</td></tr>"
            for kljuc, vrijednost in polja)
        dijelovi.append(
            f"<h3>{e(i18n.t(naslov, lang))}</h3>"
            f'<table class="detalji">{redovi}</table>')
        if naslov == "stat_cloud" and cloud_naziv:
            dijelovi.append(
                f'<p class="meta">'
                f'{e(i18n.t("stat_cloud_napomena", lang))}</p>')
        if naslov == "stat_dns_posta":
            dijelovi.append(_posta_nalazi_html(domena, lang))
        if naslov == "stat_postkvantna":
            dijelovi.append(_pq_nalazi_html(domena, lang))
    dijelovi.append(
        f"<h3>{e(i18n.t('stat_tehnologije', lang))}</h3>"
        f'<table class="detalji">{"".join(teh_redovi)}</table>')
    # dodatne analize (ADR 0100): semantika/licence, sigurnost/
    # privatnost s trećim uslugama i graf poveznica domene
    for naslov_kljuc, kljuc in (("stat_semantika", "semantika"),
                                ("stat_sigurnost", "sigurnost"),
                                ("stat_ai", "ai"),
                                ("stat_odrzivost", "odrzivost"),
                                ("stat_graf", "graf")):
        redovi = []
        for n in domena.get(kljuc) or []:
            naziv = (n.get("name_en") if lang == "en"
                     else n.get("name_hr")) or n.get("code") or ""
            opis = (n.get("description_en") if lang == "en"
                    else n.get("description_hr")) or ""
            rjesenje = (n.get("solution_en") if lang == "en"
                        else n.get("solution_hr")) or ""
            vrijednost = n.get("value") or n.get("target_host") or ""
            if n.get("link_count") is not None:
                vrijednost = (f"{vrijednost} · {n['link_count']}")
            detalj = " · ".join(x for x in (
                n.get("category"), n.get("severity"),
                n.get("evidence")) if x)
            redovi.append(
                f"<tr><th>{e(naziv)}</th><td>{e(vrijednost)}"
                + (f"<br><span class=\"meta\">{e(detalj)}</span>"
                   if detalj else "")
                + (f"<br>{e(opis)}" if opis else "")
                + (f"<br><strong>{e(i18n.t('w3c_rjesenje', lang))}:"
                   f"</strong> {e(rjesenje)}" if rjesenje else "")
                + "</td></tr>")
        if kljuc == "sigurnost":
            for t in domena.get("trece_strane") or []:
                naziv = (t.get("name_en") if lang == "en"
                         else t.get("name_hr")) or t.get("code") or ""
                redovi.append(
                    f"<tr><th>{e(i18n.t('stat_trece_strane', lang))}: "
                    f"{e(naziv)}</th><td>{e(t.get('host') or '')} · "
                    f"{t.get('resource_count') or 0}</td></tr>")
        if not redovi:
            redovi = [f"<tr><td>{e(i18n.t('analiza_nema', lang))}"
                      "</td></tr>"]
        dijelovi.append(
            f"<h3>{e(i18n.t(naslov_kljuc, lang))}</h3>"
            f'<table class="detalji">{"".join(redovi)}</table>')
    dijelovi.append(_portovi_panel_html(domena, lang))
    dijelovi.append(_mrezna_panel_html(domena, lang))
    dijelovi.append(_preglednik_panel_html(domena, lang))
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


def _host_poveznice(poveznica):
    host = (poveznica.get("host") or "").strip().lower()
    if not host:
        host = (urllib.parse.urlparse(poveznica.get("url") or "")
                .hostname or "").lower()
    return host.split(":")[0].removeprefix("www.")


def grupiraj_poveznice(poveznice):
    """Poveznice stranice grupirane (ADR 0113): prva grupa .hr domena,
    ostale grupirane prema vršnoj domeni (.com, .org, ...). Duplikati
    su jedan redak s brojem pojavljivanja; vraća (hr, {tld: [redci]}).
    """
    hr, ostale = [], {}
    for p in poveznice or []:
        host = _host_poveznice(p)
        if host == "hr" or host.endswith(".hr"):
            hr.append(p)
        else:
            dijelovi = host.rsplit(".", 1)
            tld = dijelovi[-1] if len(dijelovi) > 1 and dijelovi[-1] \
                else host or "?"
            if tld.isdigit():
                tld = "IP"
            ostale.setdefault(tld, []).append(p)
    for redci in [hr, *ostale.values()]:
        redci.sort(key=lambda p: (_host_poveznice(p), p.get("url") or ""))
    return hr, dict(sorted(ostale.items(),
                           key=lambda kv: (-len(kv[1]), kv[0])))


def _redak_poveznice(p, lang):
    broj = p.get("occurrences") or 1
    duplikati = (f' <span class="meta">({broj}× '
                 f'{e(i18n.t("poveznice_pojavljivanja", lang))})</span>'
                 if broj > 1 else "")
    tekst = (f'<br><span class="meta">{e(p["link_text"])}</span>'
             if p.get("link_text") else "")
    return (f'<tr><td><a href="{e(p["url"])}" target="_blank" '
            f'rel="noopener noreferrer">{e(p["url"])}</a>'
            f'{duplikati}{tekst}</td></tr>')


def _panel_poveznica(stranica, lang):
    """Hide/show panel Poveznice (ADR 0113): prvo razina na pobiranju
    i s koje se poveznice došlo (razina > 1), zatim poveznice na
    stranici grupirane .hr / ostale po vršnoj domeni, s brojem po
    grupi; duplikati jednom uz broj pojavljivanja."""
    poveznice = stranica.get("poveznice") or []
    dijelovi = [f'<p><strong>{e(i18n.t("razina", lang))}:</strong> '
                f'{e(str(stranica.get("level") or "—"))}</p>']
    roditelj = stranica.get("roditelj")
    if (stranica.get("level") or 0) > 1 and roditelj:
        dijelovi.append(
            f'<p><strong>{e(i18n.t("poveznice_doslo_s", lang))}:</strong> '
            f'<a href="{e(roditelj["url"])}" target="_blank" '
            f'rel="noopener noreferrer">{e(roditelj["url"])}</a></p>')
    if not poveznice:
        dijelovi.append(f'<p>{e(i18n.t("poveznice_nema", lang))}</p>')
    else:
        hr, ostale = grupiraj_poveznice(poveznice)
        if hr:
            dijelovi.append(
                f'<h3>{e(i18n.t("poveznice_hr", lang))} '
                f'({broj(len(hr), lang)})</h3>'
                f'<table class="detalji"><tbody>'
                + "".join(_redak_poveznice(p, lang) for p in hr)
                + "</tbody></table>")
        if ostale:
            dijelovi.append(
                f'<h3>{e(i18n.t("poveznice_ostale", lang))} '
                f'({broj(sum(len(v) for v in ostale.values()), lang)})</h3>')
            for tld, redci in ostale.items():
                oznaka = tld if tld == "IP" else f".{tld}"
                dijelovi.append(
                    f'<h4>{e(oznaka)} ({broj(len(redci), lang)})</h4>'
                    f'<table class="detalji"><tbody>'
                    + "".join(_redak_poveznice(p, lang) for p in redci)
                    + "</tbody></table>")
    return f"""<details class="panel">
<summary><h2 style="display:inline">{i18n.t("poveznice", lang)} ({broj(len(poveznice), lang)})</h2></summary>
{"".join(dijelovi)}
</details>"""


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
            + f'</td><td>{e(datum(d.get("found_at"), lang))}</td>'
            + f'<td style="text-align:right">{broj(d.get("pojavljivanja"), lang)}</td></tr>')
    panel_dokumenti = f"""<details class="panel" open>
<summary><h2 style="display:inline">{i18n.t("podaci_dokumenti", lang)} ({broj(dokumenti["total"], lang)})</h2></summary>
{_filtri(putanja, [("q", i18n.t("podaci_pretraga_dokumenta", lang),
                     par.get("q", ""), None)], lang)}
{_tablica([i18n.t("datoteka", lang), i18n.t("tip", lang),
           i18n.t("velicina", lang), i18n.t("tekst_status", lang),
           i18n.t("dokument_pronaden", lang),
           i18n.t("dokument_pojavljivanja", lang)],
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
<div style="margin-top:1.4rem">{_panel_poveznica(stranica, lang)}</div>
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
