"""Upravljački ekrani informacijskog sustava (korak 6, ADR 0012).

Poslužiteljski renderirane stranice nad servisnim slojem
api/upravljanje.py: domene,
domene, red poslova uživo, stablo stranica, dokumenti, RAG pretraga
(vektorska bge-m3 + tekstualna rezerva), Poslužitelj uživo+povijest,
šifrarnici (kategorije, stručnjaci). Sve liste: search/filter/pagination.
Dostupno voditelju (admin); stručnjaci vide svoje tvrdnje.
"""
import html
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request

try:
    import i18n
except ImportError:
    from tvrdnje import i18n

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from api import upravljanje as api  # noqa: E402
from api import praprod_domena as api_nagrada  # noqa: E402

OLLAMA = os.environ.get("PRAPROD_OLLAMA_URL", "http://localhost:11434")


def e(x):
    return html.escape(str(x if x is not None else ""))


def _spoji():
    import psycopg
    return psycopg.connect(os.environ["DATABASE_URL"])


# Asinkrono brisanje pobiranja (ADR 0035): brisanje velikog pobiranja
# traje minutama, pa POST samo provjeri i pokrene pozadinsku dretvu, a
# korisnik prati stanje na zaslonu sa spinnerom. Prije je zahtjev visio
# do proxy timeouta (60 s) i završavao 504, iako je brisanje radilo dalje.
_BRISANJA = {}
_BRISANJA_BRAVA = threading.Lock()


def stanje_brisanja(wave_id):
    with _BRISANJA_BRAVA:
        stanje = _BRISANJA.get(int(wave_id))
        return dict(stanje) if stanje else None


def _brisi_u_pozadini(wave_id, potvrda, actor, spoj, brisi):
    try:
        with spoj() as conn:
            rezultat = brisi(conn, wave_id, potvrda, actor=actor)
        novo = {"stanje": "gotovo", "rezultat": rezultat}
    except Exception as ex:  # greška se prikazuje na zaslonu stanja
        novo = {"stanje": "greska", "greska": str(ex)}
    with _BRISANJA_BRAVA:
        if wave_id in _BRISANJA:
            _BRISANJA[wave_id].update(novo, kraj=time.time())


def pokreni_brisanje(wave_id, potvrda, actor, spoj=None, brisi=None):
    """Provjeri odmah (kriva potvrda = greška u zahtjevu), briši u pozadini.

    Drugo pokretanje za isto pobiranje dok brisanje radi ne pokreće novo.
    """
    wave_id = int(wave_id)
    spoj = spoj or _spoji
    brisi = brisi or api.delete_wave
    with spoj() as conn:
        naziv = api.provjeri_brisanje_pobiranja(conn, wave_id, potvrda)
    with _BRISANJA_BRAVA:
        postojece = _BRISANJA.get(wave_id)
        if postojece and postojece["stanje"] == "radi":
            return dict(postojece)
        _BRISANJA[wave_id] = {"stanje": "radi", "naziv": naziv,
                              "pocetak": time.time()}
    threading.Thread(target=_brisi_u_pozadini,
                     args=(wave_id, potvrda, actor, spoj, brisi),
                     daemon=True, name=f"brisanje-pobiranja-{wave_id}").start()
    return stanje_brisanja(wave_id)


def ekran_brisanje(lang, wave_id):
    """Zaslon stanja brisanja: spinner dok radi, sažetak kad završi."""
    stanje = stanje_brisanja(wave_id)
    natrag = (f'<p><a href="/podaci">'
              f'{i18n.t("natrag_pobiranja", lang)}</a></p>')
    if not stanje:
        return f'<p>{i18n.t("brisanje_nema", lang)}</p>{natrag}'
    naslov = f'<h1>{e(stanje.get("naziv", ""))}</h1>'
    if stanje["stanje"] == "radi":
        sekundi = int(time.time() - stanje["pocetak"])
        return (f'{naslov}<p role="status">'
                f'<span class="spinner spinner-veliki" aria-hidden="true">'
                f'</span> {i18n.t("brisanje_u_tijeku", lang)} '
                f'({sekundi} s)</p>'
                f'<p class="meta">{i18n.t("brisanje_traje", lang)}</p>'
                f'<script>setTimeout(function(){{location.reload();}},'
                f'3000);</script>')
    if stanje["stanje"] == "greska":
        return (f'{naslov}<p class="greska">'
                f'{i18n.t("brisanje_greska", lang)} '
                f'{e(stanje.get("greska", ""))}</p>{natrag}')
    rez = stanje.get("rezultat") or {}
    sazetak = " · ".join(f"{k}: {rez[k]}" for k in
                         ("poslovi", "stranice", "resursi", "dokumenti",
                          "chunkovi", "tvrdnje", "datoteke") if k in rez)
    return (f'{naslov}<p>{i18n.t("brisanje_gotovo", lang)}</p>'
            f'<p class="meta">{e(sazetak)}</p>{natrag}')


def _stranicenje(par, rezultat, putanja, lang):
    page, pages = rezultat["page"], rezultat["pages"]
    if pages <= 1:
        return (f'<p class="meta">{i18n.t("ukupno_redova", lang)}: '
                f'{rezultat["total"]}</p>')
    def veza(n, oznaka):
        p = dict(par); p["page"] = str(n)
        return f'<a href="{putanja}?{urllib.parse.urlencode(p)}">{oznaka}</a>'
    dijelovi = []
    if page > 1:
        dijelovi.append(veza(page - 1, i18n.t("prethodna", lang)))
    dijelovi.append(f'{i18n.t("stranica_od", lang)} {page}/{pages} '
                    f'({i18n.t("ukupno_redova", lang)} {rezultat["total"]})')
    if page < pages:
        dijelovi.append(veza(page + 1, i18n.t("sljedeca", lang)))
    return '<p class="stranicenje">' + " · ".join(dijelovi) + "</p>"


def _filtri(putanja, polja, lang, gumb_kljuc="pretraga_oznaka"):
    """polja: [(ime, oznaka, vrijednost, opcije|None)]"""
    dijelovi = []
    for ime, oznaka, vrijednost, opcije in polja:
        if opcije is not None:
            opts = "".join(
                f'<option value="{e(v)}"{" selected" if str(v) == str(vrijednost) else ""}>'
                f'{e(o)}</option>' for v, o in opcije)
            dijelovi.append(f'<label>{e(oznaka)} <select name="{ime}">{opts}</select></label>')
        else:
            dijelovi.append(
                f'<label>{e(oznaka)} <input name="{ime}" value="{e(vrijednost)}"></label>')
    return (f'<form class="filtri" method="get" action="{putanja}">'
            + "".join(dijelovi)
            + f'<button type="submit">{i18n.t(gumb_kljuc, lang)}</button></form>')


def _tablica(zaglavlja, redovi):
    th = "".join(f"<th>{e(z)}</th>" for z in zaglavlja)
    return (f'<div class="tab-omot"><table><thead><tr>{th}</tr></thead>'
            f'<tbody>{"".join(redovi)}</tbody></table></div>')


def _status(status, lang):
    return e(i18n.t(f"status_{status}", lang))


def _gumb(akcija, polja, oznaka):
    skrivena = "".join(f'<input type="hidden" name="{k}" value="{e(v)}">'
                       for k, v in polja.items())
    return (f'<form method="post" action="/upravljanje/{akcija}" '
            f'style="display:inline">{skrivena}'
            f'<button type="submit">{e(oznaka)}</button></form>')


def _kategorije(conn):
    return api.list_categories(conn, per_page=100)["items"]


# ------------------------------------------------------------------ ekrani
def ekran_domene(par, lang, pobiranje_id=None):
    with _spoji() as conn:
        rez = api.list_domains(conn, search=par.get("q", ""),
                               category=par.get("kategorija", ""),
                               source=par.get("izvor", ""),
                               page=int(par.get("page", 1) or 1), wave_id=pobiranje_id)
        kategorije = _kategorije(conn)
    redovi = [f'<tr><td><strong>{e(d["domainname"])}</strong></td>'
              f'<td>{e(d["izvor"] or "")}</td><td>{e(d["kategorija"] or "")}</td>'
              f'<td>{d["poslovi"]}</td>'
              f'<td>{e(str(d["zadnje_pobiranje"] or "")[:16])}</td></tr>'
              for d in rez["items"]]
    return f"""<h1>{i18n.t("nav_domene", lang)}</h1>
{_filtri("/domene", [("q", i18n.t("domena", lang), par.get("q", ""), None),
                     ("kategorija", i18n.t("kategorija", lang), par.get("kategorija", ""),
                      [("", i18n.t("sve", lang))] + [(k["code"], k["name_hr"]) for k in kategorije]),
                     ("izvor", i18n.t("izvor", lang), par.get("izvor", ""),
                      [("", i18n.t("sve", lang))] + [(s, s) for s in
                       ("uzorak", "puls", "ct", "poddomena", "uvoz", "pilot")])], lang)}
{_tablica([i18n.t("domena", lang), i18n.t("izvor", lang), i18n.t("kategorija", lang),
           i18n.t("poslovi", lang), i18n.t("zadnje_pobiranje", lang)], redovi)}
{_stranicenje(par, rez, "/domene", lang)}"""


def ekran_red(par, lang, pobiranje_id=None):
    """Red poslova: glavno samo odabrano pobiranje (ADR 0032).

    Pauzirano i gotovo pobiranje su u zasebnim sklopivim (hide)
    panelima; ukupne brojke svih vremena su u panelu Gotovo.
    """
    zajednicko = dict(search=par.get("q", ""), status=par.get("status", ""),
                      category=par.get("kategorija", ""))
    with _spoji() as conn:
        uzivo = api.live_status(conn, pobiranje_id)
        rez = api.list_jobs(conn, page=int(par.get("page", 1) or 1),
                            wave_id=pobiranje_id, **zajednicko)
        rez_pauzirano = api.list_jobs(conn, wave_status="paused",
                                      wave_id_not=pobiranje_id, **zajednicko)
        rez_gotovo = api.list_jobs(conn, wave_status="done",
                                   wave_id_not=pobiranje_id, **zajednicko)
        kategorije = _kategorije(conn)
    kartice = "".join(
        f'<div class="kartica-stat"><div class="veliki">{n}</div>'
        f'<div class="naziv">{e(i18n.t("status_" + st, lang))}</div></div>'
        for st, n in (("queued", uzivo["poslovi_po_statusu"].get("queued", 0)),
                      ("running",
                       uzivo["poslovi_po_statusu"].get("running", 0))))
    tijeku = "".join(
        f'<li><strong>{e(r["domainname"])}</strong> · {e(r["locked_by"] or "")} · '
        f'{r["gotove"]}/{r["ukupno"]}</li>' for r in uzivo["u_tijeku"])

    def redovi(rezultat):
        izlaz = []
        for j in rezultat["items"]:
            akcije = ""
            if j["status"] in ("running", "queued"):
                akcije += _gumb("posao-status",
                                {"id": j["id"], "status": "paused"},
                                i18n.t("pauziraj", lang))
            if j["status"] in ("paused", "failed", "cancelled"):
                akcije += _gumb("posao-status",
                                {"id": j["id"], "status": "queued"},
                                i18n.t("nastavi", lang))
            if j["status"] not in ("done", "cancelled"):
                akcije += _gumb("posao-status",
                                {"id": j["id"], "status": "cancelled"},
                                i18n.t("otkazi", lang))
                akcije += _gumb("posao-status",
                                {"id": j["id"], "status": "skipped"},
                                i18n.t("preskoci", lang))
            izlaz.append(
                f'<tr><td><strong>{e(j["domainname"])}</strong><br>'
                f'<span class="meta">#{j["id"]} · {e(j["val"])} · '
                f'{e(j["source"] or "")}'
                f'{"<br>" + e(j["last_error"]) if j["last_error"] else ""}'
                + (f'<br>DNS {j.get("dns_attempts")}/3'
                   + (f' · {e(i18n.t("stat_dns_sljedeci", lang))}: '
                      f'{e(str(j.get("dns_next_attempt_at")))}'
                      if j.get("status") == "queued"
                      and j.get("dns_next_attempt_at") else "")
                   if j.get("dns_attempts") else "")
                + f'</span></td>'
                f'<td>{_status(j["status"], lang)}</td>'
                f'<td>{j["stranice_gotove"]}/{j["stranice"]}</td>'
                f'<td>{j["resursi"]}</td><td>{j["dokumenti"]}</td>'
                f'<td><form method="post" action="/upravljanje/posao-prioritet">'
                f'<input type="hidden" name="id" value="{j["id"]}">'
                f'<input name="prioritet" type="number" '
                f'value="{j["priority"]}" size="3">'
                f'<button type="submit">{i18n.t("spremi", lang)}</button>'
                f'</form></td><td>{akcije}</td></tr>')
        return izlaz

    zaglavlja = [i18n.t("domena", lang), i18n.t("status", lang),
                 i18n.t("nav_stranice", lang), "resursi",
                 i18n.t("nav_dokumenti", lang), i18n.t("prioritet", lang),
                 i18n.t("akcije", lang)]

    def hide_panel(kljuc, rezultat, statusi, dodatno=""):
        return (f'<details class="panel"><summary><h2>'
                f'{e(i18n.t(kljuc, lang))} ({rezultat["total"]})</h2></summary>'
                f'<p class="meta">{e(json.dumps(statusi, ensure_ascii=False))}</p>'
                f'{dodatno}{_tablica(zaglavlja, redovi(rezultat))}</details>')

    kartice_ukupno = "".join(
        f'<div class="kartica-stat"><div class="veliki">{e(str(v))}</div>'
        f'<div class="naziv">{e(k)}</div></div>'
        for k, v in uzivo["ukupno"].items())
    return f"""<h1>{i18n.t("nav_red", lang)} · {i18n.t("uzivo", lang)}</h1>
<h2>{i18n.t("red_odabrano", lang)}</h2>
<div class="kartice">{kartice}</div>
<ul>{tijeku}</ul>
{_filtri("/red", [("q", i18n.t("domena", lang), par.get("q", ""), None),
                  ("status", i18n.t("status", lang), par.get("status", ""),
                   [("", i18n.t("sve", lang))] + [(s, i18n.t(f"status_{s}", lang)) for s in
                    ("queued", "running", "paused", "done", "failed", "cancelled", "skipped")]),
                  ("kategorija", i18n.t("kategorija", lang), par.get("kategorija", ""),
                   [("", i18n.t("sve", lang))] + [(k["code"], k["name_hr"]) for k in kategorije])], lang)}
{_tablica(zaglavlja, redovi(rez))}
{_stranicenje(par, rez, "/red", lang)}
{hide_panel("red_pauzirano", rez_pauzirano, uzivo["pauzirano_po_statusu"])}
{hide_panel("red_gotovo", rez_gotovo, uzivo["gotovo_po_statusu"],
            f'<div class="kartice">{kartice_ukupno}</div>')}
<script>setTimeout(function(){{if(!document.querySelector('input:focus,textarea:focus'))location.reload();}},30000);</script>"""


def ekran_stranice(par, lang, pobiranje_id=None):
    with _spoji() as conn:
        rez = api.list_pages(conn, search=par.get("q", ""),
                             job_id=int(par["posao"]) if par.get("posao") else None,
                             level=int(par["razina"]) if par.get("razina") else None,
                             status_code=int(par["http"]) if par.get("http") else None,
                             page=int(par.get("page", 1) or 1),
                             wave_id=pobiranje_id)
    redovi = []
    for p in rez["items"]:
        uvlaka = "&nbsp;&nbsp;&nbsp;" * max(int(p["level"] or 1) - 1, 0)
        redovi.append(
            f'<tr><td>{uvlaka}<a href="{e(p["url"])}">{e(p["title"] or p["url"])}</a><br>'
            f'<span class="meta">{e(p["url"])}</span></td>'
            f'<td>{e(p["domainname"])}</td><td>{p["level"]}</td>'
            f'<td>{e(str(p["status_code"] or ""))}</td>'
            f'<td>{e(p["lang"] or "")}</td>'
            f'<td>{e(str(p["html_bytes"] or ""))}</td></tr>')
    return f"""<h1>{i18n.t("nav_stranice", lang)}</h1>
{_filtri("/stranice", [("q", i18n.t("pretraga_oznaka", lang), par.get("q", ""), None),
                       ("posao", i18n.t("poslovi", lang) + " #", par.get("posao", ""), None),
                       ("razina", i18n.t("razina", lang), par.get("razina", ""),
                        [("", i18n.t("sve", lang)), ("1", "1"), ("2", "2"), ("3", "3")]),
                       ("http", "HTTP", par.get("http", ""), None)], lang)}
{_tablica([i18n.t("naslov_stranice", lang), i18n.t("domena", lang),
           i18n.t("razina", lang), "HTTP", i18n.t("jezik_stranice", lang), "HTML B"], redovi)}
{_stranicenje(par, rez, "/stranice", lang)}"""


def ekran_dokumenti(par, lang, pobiranje_id=None):
    with _spoji() as conn:
        rez = api.list_documents(conn, search=par.get("q", ""),
                                 job_id=int(par["posao"]) if par.get("posao") else None,
                                 page=int(par.get("page", 1) or 1),
                                 wave_id=pobiranje_id)
    redovi = [f'<tr><td><a href="{e(d["resource_url"])}">{e(d["resource_url"])}</a><br>'
              f'<span class="meta">{e(d["local_path"] or "")}</span></td>'
              f'<td>{e(d["file_type"] or "")}</td>'
              f'<td>{e(str(d["file_size_bytes"] or ""))}</td>'
              f'<td>{e(d["tekst_status"] or "—")} '
              f'({e(str(d["char_count"] or 0))} {i18n.t("znakova", lang)})</td></tr>'
              for d in rez["items"]]
    return f"""<h1>{i18n.t("nav_dokumenti", lang)}</h1>
{_filtri("/dokumenti", [("q", i18n.t("pretraga_oznaka", lang), par.get("q", ""), None),
                        ("posao", i18n.t("poslovi", lang) + " #", par.get("posao", ""), None)], lang)}
{_tablica([i18n.t("datoteka", lang), i18n.t("tip", lang), i18n.t("velicina", lang),
           i18n.t("tekst_status", lang)], redovi)}
{_stranicenje(par, rez, "/dokumenti", lang)}"""


def _embedding_upita(upit):
    req = urllib.request.Request(
        OLLAMA + "/api/embed",
        data=json.dumps({"model": "bge-m3", "input": [upit]}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["embeddings"][0]


def ekran_rag(par, lang, pobiranje_id=None):
    """RAG pretraga (ADR 0032): samo globalno odabrano pobiranje, i to
    kad je završeno i embedding mu je završen (ADR 0029)."""
    upit = par.get("q", "").strip()
    odabrano = str(pobiranje_id) if pobiranje_id else ""
    rezultati, nacin, poruka = [], "", ""
    with _spoji() as conn:
        pobiranja = api.rag_pobiranja(conn)
        dostupna = {str(r["id"]) for r in pobiranja}
        if upit and pobiranja and (not odabrano or odabrano in dostupna):
            crawling_id = int(odabrano) if odabrano else None
            try:
                rezultati = api.search_chunks_vector(
                    conn, _embedding_upita(upit), limit=20,
                    crawling_id=crawling_id,
                    dostupna=[r["id"] for r in pobiranja])
                nacin = "bge-m3 vector"
            except Exception:
                rezultati = api.search_chunks(
                    conn, upit, crawling_id=crawling_id,
                    dostupna=[r["id"] for r in pobiranja])["items"]
                nacin = "tekst / text"
        elif upit and odabrano and odabrano not in dostupna:
            poruka = i18n.t("rag_nije_dostupno", lang)
    if not pobiranja:
        poruka = i18n.t("rag_nema_pobiranja", lang)
    redovi = []
    for r in rezultati:
        veza = r.get("page_url") or r.get("document_url") or ""
        slicnost = (f'{r["slicnost"]:.3f}' if r.get("slicnost") is not None else "")
        redovi.append(
            f'<tr><td>{e(r["isjecak"])}<br><span class="meta">'
            f'<a href="{e(veza)}" target="_blank" rel="noopener">{e(veza)}</a></span></td>'
            f'<td>{slicnost}</td></tr>')
    tijelo = (_tablica([i18n.t("nav_rag", lang), i18n.t("slicnost", lang)], redovi)
              if redovi else
              (f'<p>{e(poruka or i18n.t("nema_rezultata", lang))}</p>'
               if upit or poruka else ""))
    opcije = [(str(r["id"]), r["name"]) for r in pobiranja
              if str(r["id"]) == odabrano] or [("", "—")]
    return f"""<h1>{i18n.t("nav_rag", lang)}</h1>
<p class="meta">{i18n.t("rag_upit", lang)}{" · " + e(nacin) if nacin else ""}</p>
<p class="meta">{i18n.t("rag_opseg", lang)}</p>
{_filtri("/rag", [("q", i18n.t("upit_oznaka", lang), upit, None),
                  ("pobiranje", i18n.t("rag_pobiranje", lang), odabrano, opcije)],
         lang, gumb_kljuc="trazi")}
{tijelo}"""


def _srv_broj(v, dec=1):
    try:
        return f"{float(v):.{dec}f}".replace(".", ",")
    except (TypeError, ValueError):
        return "—"


def _srv_velicina(b):
    """Bajtovi u čitljivu veličinu (GiB/TiB…), — kad nema podatka."""
    try:
        b = float(b)
    except (TypeError, ValueError):
        return "—"
    for jedinica in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(b) < 1024 or jedinica == "TiB":
            return f"{_srv_broj(b, 0 if jedinica == 'B' else 1)} {jedinica}"
        b /= 1024
    return "—"


def _srv_postotak(dio, ukupno):
    try:
        return round(100.0 * float(dio) / float(ukupno), 1) if ukupno else None
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _srv_traka(postotak, lang, oznaka=""):
    """Traka zauzeća: zelena < 70 %, upozorenje 70–90 %, crvena > 90 %."""
    if postotak is None:
        return f'<span class="meta">{i18n.t("srv_nema_podatka", lang)}</span>'
    p = max(0.0, min(100.0, float(postotak)))
    klasa = "srv-ok" if p < 70 else ("srv-upozorenje" if p <= 90 else "srv-lose")
    return (f'<div class="srv-traka" role="img" '
            f'aria-label="{e(oznaka)} {_srv_broj(p)}%">'
            f'<div class="{klasa}" style="width:{p:.1f}%"></div></div>')


def _srv_kartica(naziv, vrijednost, detalj, postotak, lang):
    return (f'<div class="kartica-stat srv-kartica">'
            f'<div class="naziv">{e(naziv)}</div>'
            f'<div class="veliki">{e(vrijednost)}</div>'
            f'{_srv_traka(postotak, lang, naziv)}'
            f'<div class="meta">{e(detalj)}</div></div>')


def _srv_red(oznaka, vrijednost):
    return (f'<div class="srv-red"><span>{e(oznaka)}</span>'
            f'<strong>{e(vrijednost)}</strong></div>')


def _srv_panel(naslov, tijelo):
    return f'<section class="panel srv-panel"><h2>{e(naslov)}</h2>{tijelo}</section>'


def _srv_uptime(sekunde, lang):
    try:
        s = int(sekunde)
    except (TypeError, ValueError):
        return "—"
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m = s // 60
    dijelovi = []
    if d:
        dijelovi.append(f'{d} {i18n.t("srv_dana", lang)}')
    if h or d:
        dijelovi.append(f"{h} h")
    dijelovi.append(f"{m} min")
    return " ".join(dijelovi)


def _srv_json(v, zadano):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return zadano
    return v if isinstance(v, (dict, list)) else zadano


def izmjeri_posluzitelj_sada(actor, spoj=None, izmjeri=None):
    """Gumb „Izmjeri sada“ (ADR 0064): ručno mjerenje, odmah.

    Mjeri se prije otvaranja veze na bazu (mjerenje traje nekoliko
    sekundi: uzorak CPU-a, GPU, servisi, direktoriji), pa se rezultat
    sprema API upisom i bilježi u upravljanje_log.
    """
    if izmjeri is None:
        from scripts.mjerenje_servera import izmjeri as izmjeri
    mjerenje = izmjeri()
    spoj = spoj or _spoji
    with spoj() as conn:
        return api.spremi_mjerenje_servera(conn, mjerenje, actor=actor)


def _srv_gumb_izmjeri(lang):
    t = lambda k: i18n.t(k, lang)  # noqa: E731
    return (f'<form method="post" action="/upravljanje/posluzitelj-izmjeri" '
            f'style="display:inline-block;margin:0 0 1rem" '
            f'onsubmit="var g=this.querySelector(\'button\');'
            f'g.disabled=true;g.textContent=\'{t("srv_mjerenje_u_tijeku")}\'">'
            f'<button type="submit">{t("srv_izmjeri_sada")}</button></form>')


def prikaz_posluzitelja(zadnje, povijest, par, lang):
    """Poslužitelj (ADR 0047): sažetak gore, cjeline u panelima.

    Prije su se ispisivali sirovi ključevi i JSON zadnjeg mjerenja;
    sada su podaci grupirani (CPU/RAM, disk, GPU, AI, servisi, mreža)
    s trakama zauzeća, a povijest je tablica po 10 mjerenja.
    """
    t = lambda k: i18n.t(k, lang)  # noqa: E731
    if not zadnje:
        return (f'<h1>{t("nav_posluzitelj")}</h1>'
                f'{_srv_gumb_izmjeri(lang)}'
                f'<section class="panel"><p>{t("srv_nema_mjerenja")}</p>'
                f'</section>')
    disk = _srv_json(zadnje.get("disk"), {})
    particije = disk.get("particije") or []
    direktoriji = disk.get("direktoriji") or []
    gpu_sirovo = _srv_json(zadnje.get("gpu"), {})
    gpu = gpu_sirovo if isinstance(gpu_sirovo, list) else []
    modeli = _srv_json(zadnje.get("models"), {})
    aktivnost = _srv_json(zadnje.get("ai_activity"), {})
    servisi = _srv_json(zadnje.get("services"), {})
    cron = _srv_json(zadnje.get("cron"), [])
    cron = cron if isinstance(cron, list) else []
    mreza = _srv_json(zadnje.get("network"), {})

    cpu = zadnje.get("cpu_percent")
    ram_p = _srv_postotak(zadnje.get("ram_used_bytes"),
                          zadnje.get("ram_total_bytes"))
    glavna = next((x for x in particije if x.get("mount") == "/"), None) or         max(particije, key=lambda x: x.get("total") or 0, default=None)
    gpu_util = [g["util_percent"] for g in gpu
                if isinstance(g, dict) and g.get("util_percent") is not None]
    gpu_p = round(sum(gpu_util) / len(gpu_util), 1) if gpu_util else None
    aktivnih = sum(1 for v in servisi.values() if v == "active")

    kartice = "".join([
        _srv_kartica("CPU", f"{_srv_broj(cpu)} %",
                     f'{t("srv_load")} {_srv_broj(zadnje.get("load1"), 2)} / '
                     f'{_srv_broj(zadnje.get("load5"), 2)} / '
                     f'{_srv_broj(zadnje.get("load15"), 2)}', cpu, lang),
        _srv_kartica("RAM", f"{_srv_broj(ram_p)} %",
                     f'{_srv_velicina(zadnje.get("ram_used_bytes"))} / '
                     f'{_srv_velicina(zadnje.get("ram_total_bytes"))}',
                     ram_p, lang),
        _srv_kartica(t("srv_disk"),
                     f'{_srv_broj(glavna.get("percent"))} %' if glavna else "—",
                     (f'{glavna.get("mount", "")} · '
                      f'{_srv_velicina(glavna.get("used"))} / '
                      f'{_srv_velicina(glavna.get("total"))} · '
                      f'{t("srv_slobodno")} {_srv_velicina(glavna.get("free"))}'
                      if glavna else t("srv_nema_podatka")),
                     glavna.get("percent") if glavna else None, lang),
        _srv_kartica("GPU", f"{_srv_broj(gpu_p)} %",
                     f'{len(gpu)} × GPU' if gpu else t("srv_nema_podatka"),
                     gpu_p, lang),
        _srv_kartica(t("srv_servisi"), f"{aktivnih}/{len(servisi)}",
                     t("srv_servisi_aktivni"),
                     _srv_postotak(aktivnih, len(servisi)), lang),
    ])

    cpu_ram = "".join([
        _srv_red("CPU", f"{_srv_broj(cpu)} %"),
        _srv_traka(cpu, lang, "CPU"),
        _srv_red(t("srv_load") + " 1 / 5 / 15 min",
                 f'{_srv_broj(zadnje.get("load1"), 2)} / '
                 f'{_srv_broj(zadnje.get("load5"), 2)} / '
                 f'{_srv_broj(zadnje.get("load15"), 2)}'),
        _srv_red("RAM", f'{_srv_velicina(zadnje.get("ram_used_bytes"))} / '
                        f'{_srv_velicina(zadnje.get("ram_total_bytes"))} '
                        f'({_srv_broj(ram_p)} %)'),
        _srv_traka(ram_p, lang, "RAM"),
        _srv_red("Swap", f'{_srv_velicina(zadnje.get("swap_used_bytes"))} / '
                         f'{_srv_velicina(zadnje.get("swap_total_bytes"))}'),
        _srv_red(t("srv_uptime"), _srv_uptime(zadnje.get("uptime_s"), lang)),
    ])

    redovi_part = "".join(
        f'<tr><td class="mono">{e(x.get("mount", ""))}</td>'
        f'<td class="broj">{_srv_velicina(x.get("used"))}</td>'
        f'<td class="broj">{_srv_velicina(x.get("total"))}</td>'
        f'<td class="broj">{_srv_velicina(x.get("free"))}</td>'
        f'<td class="srv-celija-traka">{_srv_traka(x.get("percent"), lang, x.get("mount", ""))}'
        f'<span class="meta">{_srv_broj(x.get("percent"))} %</span></td></tr>'
        for x in particije)
    redovi_dir = "".join(
        f'<tr><td class="mono">{e(x.get("path", ""))}</td>'
        f'<td class="broj">{_srv_velicina(x.get("bytes"))}</td>'
        f'<td class="broj">{e(x.get("files", "—"))}</td></tr>'
        for x in sorted(direktoriji, key=lambda x: -(x.get("bytes") or 0)))
    disk_tijelo = (
        _tablica([t("srv_particija"), t("srv_zauzeto"), t("srv_ukupno"),
                  t("srv_slobodno"), "%"],
                 [redovi_part] if redovi_part else [])
        + (f'<h3>{t("srv_direktoriji")}</h3>' + _tablica(
            [t("srv_direktorij"), t("velicina"), t("srv_datoteka")],
            [redovi_dir]) if redovi_dir else ""))

    if gpu:
        gpu_tijelo = "".join(
            f'<div class="srv-gpu"><h3>GPU {e(g.get("index", ""))} · '
            f'{e(g.get("name", ""))}</h3>'
            + _srv_red(t("srv_iskoristenost"),
                       f'{_srv_broj(g.get("util_percent"), 0)} %')
            + _srv_traka(g.get("util_percent"), lang, "GPU")
            + _srv_red("VRAM",
                       f'{_srv_broj((g.get("vram_used_mib") or 0) / 1024)} / '
                       f'{_srv_broj((g.get("vram_total_mib") or 0) / 1024)} GiB')
            + _srv_traka(_srv_postotak(g.get("vram_used_mib"),
                                       g.get("vram_total_mib")), lang, "VRAM")
            + _srv_red(t("srv_temperatura"),
                       f'{_srv_broj(g.get("temp_c"), 0)} °C')
            + _srv_red(t("srv_snaga"), f'{_srv_broj(g.get("power_w"), 0)} W')
            + "</div>" for g in gpu if isinstance(g, dict))
    else:
        gpu_tijelo = f'<p class="meta">{t("srv_nema_podatka")}</p>'
        if isinstance(gpu_sirovo, dict) and gpu_sirovo.get("greska"):
            gpu_tijelo += f'<p class="greska">{e(gpu_sirovo["greska"])}</p>'

    ucitani = modeli.get("ollama_ucitani") or []
    dostupni = modeli.get("ollama_dostupni") or []
    ai_redovi = [_srv_red("vLLM", ", ".join(modeli.get("vllm") or []) or "—"),
                 _srv_red(t("srv_ollama_ucitani"),
                          ", ".join(
                              f'{m.get("name", "")} '
                              f'({_srv_velicina(m.get("size_vram"))})'
                              for m in ucitani) or "—"),
                 _srv_red(t("srv_zahtjevi_tijeku"),
                          _srv_broj(aktivnost.get("vllm_zahtjevi_u_tijeku"), 0)),
                 _srv_red(t("srv_zahtjevi_red"),
                          _srv_broj(aktivnost.get("vllm_zahtjevi_u_redu"), 0))]
    if dostupni:
        ai_redovi.append(
            f'<details><summary>{t("srv_ollama_dostupni")} '
            f'({len(dostupni)})</summary><p class="meta">'
            f'{e(", ".join(dostupni))}</p></details>')
    # greska se prikazuje samo kad podatka nema (prvi kandidat moze pasti,
    # a drugi uspjeti pa greska ostane zapisana uz ispravan popis)
    if modeli.get("ollama_greska") and not ucitani:
        ai_redovi.append(f'<p class="greska">{e(modeli["ollama_greska"])}</p>')
    if modeli.get("vllm_greska") and not modeli.get("vllm"):
        ai_redovi.append(f'<p class="greska">{e(modeli["vllm_greska"])}</p>')

    servisi_tijelo = "".join(
        f'<div class="srv-red"><span class="mono">{e(ime)}</span>'
        f'<span class="status-oznaka '
        f'{"s-tocno" if stanje == "active" else "s-netocno"}">'
        f'{e(t("srv_aktivan") if stanje == "active" else stanje)}</span></div>'
        for ime, stanje in sorted(servisi.items())) or         f'<p class="meta">{t("srv_nema_podatka")}</p>'

    sucelja = mreza.get("sucelja") or []
    mreza_tijelo = _tablica(
        [t("srv_sucelje"), t("srv_primljeno"), t("srv_poslano")],
        ["".join(f'<tr><td class="mono">{e(x.get("name", ""))}</td>'
                 f'<td class="broj">{_srv_velicina(x.get("rx_bytes"))}</td>'
                 f'<td class="broj">{_srv_velicina(x.get("tx_bytes"))}</td></tr>'
                 for x in sucelja)] if sucelja else [])
    if cron:
        mreza_tijelo += (
            f'<details><summary>cron ({len(cron)})</summary>'
            + "".join(f'<p class="meta mono">{e(c.get("izvor", ""))}: '
                      f'{e(c.get("linija", ""))}</p>'
                      for c in cron if isinstance(c, dict))
            + "</details>")

    def povijest_red(m):
        m_disk = _srv_json(m.get("disk"), {})
        m_part = m_disk.get("particije") or []
        m_glavna = next((x for x in m_part if x.get("mount") == "/"), None) or             max(m_part, key=lambda x: x.get("total") or 0, default=None)
        m_gpu = [g["util_percent"] for g in _srv_json(m.get("gpu"), [])
                 if isinstance(g, dict) and g.get("util_percent") is not None]
        return (f'<tr><td>{e(str(m.get("measured_at", ""))[:16])}</td>'
                f'<td class="broj">{_srv_broj(m.get("cpu_percent"))}</td>'
                f'<td class="broj">{_srv_broj(_srv_postotak(m.get("ram_used_bytes"), m.get("ram_total_bytes")))}</td>'
                f'<td class="broj">{_srv_broj(m.get("load1"), 2)}</td>'
                f'<td class="broj">{_srv_broj(m_glavna.get("percent")) if m_glavna else "—"}</td>'
                f'<td class="broj">{_srv_broj(sum(m_gpu) / len(m_gpu)) if m_gpu else "—"}</td></tr>')

    povijest_tijelo = _tablica(
        [t("mjerenje"), "CPU %", "RAM %", "load 1",
         t("srv_disk") + " %", "GPU %"],
        ["".join(povijest_red(m) for m in povijest["items"])]
        if povijest["items"] else [])

    return f"""<h1>{t("nav_posluzitelj")}</h1>
<p class="meta"><strong>{e(zadnje.get("hostname", ""))}</strong> ·
{t("srv_zadnje_mjerenje")}: {e(str(zadnje.get("measured_at", ""))[:16])} ·
{t("srv_uptime")}: {_srv_uptime(zadnje.get("uptime_s"), lang)}</p>
{_srv_gumb_izmjeri(lang)}
<div class="kartice srv-kartice">{kartice}</div>
<div class="srv-mreza">
{_srv_panel(t("srv_cpu_ram"), cpu_ram)}
{_srv_panel(t("srv_disk"), disk_tijelo)}
{_srv_panel("GPU", gpu_tijelo)}
{_srv_panel(t("srv_ai"), "".join(ai_redovi))}
{_srv_panel(t("srv_servisi"), servisi_tijelo)}
{_srv_panel(t("srv_mreza"), mreza_tijelo)}
</div>
<section class="panel srv-panel"><h2>{t("posluzitelj_povijest")}</h2>
{povijest_tijelo}
{_stranicenje(par, povijest, "/posluzitelj", lang)}</section>
<script>setTimeout(function(){{location.reload();}},60000);</script>"""


def ekran_posluzitelj(par, lang, pobiranje_id=None):
    with _spoji() as conn:
        zadnje = api.latest_server_metric(conn) or {}
        povijest = api.list_server_metrics(conn, page=int(par.get("page", 1) or 1),
                                           per_page=10)
    return prikaz_posluzitelja(zadnje, povijest, par, lang)


# Šifrarnici dodatnih analiza (ADR 0100): generički odjeljak s
# pretragom, straničenjem po 10 i obrascem uređivanja hr/en.
_SIFRARNICI_ANALIZA_UI = (
    ("semantic_type", "semanticki_tipovi"),
    ("security_finding_type", "sigurnosni_nalazi"),
    ("third_party_service", "trece_usluge"),
    ("link_relation", "relacije_poveznica"),
    ("port_type", "sifrarnik_portova"),
    ("browser_security_finding_type", "sifrarnik_preglednika"),
    ("ai_finding_type", "sifrarnik_ai"),
    ("green_finding_type", "sifrarnik_odrzivost"),
)


def _odjeljak_sifrarnika_analize(par, lang, tablica, naslov_kljuc,
                                 popis):
    redovi = [
        f'<tr><td class="mono">{e(v["code"])}</td>'
        f'<td>{e(v.get("category") or "")}</td>'
        f'<td>{e((v["name_hr"] if lang == "hr" else v["name_en"]) or v["name_hr"] or "")}'
        f'<br><span class="meta">{e((v["description_hr"] if lang == "hr" else v["description_en"]) or "")}</span></td>'
        f'<td>{e(i18n.t("opis_" + v["description_status"], lang))}</td>'
        f'<td class="broj">{v.get("nalaza") or 0}</td>'
        f'<td>{e(str(v["last_seen_at"] or "")[:10])}</td>'
        f'<td>{"✓" if v["is_active"] else "—"}</td></tr>'
        for v in popis["items"]]
    opcije_opisa = "".join(
        f'<option value="{st}">{e(i18n.t("opis_" + st, lang))}</option>'
        for st in api.STATUSI_OPISA)
    return f"""<h2>{i18n.t(naslov_kljuc, lang)}</h2>
<p>{i18n.t("sifrarnik_analiza_opis", lang)}</p>
{_tablica([i18n.t("kod", lang), i18n.t("teh_kategorija", lang),
           i18n.t("naziv", lang), i18n.t("w3c_status_opisa", lang),
           i18n.t("nalaza_broj", lang), i18n.t("zadnji_vidjen", lang),
           i18n.t("aktivan", lang)], redovi)}
<p class="meta">{i18n.t("ukupno_redova", lang)}: {popis["total"]}</p>
<form method="post" action="/upravljanje/sifrarnik-analize">
<input type="hidden" name="tablica" value="{tablica}">
<label>{i18n.t("kod", lang)} <input name="kod" required></label>
<label>{i18n.t("naziv", lang)} hr <input name="name_hr"></label>
<label>{i18n.t("naziv", lang)} en <input name="name_en"></label>
<label>{i18n.t("opis", lang)} hr <input name="description_hr"></label>
<label>{i18n.t("opis", lang)} en <input name="description_en"></label>
<label>{i18n.t("w3c_status_opisa", lang)} <select name="description_status">{opcije_opisa}</select></label>
<label>{i18n.t("redoslijed", lang)} <input name="sort_order" type="number" value="0"></label>
<label>{i18n.t("aktivan", lang)} <input name="is_active" type="checkbox" value="1" checked></label>
<button type="submit">{i18n.t("spremi", lang)}</button></form>"""


def ekran_graf_poveznica(par, lang, pobiranje_id=None):
    """Program Graf poveznica (ADR 0100): top čvorovi i bridovi
    odabranog pobiranja, pretraga i straničenje po 10. Samo sustav."""
    with _spoji() as conn:
        graf = api.graf_poveznica(
            conn, pobiranje_id, search=par.get("q", ""),
            page=int(par.get("page", 1) or 1), per_page=10)
    saz = graf["sazetak"]
    if not saz.get("bridova"):
        tijelo = f'<p class="meta">{e(i18n.t("graf_nema", lang))}</p>'
    else:
        def top_redovi(stavke, drugi):
            return [f'<tr><td>{e(x["host"])}</td>'
                    f'<td class="broj">{x["poveznica"]}</td>'
                    f'<td class="broj">{x[drugi]}</td></tr>'
                    for x in stavke]
        bridovi = [
            f'<tr><td>{e(b["izvor"])}</td><td>{e(b["cilj"])}</td>'
            f'<td>{e((b["relacija_hr"] if lang == "hr" else b["relacija_en"]) or b["relacija"] or "")}</td>'
            f'<td class="broj">{b["link_count"]}</td></tr>'
            for b in graf["bridovi"]["items"]]
        tijelo = f"""<p><strong>{saz["bridova"]} / {saz["poveznica"]} /
{saz["izvora"]} / {saz["ciljeva"]}</strong>
<span class="meta">{e(i18n.t("graf_sazetak", lang))}</span></p>
<h2>{i18n.t("graf_top_ciljevi", lang)}</h2>
{_tablica([i18n.t("graf_cilj", lang), i18n.t("graf_poveznica_broj", lang),
           i18n.t("graf_izvor", lang)], top_redovi(graf["top_ciljevi"], "izvora"))}
<h2>{i18n.t("graf_top_izvori", lang)}</h2>
{_tablica([i18n.t("graf_izvor", lang), i18n.t("graf_poveznica_broj", lang),
           i18n.t("graf_cilj", lang)], top_redovi(graf["top_izvori"], "ciljeva"))}
<h2>{i18n.t("graf_bridovi", lang)}</h2>
<form method="get" action="/graf-poveznica" role="search">
<label>{i18n.t("pretraga", lang)} <input name="q" value="{e(par.get("q", ""))}"></label>
<button type="submit">{i18n.t("trazi", lang)}</button></form>
{_tablica([i18n.t("graf_izvor", lang), i18n.t("graf_cilj", lang),
           i18n.t("graf_relacija", lang),
           i18n.t("graf_poveznica_broj", lang)], bridovi)}
{_stranicenje(par, graf["bridovi"], "/graf-poveznica", lang)}"""
    gumbi = (
        '<p class="cosmograph-gumbi">'
        f'<a class="gumb" target="_blank" rel="noopener" '
        f'href="/graf-poveznica/cosmograph?vrsta=domene">'
        f'{i18n.t("graf_cosmograph_domene", lang)}</a> '
        f'<a class="gumb" target="_blank" rel="noopener" '
        f'href="/graf-poveznica/cosmograph?vrsta=stranice">'
        f'{i18n.t("graf_cosmograph_stranice", lang)}</a></p>'
        f'<p class="meta">{i18n.t("graf_cosmograph_opis", lang)}</p>')
    return f"""<h1>{i18n.t("nav_graf_poveznica", lang)}</h1>
{gumbi}
<p>{i18n.t("graf_opis", lang)}</p>
{tijelo}"""



def podaci_cosmograph(lang, pobiranje_id, vrsta):
    """JSON za Cosmograph stranicu (ADR 0119)."""
    with _spoji() as conn:
        return api.graf_cosmograph(conn, pobiranje_id, vrsta)


def ekran_cosmograph(lang, pobiranje_id, vrsta):
    """Cosmograph pregled (ADR 0119, analize ADR 0121): nova
    kartica, puna sirina, bez lijevog izbornika; gore podaci o
    pobiranju i alatna traka (trazilica, filtri, izvoz), graf
    lijevo, panel analize desno. Lokalni bundle, bez CDN-a."""
    if vrsta not in ("domene", "stranice"):
        vrsta = "domene"
    with _spoji() as conn:
        graf = api.graf_cosmograph(conn, pobiranje_id, vrsta)
    pob = graf["pobiranje"]
    naslov = i18n.t("graf_cosmograph_domene" if vrsta == "domene"
                    else "graf_cosmograph_stranice", lang)
    meta = " · ".join([
        f'{i18n.t("graf_status", lang)}: {e(pob["status"])}',
        f'{i18n.t("graf_pocetak", lang)}: {e(pob["startdate"] or "")}',
        f'{i18n.t("graf_kraj", lang)}: {e(pob["enddate"] or "—")}',
        f'{i18n.t("graf_razina", lang)}: {pob["levels_crawling"]}',
        f'{i18n.t("graf_niti", lang)}: {pob["thread_count"]}',
        f'{i18n.t("graf_cvorova", lang)}: {len(graf["cvorovi"])}',
        f'{i18n.t("graf_bridova_broj", lang)}: '
        f'{len(graf["bridovi"])} / {graf["ukupno_bridova"]}',
    ])
    skraceno = (f'<span class="meta">'
                f'{i18n.t("graf_skraceno", lang)}</span>'
                if graf["skraceno"] else "")
    oznake = {
        "klik_uputa": i18n.t("graf_klik_uputa", lang),
        "najjaci": i18n.t("graf_najjaci", lang),
        "izlazne": i18n.t("graf_izlazne", lang),
        "ulazne": i18n.t("graf_ulazne", lang),
        "susjeda": i18n.t("graf_susjeda", lang),
        "poveznica_ukupno": i18n.t("graf_poveznica_ukupno", lang),
        "vrsta_hr": i18n.t("graf_vrsta_hr", lang),
        "vrsta_vanjski": i18n.t("graf_vrsta_vanjski", lang),
        "prikazi_jos": i18n.t("graf_prikazi_jos", lang),
        "nema_rezultata": i18n.t("graf_nema_rezultata", lang),
        "filtar_aktivan": i18n.t("graf_filtar_aktivan", lang),
        "veza": i18n.t("graf_veza", lang),
        "jacina": i18n.t("graf_jacina", lang),
        "greska": i18n.t("graf_cosmograph_greska", lang),
    }
    postavke = json.dumps(
        {"vrsta": vrsta, "lang": lang, "labels": oznake},
        ensure_ascii=False)
    t = lambda k: i18n.t(k, lang)  # noqa: E731
    return f"""<!DOCTYPE html><html lang="{lang}"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(naslov)} — {e(pob["name"])} — PRAPROD</title>
<style>
*{{box-sizing:border-box}}
html,body{{margin:0;height:100%;font-family:system-ui,-apple-system,
"Segoe UI",sans-serif;font-size:18px;color:#26282a;background:#f4f4f5}}
body{{display:flex;flex-direction:column}}
header{{padding:.6rem 1rem;border-bottom:3px solid #cc2229;background:#fff;
display:flex;flex-wrap:wrap;gap:.4rem 1.2rem;align-items:baseline}}
header h1{{font-size:1.3rem;margin:0}}
.meta{{color:#555}}
#alatna{{display:flex;flex-wrap:wrap;gap:.6rem 1rem;align-items:end;
padding:.6rem 1rem;background:#fff;border-bottom:1px solid #d8d9da}}
#alatna label{{display:flex;flex-direction:column;gap:.2rem;
font-size:.95rem;font-weight:600}}
#alatna label.okvir{{flex-direction:row;align-items:center;gap:.45rem;
min-height:3.2rem;font-weight:400}}
#alatna input[type=search],#alatna input[type=number]{{
font-size:1.05rem;min-height:3.2rem;padding:.4rem .7rem;
border:2px solid #929496;border-radius:14px;background:#fff}}
#alatna input[type=checkbox]{{width:1.5rem;height:1.5rem;
accent-color:#cc2229}}
#alatna button{{font-size:1.05rem;font-weight:700;min-height:3.2rem;
padding:.4rem 1rem;border:2px solid #cc2229;border-radius:14px;
background:#cc2229;color:#fff;cursor:pointer}}
#alatna button.sekundarni{{background:#f4f4f5;color:#26282a;
border-color:#929496}}
#alatna button:hover{{filter:brightness(1.08)}}
:focus-visible{{outline:3px solid #cc2229;outline-offset:2px}}
.trazilica-okvir{{position:relative}}
#rezultati{{position:absolute;top:100%;left:0;right:0;z-index:20;
background:#fff;border:1px solid #929496;border-radius:0 0 14px 14px;
max-height:22rem;overflow:auto}}
#rezultati:empty{{border:none}}
#rezultati .rezultat{{display:block;width:100%;text-align:left;
background:#fff;color:#26282a;border:none;border-radius:0;
min-height:2.8rem;font-weight:400;word-break:break-all}}
#rezultati .rezultat:hover{{background:#f4f4f5}}
main{{flex:1;display:flex;min-height:0;width:100vw}}
#graf{{flex:1;min-width:0;background:#fff}}
aside{{width:24rem;max-width:40vw;overflow:auto;background:#fff;
border-left:1px solid #d8d9da;padding:1rem}}
aside h2{{font-size:1.2rem;margin:.2rem 0 .6rem}}
aside h3{{font-size:1.05rem;margin:1rem 0 .4rem}}
.cvor-naziv{{word-break:break-all}}
.uputa{{color:#555}}
.susjedi{{list-style:none;margin:0;padding:0}}
.susjedi li{{border-bottom:1px solid #ececed}}
.susjed,.jos{{display:flex;justify-content:space-between;gap:1rem;
width:100%;text-align:left;background:none;border:none;cursor:pointer;
font-size:1rem;padding:.55rem .2rem;color:#26282a}}
.susjed:hover,.jos:hover{{background:#f4f4f5}}
.susjed .naziv{{word-break:break-all}}
.susjed .tezina{{font-variant-numeric:tabular-nums;font-weight:700;
text-align:right}}
#stanje{{padding:.4rem 1rem;color:#555;background:#fff;
border-top:1px solid #d8d9da}}
@media (max-width:760px){{main{{flex-direction:column}}
#graf{{min-height:55vh}}aside{{width:100%;max-width:none;
border-left:none;border-top:1px solid #d8d9da}}}}
</style></head><body>
<header><h1>{e(naslov)}: {e(pob["name"])}</h1>
<span>{meta}</span>{skraceno}</header>
<div id="alatna" role="toolbar">
<span class="trazilica-okvir"><label>{t("graf_trazi_cvor")}
<input type="search" id="trazilica" autocomplete="off"
placeholder="ffos.hr"></label><span id="rezultati"></span></span>
<label class="okvir"><input type="checkbox" id="filtar-hr" checked>
{t("graf_samo_hr")}</label>
<label class="okvir"><input type="checkbox" id="filtar-vanjski" checked>
{t("graf_vanjski")}</label>
<label>{t("graf_min_jacina")}
<input type="number" id="filtar-jacina" value="1" min="1" step="1">
</label>
<button type="button" id="gumb-filtar">{t("graf_primijeni")}</button>
<button type="button" id="gumb-ponisti" class="sekundarni">
{t("graf_ponisti")}</button>
<label class="okvir"><input type="checkbox" id="oznake" checked>
{t("graf_oznake")}</label>
<button type="button" id="gumb-cijeli" class="sekundarni">
{t("graf_cijeli")}</button>
<button type="button" id="izvoz-png" class="sekundarni">
{t("graf_izvoz_png")}</button>
<button type="button" id="izvoz-csv" class="sekundarni">
{t("izvoz_csv")}</button>
<button type="button" id="izvoz-json" class="sekundarni">
{t("izvoz_json")}</button>
<span class="meta">{t("graf_izvoz_opis")}</span>
</div>
<main><div id="graf"></div>
<aside aria-label="{t("graf_panel")}"><div id="panel-sadrzaj">
<p class="uputa">{t("graf_klik_uputa")}</p></div></aside></main>
<div id="stanje">{t("graf_ucitavanje")}</div>
<script>window.PRAPROD_COSMOGRAPH = {postavke};</script>
<script src="../static/cosmograph-2.6.1/cosmograph.js"></script>
<script src="../static/cosmograph-analize.js"></script>
</body></html>"""


def ekran_sifrarnici(par, lang, pobiranje_id=None):
    with _spoji() as conn:
        kategorije = api.list_categories(conn, search=par.get("q", ""),
                                         per_page=100)["items"]
        cloud_sustavi = api.list_cloud_systems(
            conn, search=par.get("q", ""), per_page=100)["items"]
        strucnjaci = api.list_experts(conn, per_page=100)["items"]
        tehnologije = api.list_technologies(
            conn, search=par.get("q", ""), per_page=100)["items"]
        tipovi = api.list_document_types(
            conn, search=par.get("q", ""),
            support_status=par.get("podrska", ""),
            page=int(par.get("page_tip", 1) or 1), per_page=10)
        w3c_vrste = api.list_w3c_error_types(
            conn, search=par.get("q_w3c", ""),
            kind=par.get("vrsta_w3c", ""), type_=par.get("tip_w3c", ""),
            description_status=par.get("opis_w3c", ""),
            page=int(par.get("page_w3c", 1) or 1), per_page=10)
        analize_sifrarnici = {
            tablica: api.list_analysis_codebook(
                conn, tablica, search=par.get("q", ""), per_page=10)
            for tablica, _naslov in _SIFRARNICI_ANALIZA_UI}
    redovi_kat = [
        f'<tr><td>{e(k["code"])}</td><td>{e(k["name_hr"])}</td>'
        f'<td>{e(k["name_en"] or "")}</td><td>{e(k["name_uk"] or "")}</td>'
        f'<td>{k["sort_order"]}</td><td>{"✓" if k["is_active"] else "—"}</td></tr>'
        for k in kategorije]
    redovi_cloud = [
        f'<tr><td>{e(s["code"])}</td><td>{e(s["name_hr"])}</td>'
        f'<td>{e(s["name_en"] or "")}</td>'
        f'<td>{e(s["description_hr"] or "")}</td>'
        f'<td>{e(s["description_en"] or "")}</td>'
        f'<td>{s["sort_order"]}</td>'
        f'<td>{"✓" if s["is_active"] else "—"}</td>'
        f'<td>{s.get("domena") or 0}</td></tr>'
        for s in cloud_sustavi]
    redovi_str = [
        f'<tr><td>{e(s["slug"])}</td><td>{e(s["full_name"])}</td>'
        f'<td>{e(s["area"] or "")}</td><td>{"admin" if s["is_admin"] else ""}</td>'
        f'<td>{"✓" if s["is_active"] else "—"}</td></tr>' for s in strucnjaci]
    redovi_teh = [
        f'<tr><td>{e(t["code"])}</td><td>{e(t["name"])}</td>'
        f'<td>{e(t["category_hr"] or "")}</td>'
        f'<td>{e(t["category_en"] or "")}</td>'
        f'<td>{e(t["website"] or "")}</td>'
        f'<td>{"✓" if t["is_active"] else "—"}</td>'
        f'<td>{t.get("domena") or 0}</td></tr>'
        for t in tehnologije]
    def podrska_tekst(status):
        return i18n.t(f"podrska_{status}", lang)
    redovi_tip = [
        f'<tr><td class="mono">{e(t["mime_type"])}</td>'
        f'<td>{e(t["extensions"] or "")}</td>'
        f'<td>{e(t["name_hr"] if lang == "hr" else t["name_en"] or t["name_hr"] or "")}</td>'
        f'<td>{e(t["category"] or "")}</td>'
        f'<td>{e(t["processor"] or "")}</td>'
        f'<td>{e(podrska_tekst(t["support_status"]))}</td>'
        f'<td class="broj">{t.get("dokumenata") or 0}</td>'
        f'<td>{e(str(t["last_seen_at"] or "")[:10])}</td>'
        f'<td>{"✓" if t["is_active"] else "—"}</td></tr>'
        for t in tipovi["items"]]
    opcije_podrske = "".join(
        f'<option value="{st}"'
        f'{" selected" if par.get("podrska") == st else ""}>'
        f'{e(podrska_tekst(st))}</option>'
        for st in api.STATUSI_PODRSKE)
    opcije_kategorije = "".join(
        f'<option value="{k}">{k}</option>' for k in api.KATEGORIJE_TIPA)
    # Straničenje tipova dokumenata po 10 (page_tip, da ne dira
    # ostale odjeljke šifrarnika).
    if tipovi["pages"] > 1:
        def veza_tip(n, oznaka):
            pp = dict(par); pp["page_tip"] = str(n)
            return (f'<a href="/sifrarnici?'
                    f'{urllib.parse.urlencode(pp)}">{oznaka}</a>')
        dijelovi_tip = []
        if tipovi["page"] > 1:
            dijelovi_tip.append(veza_tip(
                tipovi["page"] - 1, i18n.t("prethodna", lang)))
        dijelovi_tip.append(
            f'{i18n.t("stranica_od", lang)} {tipovi["page"]}/'
            f'{tipovi["pages"]} ({i18n.t("ukupno_redova", lang)} '
            f'{tipovi["total"]})')
        if tipovi["page"] < tipovi["pages"]:
            dijelovi_tip.append(veza_tip(
                tipovi["page"] + 1, i18n.t("sljedeca", lang)))
        stranicenje_tip = ('<p class="stranicenje">'
                           + " · ".join(dijelovi_tip) + "</p>")
    else:
        stranicenje_tip = (f'<p class="meta">'
                           f'{i18n.t("ukupno_redova", lang)}: '
                           f'{tipovi["total"]}</p>')

    def opis_tekst(status):
        return i18n.t(f"opis_{status}", lang)
    redovi_w3c = [
        f'<tr><td>{e(v["kind"])} · {e(v["type"])}</td>'
        f'<td>{e(v["name_hr"] if lang == "hr" else v["name_en"] or v["name_hr"] or "")}'
        f'<br><span class="meta">{e(v["message_template"] or "")}</span></td>'
        f'<td>{e((v["description_hr"] if lang == "hr" else v["description_en"]) or "")}</td>'
        f'<td>{e((v["solution_hr"] if lang == "hr" else v["solution_en"]) or "")}</td>'
        f'<td>{e(opis_tekst(v["description_status"]))}</td>'
        f'<td class="broj">{v.get("gresaka") or 0}</td>'
        f'<td>{e(str(v["last_seen_at"] or "")[:10])}</td>'
        f'<td>{"✓" if v["is_active"] else "—"}</td></tr>'
        for v in w3c_vrste["items"]]
    opcije_opisa = "".join(
        f'<option value="{st}"'
        f'{" selected" if par.get("opis_w3c") == st else ""}>'
        f'{e(opis_tekst(st))}</option>' for st in api.STATUSI_OPISA)
    opcije_vrste_w3c = "".join(
        f'<option value="{v}"'
        f'{" selected" if par.get("vrsta_w3c") == v else ""}>{v}</option>'
        for v in ("html", "css"))
    opcije_tipa_w3c = "".join(
        f'<option value="{v}"'
        f'{" selected" if par.get("tip_w3c") == v else ""}>{v}</option>'
        for v in ("error", "warning", "info"))
    if w3c_vrste["pages"] > 1:
        def veza_w3c(n, oznaka):
            pp = dict(par); pp["page_w3c"] = str(n)
            return (f'<a href="/sifrarnici?'
                    f'{urllib.parse.urlencode(pp)}">{oznaka}</a>')
        dijelovi_w3c = []
        if w3c_vrste["page"] > 1:
            dijelovi_w3c.append(veza_w3c(
                w3c_vrste["page"] - 1, i18n.t("prethodna", lang)))
        dijelovi_w3c.append(
            f'{i18n.t("stranica_od", lang)} {w3c_vrste["page"]}/'
            f'{w3c_vrste["pages"]} ({i18n.t("ukupno_redova", lang)} '
            f'{w3c_vrste["total"]})')
        if w3c_vrste["page"] < w3c_vrste["pages"]:
            dijelovi_w3c.append(veza_w3c(
                w3c_vrste["page"] + 1, i18n.t("sljedeca", lang)))
        stranicenje_w3c = ('<p class="stranicenje">'
                           + " · ".join(dijelovi_w3c) + "</p>")
    else:
        stranicenje_w3c = (f'<p class="meta">'
                           f'{i18n.t("ukupno_redova", lang)}: '
                           f'{w3c_vrste["total"]}</p>')
    return f"""<h1>{i18n.t("nav_sifrarnici", lang)}</h1>
<h2>{i18n.t("kategorije", lang)}</h2>
{_tablica([i18n.t("kod", lang), "hr", "en", "uk", i18n.t("redoslijed", lang),
           i18n.t("aktivan", lang)], redovi_kat)}
<form method="post" action="/upravljanje/kategorija">
<label>{i18n.t("kod", lang)} <input name="kod" required></label>
<label>hr <input name="name_hr" required></label>
<label>en <input name="name_en"></label>
<label>uk <input name="name_uk"></label>
<label>{i18n.t("redoslijed", lang)} <input name="sort_order" type="number" value="0"></label>
<button type="submit">{i18n.t("spremi", lang)}</button></form>
<h2>{i18n.t("cloud_sustavi", lang)}</h2>
{_tablica([i18n.t("kod", lang), "hr", "en",
           i18n.t("opis", lang) + " hr", i18n.t("opis", lang) + " en",
           i18n.t("redoslijed", lang), i18n.t("aktivan", lang),
           i18n.t("karta_domena_broj", lang)], redovi_cloud)}
<form method="post" action="/upravljanje/cloud-sustav">
<label>{i18n.t("kod", lang)} <input name="kod" required></label>
<label>hr <input name="name_hr" required></label>
<label>en <input name="name_en"></label>
<label>{i18n.t("opis", lang)} hr <input name="description_hr"></label>
<label>{i18n.t("opis", lang)} en <input name="description_en"></label>
<label>{i18n.t("redoslijed", lang)} <input name="sort_order" type="number" value="0"></label>
<label>{i18n.t("aktivan", lang)} <input name="is_active" type="checkbox" value="1" checked></label>
<button type="submit">{i18n.t("spremi", lang)}</button></form>
<h2>{i18n.t("tehnologije_sifrarnik", lang)}</h2>
{_tablica([i18n.t("kod", lang), i18n.t("naziv", lang),
           i18n.t("teh_kategorija", lang) + " hr",
           i18n.t("teh_kategorija", lang) + " en", "web",
           i18n.t("aktivan", lang), i18n.t("karta_domena_broj", lang)],
          redovi_teh)}
<form method="post" action="/upravljanje/tehnologija">
<label>{i18n.t("kod", lang)} <input name="kod" required></label>
<label>{i18n.t("naziv", lang)} <input name="name" required></label>
<label>{i18n.t("teh_kategorija", lang)} hr <input name="category_hr"></label>
<label>{i18n.t("teh_kategorija", lang)} en <input name="category_en"></label>
<label>web <input name="website"></label>
<label>{i18n.t("aktivan", lang)} <input name="is_active" type="checkbox" value="1" checked></label>
<button type="submit">{i18n.t("spremi", lang)}</button></form>
<h2>{i18n.t("tipovi_dokumenata", lang)}</h2>
<p>{i18n.t("tipovi_dokumenata_opis", lang)}</p>
<form method="get" action="/sifrarnici" role="search">
<label>{i18n.t("pretraga", lang)} <input name="q" value="{e(par.get("q", ""))}"></label>
<label>{i18n.t("status_podrske", lang)} <select name="podrska">
<option value="">{i18n.t("sve_podrske", lang)}</option>{opcije_podrske}</select></label>
<button type="submit">{i18n.t("trazi", lang)}</button></form>
{_tablica([i18n.t("mime_tip", lang), i18n.t("ekstenzije", lang),
           i18n.t("naziv", lang), i18n.t("teh_kategorija", lang),
           i18n.t("obradjivac", lang), i18n.t("status_podrske", lang),
           i18n.t("dokumenata_broj", lang),
           i18n.t("zadnji_vidjen", lang), i18n.t("aktivan", lang)],
          redovi_tip)}
{stranicenje_tip}
<form method="post" action="/upravljanje/tip-dokumenta">
<label>{i18n.t("mime_tip", lang)} <input name="mime_type" required placeholder="application/pdf"></label>
<label>{i18n.t("ekstenzije", lang)} <input name="extensions"></label>
<label>hr <input name="name_hr"></label>
<label>en <input name="name_en"></label>
<label>{i18n.t("teh_kategorija", lang)} <select name="category">{opcije_kategorije}</select></label>
<label>{i18n.t("obradjivac", lang)} <input name="processor"></label>
<label>{i18n.t("status_podrske", lang)} <select name="support_status">{opcije_podrske}</select></label>
<label>{i18n.t("opis", lang)} hr <input name="description_hr"></label>
<label>{i18n.t("opis", lang)} en <input name="description_en"></label>
<label>{i18n.t("redoslijed", lang)} <input name="sort_order" type="number" value="0"></label>
<label>{i18n.t("aktivan", lang)} <input name="is_active" type="checkbox" value="1" checked></label>
<button type="submit">{i18n.t("spremi", lang)}</button></form>

<h2>{i18n.t("w3c_sifrarnik", lang)}</h2>
<p>{i18n.t("w3c_sifrarnik_opis", lang)}</p>
<form method="get" action="/sifrarnici" role="search">
<label>{i18n.t("trazi", lang)} <input name="q_w3c" value="{e(par.get("q_w3c", ""))}"></label>
<label>{i18n.t("vrsta", lang)} <select name="vrsta_w3c">
<option value="">{i18n.t("sve", lang)}</option>{opcije_vrste_w3c}</select></label>
<label>{i18n.t("tip", lang)} <select name="tip_w3c">
<option value="">{i18n.t("sve", lang)}</option>{opcije_tipa_w3c}</select></label>
<label>{i18n.t("w3c_status_opisa", lang)} <select name="opis_w3c">
<option value="">{i18n.t("svi_statusi_opisa", lang)}</option>{opcije_opisa}</select></label>
<button type="submit">{i18n.t("trazi", lang)}</button></form>
{_tablica([i18n.t("vrsta", lang) + " · " + i18n.t("tip", lang),
           i18n.t("w3c_vrsta_greske", lang),
           i18n.t("w3c_kada_se_dogadja", lang),
           i18n.t("w3c_rjesenje", lang),
           i18n.t("w3c_status_opisa", lang),
           i18n.t("w3c_gresaka_broj", lang),
           i18n.t("zadnji_vidjen", lang), i18n.t("aktivan", lang)],
          redovi_w3c)}
{stranicenje_w3c}
<form method="post" action="/upravljanje/w3c-vrsta-greske">
<label>{i18n.t("kod", lang)} <input name="kod" required></label>
<label>{i18n.t("naziv", lang)} hr <input name="name_hr"></label>
<label>{i18n.t("naziv", lang)} en <input name="name_en"></label>
<label>{i18n.t("w3c_kada_se_dogadja", lang)} hr <input name="description_hr"></label>
<label>{i18n.t("w3c_kada_se_dogadja", lang)} en <input name="description_en"></label>
<label>{i18n.t("w3c_rjesenje", lang)} hr <input name="solution_hr"></label>
<label>{i18n.t("w3c_rjesenje", lang)} en <input name="solution_en"></label>
<label>{i18n.t("w3c_status_opisa", lang)} <select name="description_status">{opcije_opisa}</select></label>
<label>{i18n.t("redoslijed", lang)} <input name="sort_order" type="number" value="0"></label>
<label>{i18n.t("aktivan", lang)} <input name="is_active" type="checkbox" value="1" checked></label>
<button type="submit">{i18n.t("spremi", lang)}</button></form>
{"".join(_odjeljak_sifrarnika_analize(
    par, lang, tablica, naslov, analize_sifrarnici[tablica])
    for tablica, naslov in _SIFRARNICI_ANALIZA_UI)}
<h2>{i18n.t("strucnjaci", lang)}</h2>
{_tablica(["slug", i18n.t("naziv", lang), i18n.t("podrucje", lang), "admin",
           i18n.t("aktivan", lang)], redovi_str)}
<form method="post" action="/upravljanje/strucnjak">
<label>slug <input name="slug" required></label>
<label>{i18n.t("naziv", lang)} <input name="full_name" required></label>
<label>{i18n.t("podrucje", lang)} <input name="area"></label>
<button type="submit">{i18n.t("spremi", lang)}</button></form>"""


def ekran_operateri(par, lang, pobiranje_id=None):
    """Program Operateri (ADR 0080): uloge s ovlastima i operateri;
    samo voditelj projekta (provjera u app.py)."""
    with _spoji() as conn:
        uloge = api.list_operator_roles(conn, per_page=100)["items"]
        operateri = api.list_operators(
            conn, search=par.get("q", ""),
            role_code=par.get("uloga", ""),
            page=int(par.get("page", 1) or 1), per_page=10)
    def ovlasti_tekst(ovlasti):
        if isinstance(ovlasti, str):
            ovlasti = json.loads(ovlasti or "[]")
        return ", ".join(i18n.t(f"ovlast_{o}", lang)
                         for o in (ovlasti or []))
    redovi_uloga = [
        f'<tr><td>{e(u["code"])}</td>'
        f'<td>{e(u["name_hr"] if lang == "hr" else u["name_en"] or u["name_hr"])}</td>'
        f'<td>{e((u["description_hr"] if lang == "hr" else u["description_en"]) or "")}</td>'
        f'<td>{e(ovlasti_tekst(u["permissions"]))}</td>'
        f'<td>{u["operatera"]}</td>'
        f'<td>{"✓" if u["is_active"] else "—"}</td></tr>'
        for u in uloge]
    redovi_op = [
        f'<tr><td>{e(o["slug"])}</td><td>{e(o["full_name"])}</td>'
        f'<td>{e(o["title"] or "")}</td><td>{e(o["area"] or "")}</td>'
        f'<td>{e((o["role_name_hr"] if lang == "hr" else o["role_name_en"]) or o["role_code"] or "")}</td>'
        f'<td>{e(o["email"] or "")}</td><td>{e(o["ldap_uid"] or "")}</td>'
        f'<td>{o["tvrdnji"]}</td>'
        f'<td>{"✓" if o["is_active"] else "—"}</td></tr>'
        for o in operateri["items"]]
    opcije_uloga = "".join(
        f'<option value="{e(u["code"])}"'
        f'{" selected" if par.get("uloga") == u["code"] else ""}>'
        f'{e(u["name_hr"] if lang == "hr" else u["name_en"] or u["name_hr"])}</option>'
        for u in uloge if u["is_active"])
    kvacice_ovlasti = "".join(
        f'<label><input type="checkbox" name="ovlast_{o}" value="1"> '
        f'{i18n.t(f"ovlast_{o}", lang)}</label>'
        for o in api.OVLASTI)
    return f"""<h1>{i18n.t("nav_operateri", lang)}</h1>
<p>{i18n.t("operateri_opis", lang)}</p>
<h2>{i18n.t("uloge_operatera", lang)}</h2>
{_tablica([i18n.t("kod", lang), i18n.t("naziv", lang),
           i18n.t("opis", lang), i18n.t("ovlasti", lang),
           i18n.t("operatera_broj", lang), i18n.t("aktivan", lang)],
          redovi_uloga)}
<form method="post" action="/upravljanje/uloga-operatera">
<h3>{i18n.t("nova_uloga", lang)}</h3>
<label>{i18n.t("kod", lang)} <input name="kod" required></label>
<label>hr <input name="name_hr" required></label>
<label>en <input name="name_en"></label>
<label>{i18n.t("opis", lang)} hr <input name="description_hr"></label>
<label>{i18n.t("opis", lang)} en <input name="description_en"></label>
<fieldset><legend>{i18n.t("ovlasti", lang)}</legend>{kvacice_ovlasti}</fieldset>
<label>{i18n.t("redoslijed", lang)} <input name="sort_order" type="number" value="0"></label>
<label>{i18n.t("aktivan", lang)} <input name="is_active" type="checkbox" value="1" checked></label>
<button type="submit">{i18n.t("spremi", lang)}</button></form>
<h2>{i18n.t("nav_operateri", lang)}</h2>
<form method="get" action="/operateri" role="search">
<label>{i18n.t("pretraga", lang)} <input name="q" value="{e(par.get("q", ""))}"></label>
<label>{i18n.t("uloga", lang)} <select name="uloga">
<option value="">{i18n.t("sve_uloge", lang)}</option>{opcije_uloga}</select></label>
<button type="submit">{i18n.t("trazi", lang)}</button></form>
{_tablica(["slug", i18n.t("naziv", lang), i18n.t("titula", lang),
           i18n.t("podrucje", lang), i18n.t("uloga", lang),
           i18n.t("e_posta", lang), i18n.t("ldap_korisnik", lang),
           i18n.t("tvrdnji_broj", lang), i18n.t("aktivan", lang)],
          redovi_op)}
{_stranicenje(par, operateri, "/operateri", lang)}
<form method="post" action="/upravljanje/operator">
<h3>{i18n.t("novi_operator", lang)}</h3>
<label>slug <input name="slug" required></label>
<label>{i18n.t("naziv", lang)} <input name="full_name" required></label>
<label>{i18n.t("titula", lang)} <input name="title"></label>
<label>{i18n.t("podrucje", lang)} <input name="area"></label>
<label>{i18n.t("e_posta", lang)} <input name="email" type="email"></label>
<label>{i18n.t("ldap_korisnik", lang)} <input name="ldap_uid"></label>
<label>{i18n.t("uloga", lang)} <select name="role_code" required>
{opcije_uloga}</select></label>
<label>{i18n.t("aktivan", lang)} <input name="is_active" type="checkbox" value="1" checked></label>
<button type="submit">{i18n.t("spremi", lang)}</button></form>"""


def _nagrada_detalj(kod, red, lang):
    """Sirovi izmjereni rezultat uz ocjenu kriterija."""
    if kod == "tls_postkvantna":
        grupe = red.get("pq_groups") or []
        if isinstance(grupe, str):
            grupe = [g.strip() for g in grupe.split(",") if g.strip()]
        return " · ".join(str(x) for x in (
            ", ".join(grupe) or "—", red.get("pq_tls_version") or "",
            red.get("pq_cipher") or "") if x)
    if kod == "dostupnost_brzina":
        vrijeme = red.get("response_time_ms")
        return (f"{red.get('status_code') or ''} · "
                f"{float(vrijeme):.0f} ms" if vrijeme is not None
                else str(red.get("status_code") or ""))
    if kod == "lighthouse_performanse":
        return str(red.get("lh_performance") or "")
    if kod == "pristupacnost":
        return str(red.get("lh_accessibility") or "")
    if kod == "najbolje_prakse_seo":
        return (f"{red.get('lh_best_practices') or ''} / "
                f"{red.get('lh_seo') or ''}")
    if kod == "w3c":
        greske = (red.get("w3c_html_errors") or 0) + \
            (red.get("w3c_css_errors") or 0)
        upozorenja = (red.get("w3c_html_warnings") or 0) + \
            (red.get("w3c_css_warnings") or 0)
        return (f"{greske} {i18n.t('w3c_greske', lang)} · "
                f"{upozorenja} {i18n.t('w3c_upozorenja', lang)}")
    if kod == "lokacija":
        return " · ".join(str(x) for x in (
            red.get("city_name") or "", red.get("country_name") or
            red.get("country_code") or "") if x)
    if kod == "tehnologije":
        return (f"{red.get('tehnologija_broj') or 0} · "
                f"{red.get('tehnologija_kategorija') or 0} kat.")
    return ""


def ekran_praprod_domena(par, lang, pobiranje_id=None, voditelj=False):
    """Program PRAPROD domena (ADR 0094): top 10 odabranog pobiranja
    po tehničkim kriterijima; težine uređuje voditelj, poredak vide
    svi prijavljeni operateri. Samo sustav, ne javno."""
    with _spoji() as conn:
        kriteriji = api_nagrada.kriteriji(conn)
        kandidati = api_nagrada.kandidati(conn, pobiranje_id) \
            if pobiranje_id else []
    aktivni = [k for k in kriteriji if k["is_active"]]
    top, izostavljeno, ukupno = api_nagrada.poredak(
        kandidati, kriteriji, granica=10)
    # Broj ocijenjenih (potpunih) kandidata, ne samo prikazanih 10.
    u_poretku = ukupno - izostavljeno
    zaglavlja = [i18n.t("praprod_domena_mjesto", lang),
                 i18n.t("domena", lang),
                 i18n.t("praprod_domena_ukupno", lang)] + [
        (k["name_hr"] if lang == "hr" else k["name_en"] or k["name_hr"])
        + f' ({k["weight"]:g})' for k in aktivni]
    redovi = []
    for mjesto, red in enumerate(top, 1):
        celije = "".join(
            f'<td class="broj">{red["ocjene"][k["code"]]:.1f}'
            f'<br><span class="meta">'
            f'{e(_nagrada_detalj(k["code"], red, lang))}</span></td>'
            for k in aktivni)
        # Oznaka postkvantne spremnosti uz domenu i ograda ukupne
        # ocjene (ADR 0096), da poredak ne izgleda proturječno
        # stranici Postkvantna spremnost.
        stanje = red.get("pq_stanje")
        oznaka = (f'<br><span class="meta">'
                  f'{e(i18n.t("praprod_domena_pq_" + stanje, lang))}'
                  f'</span>' if stanje else "")
        ograda = ""
        if red.get("ograda") is not None and \
                red.get("ukupno_bez_ograde", 0) > red["ukupno"]:
            ograda = (f'<br><span class="meta">'
                      f'{e(i18n.t("praprod_domena_ograda", lang).format(ograda=red["ograda"], bez=red["ukupno_bez_ograde"]))}'
                      f'</span>')
        redovi.append(
            f'<tr><td class="broj">{mjesto}</td>'
            f'<td><a href="/podaci/domena/{red["crawling_domain_id"]}">'
            f'{e(red["host"])}</a>{oznaka}</td>'
            f'<td class="broj"><strong>{red["ukupno"]:.2f}</strong>'
            f'{ograda}</td>'
            f'{celije}</tr>')
    tablica = _tablica(zaglavlja, redovi) if redovi else \
        f'<p>{i18n.t("praprod_domena_nema", lang)}</p>'
    sazetak = i18n.t("praprod_domena_izostavljeno", lang).format(
        ukupno=ukupno, poredak=u_poretku, izostavljeno=izostavljeno)
    # Kriteriji i težine: voditelj uređuje, ostali samo vide.
    redovi_kriterija = []
    for k in kriteriji:
        naziv = k["name_hr"] if lang == "hr" else \
            k["name_en"] or k["name_hr"]
        opis = (k["description_hr"] if lang == "hr"
                else k["description_en"]) or ""
        if voditelj:
            tezina = (f'<input name="tezina_{k["code"]}" type="number" '
                      f'step="0.5" min="0" max="1000" '
                      f'value="{k["weight"]:g}">')
            aktivan = (f'<input name="aktivan_{k["code"]}" '
                       f'type="checkbox" value="1"'
                       f'{" checked" if k["is_active"] else ""}>')
            redoslijed = (f'<input name="redoslijed_{k["code"]}" '
                          f'type="number" value="{k["sort_order"]}">')
        else:
            tezina = f'{k["weight"]:g}'
            aktivan = "✓" if k["is_active"] else "—"
            redoslijed = str(k["sort_order"])
        redovi_kriterija.append(
            f'<tr><td>{e(naziv)}<br><span class="meta">{e(opis)}</span></td>'
            f'<td class="broj">{tezina}</td><td>{aktivan}</td>'
            f'<td class="broj">{redoslijed}</td></tr>')
    tablica_kriterija = _tablica(
        [i18n.t("naziv", lang), i18n.t("praprod_domena_tezina", lang),
         i18n.t("aktivan", lang), i18n.t("redoslijed", lang)],
        redovi_kriterija)
    lokacija = next((k for k in kriteriji if k["code"] == "lokacija"),
                    {})
    config = lokacija.get("config") or {}
    if isinstance(config, str):
        config = json.loads(config or "{}")
    if voditelj:
        postavke = f"""<form method="post"
 action="/upravljanje/praprod-domena-kriteriji">
{tablica_kriterija}
<p><label>{i18n.t("praprod_domena_lokacija_bodovi", lang)}
<input name="lokacija_hrvatska" type="number" min="0" max="100"
 value="{config.get('hrvatska', 100)}">
<input name="lokacija_europa" type="number" min="0" max="100"
 value="{config.get('europa', 60)}">
<input name="lokacija_svijet" type="number" min="0" max="100"
 value="{config.get('svijet', 25)}"></label></p>
<button type="submit">{i18n.t("praprod_domena_spremi", lang)}</button>
</form>"""
    else:
        postavke = (f"{tablica_kriterija}"
                    f'<p class="meta">'
                    f'{i18n.t("praprod_domena_samo_voditelj", lang)}</p>')
    return f"""<h1>{i18n.t("nav_praprod_domena", lang)}</h1>
<p>{i18n.t("praprod_domena_opis", lang)}</p>
<p class="meta">{i18n.t("praprod_domena_metodologija", lang)}</p>
<p>{e(sazetak)}</p>
{tablica}
<h2>{i18n.t("praprod_domena_kriteriji", lang)}</h2>
{postavke}"""


EKRANI = {
    "/operateri": ekran_operateri,
    "/domene": ekran_domene,
    "/red": ekran_red,
    "/stranice": ekran_stranice,
    "/dokumenti": ekran_dokumenti,
    "/rag": ekran_rag,
    "/posluzitelj": ekran_posluzitelj,
    "/sifrarnici": ekran_sifrarnici,
}


def obradi_akciju(akcija, podaci, actor):
    """POST akcije upravljanja; vraca putanju za preusmjeravanje."""
    def v(ime, zadano=""):
        return podaci.get(ime, [zadano])[0]

    def vrste_iz_obrasca():
        return {kljuc: v(f"vrsta_{kljuc}") == "1"
                for kljuc in api.VRSTE_POSLOVA}

    def domene_iz_obrasca():
        parovi = api.parsiraj_domene(v("domene"))
        datoteka = podaci.get("_datoteka")
        if datoteka:
            parovi += api.parsiraj_domene(datoteka[1], datoteka[0])
        return parovi

    if akcija == "posluzitelj-izmjeri":
        izmjeri_posluzitelj_sada(actor)
        return "/posluzitelj"

    with _spoji() as conn:
        if akcija == "val-novi":
            rez = api.create_wave(
                conn, v("naziv"), int(v("razine", "1") or 1),
                v("opis") or None, actor=actor, vrste=vrste_iz_obrasca(),
                snimke_opseg=v("snimke_opseg"),
                lighthouse_opseg=v("lighthouse_opseg"),
                w3c_opseg=v("w3c_opseg"),
                preglednik_opseg=v("preglednik_opseg"),
                domene=domene_iz_obrasca(),
                niti=v("niti", "10"),
                zadnja_razina_samo_poddomene=(
                    v("zadnja_razina_samo_poddomene") == "1"))
            return f"/podaci/pobiranje/{rez['id']}"
        if akcija == "val-vrste":
            api.set_job_types(conn, int(v("id")), vrste_iz_obrasca(),
                              snimke_opseg=v("snimke_opseg"),
                              lighthouse_opseg=v("lighthouse_opseg"),
                              w3c_opseg=v("w3c_opseg"),
                preglednik_opseg=v("preglednik_opseg"), actor=actor,
                zadnja_razina_samo_poddomene=(
                    v("zadnja_razina_samo_poddomene") == "1"))
            return f"/podaci/pobiranje/{int(v('id'))}"
        if akcija == "val-uredi":
            api.uredi_wave(conn, int(v("id")), v("naziv"),
                           int(v("razine", "1") or 1), v("opis") or None,
                           vrste_iz_obrasca(),
                           snimke_opseg=v("snimke_opseg"),
                           lighthouse_opseg=v("lighthouse_opseg"),
                           w3c_opseg=v("w3c_opseg"),
                preglednik_opseg=v("preglednik_opseg"), actor=actor,
                           niti=v("niti", "10"),
                           zadnja_razina_samo_poddomene=(
                               v("zadnja_razina_samo_poddomene") == "1"))
            return f"/podaci/pobiranje/{int(v('id'))}"
        if akcija == "preglednik-nalaz":
            rez = api.potvrdi_nalaz_preglednika(
                conn, int(v("id")), v("odluka"), actor=actor)
            return f"/podaci/domena/{int(v('domena_id'))}"
        if akcija == "val-novi-nacrt":
            rez = api.kopiraj_wave(conn, int(v("id")), actor=actor)
            return f"/podaci/pobiranje/{rez['id']}/uredi"
        if akcija == "val-domena-brisi":
            api.obrisi_domenu_iz_nacrta(conn, int(v("id")),
                                        int(v("posao_id")), actor=actor)
            return f"/podaci/pobiranje/{int(v('id'))}/uredi"
        if akcija == "val-status":
            api.set_wave_status(conn, int(v("id")), v("status"), actor=actor)
            povratak = v("povratak", "/podaci")
            if povratak != "/podaci" and not re.fullmatch(
                    r"/podaci/pobiranje/\d+", povratak):
                povratak = "/podaci"
            return povratak
        if akcija == "val-brisi":
            # asinkrono (ADR 0035): zaslon stanja sa spinnerom umjesto
            # dugog zahtjeva koji proxy prekida s 504
            pokreni_brisanje(int(v("id")), v("potvrda"), actor)
            return f"/podaci/brisanje/{int(v('id'))}"
        if akcija == "val-uvoz":
            parovi = domene_iz_obrasca()
            kategorija = v("kategorija", "nepoznata")
            parovi = [(d, k if k != "nepoznata" else kategorija)
                      for d, k in parovi]
            api.import_domains_parovi(conn, int(v("id")), parovi,
                                      source="uvoz", actor=actor)
            return f"/podaci/pobiranje/{int(v('id'))}"
        if akcija == "posao-status":
            api.set_job_status(conn, int(v("id")), v("status"), actor=actor)
            return "/red"
        if akcija == "posao-prioritet":
            api.set_job_priority(conn, int(v("id")),
                                 int(v("prioritet", "0") or 0), actor=actor)
            return "/red"
        if akcija == "kategorija":
            api.upsert_category(conn, v("kod"), v("name_hr"), v("name_en"),
                                v("name_uk"),
                                sort_order=int(v("sort_order", "0") or 0),
                                actor=actor)
            return "/sifrarnici"
        if akcija == "cloud-sustav":
            api.upsert_cloud_system(
                conn, v("kod"), v("name_hr"), v("name_en") or None,
                v("description_hr") or None,
                v("description_en") or None,
                sort_order=int(v("sort_order", "0") or 0),
                is_active=v("is_active") == "1", actor=actor)
            return "/sifrarnici"
        if akcija == "tehnologija":
            api.upsert_technology(
                conn, v("kod"), v("name"),
                category_hr=v("category_hr") or None,
                category_en=v("category_en") or None,
                website=v("website") or None,
                is_active=v("is_active") == "1", actor=actor)
            return "/sifrarnici"
        if akcija == "tip-dokumenta":
            api.upsert_document_type(
                conn, v("mime_type"), v("name_hr") or None,
                v("name_en") or None, extensions=v("extensions") or None,
                category=v("category", "ostalo"),
                processor=v("processor") or None,
                support_status=v("support_status", "ceka-podrsku"),
                description_hr=v("description_hr") or None,
                description_en=v("description_en") or None,
                sort_order=int(v("sort_order", "0") or 0),
                is_active=v("is_active") == "1", actor=actor)
            return "/sifrarnici"

        if akcija == "w3c-vrsta-greske":
            api.upsert_w3c_error_type(
                conn, v("kod"), v("name_hr") or None,
                v("name_en") or None,
                description_hr=v("description_hr") or None,
                description_en=v("description_en") or None,
                solution_hr=v("solution_hr") or None,
                solution_en=v("solution_en") or None,
                description_status=v("description_status", "potpun"),
                sort_order=int(v("sort_order", "0") or 0),
                is_active=v("is_active") == "1", actor=actor)
            return "/sifrarnici"
        if akcija == "sifrarnik-analize":
            api.upsert_analysis_codebook(
                conn, v("tablica"), v("kod"),
                v("name_hr") or None, v("name_en") or None,
                description_hr=v("description_hr") or None,
                description_en=v("description_en") or None,
                description_status=v("description_status", "potpun"),
                sort_order=int(v("sort_order", "0") or 0),
                is_active=v("is_active") == "1", actor=actor)
            return "/sifrarnici"
        if akcija == "strucnjak":
            api.upsert_expert(conn, v("slug"), v("full_name"), v("area"),
                              actor=actor)
            return "/sifrarnici"
        if akcija == "praprod-domena-kriteriji":
            postavke = {}
            for k in api_nagrada.kriteriji(conn):
                kod = k["code"]
                postavke[kod] = {
                    "weight": v(f"tezina_{kod}", str(k["weight"])),
                    "is_active": v(f"aktivan_{kod}") == "1",
                    "sort_order": v(f"redoslijed_{kod}",
                                    str(k["sort_order"])),
                }
            if "lokacija" in postavke:
                postavke["lokacija"]["config"] = {
                    "hrvatska": float(v("lokacija_hrvatska", "100")),
                    "europa": float(v("lokacija_europa", "60")),
                    "svijet": float(v("lokacija_svijet", "25")),
                }
            api_nagrada.spremi_kriterije(conn, postavke, actor=actor)
            return "/praprod-domena"
        if akcija == "operator":
            api.upsert_operator(
                conn, v("slug"), v("full_name"), v("role_code"),
                area=v("area") or None, title=v("title") or None,
                email=v("email") or None, ldap_uid=v("ldap_uid") or None,
                is_active=v("is_active") == "1", actor=actor)
            try:
                import uloge
            except ImportError:
                from tvrdnje import uloge
            uloge.osvjezi()
            return "/operateri"
        if akcija == "uloga-operatera":
            api.upsert_operator_role(
                conn, v("kod"), v("name_hr"), v("name_en") or None,
                v("description_hr") or None,
                v("description_en") or None,
                permissions=[o for o in api.OVLASTI
                             if v(f"ovlast_{o}") == "1"],
                sort_order=int(v("sort_order", "0") or 0),
                is_active=v("is_active") == "1", actor=actor)
            try:
                import uloge
            except ImportError:
                from tvrdnje import uloge
            uloge.osvjezi()
            return "/operateri"
    raise ValueError(f"nepoznata akcija: {akcija}")
