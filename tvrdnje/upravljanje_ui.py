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
                f'</span></td>'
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


def ekran_posluzitelj(par, lang, pobiranje_id=None):
    with _spoji() as conn:
        zadnje = api.latest_server_metric(conn) or {}
        povijest = api.list_server_metrics(conn, page=int(par.get("page", 1) or 1),
                                           per_page=50)
    def vrijednost(k):
        v = zadnje.get(k)
        return e(json.dumps(v, ensure_ascii=False)[:600] if isinstance(v, (dict, list))
                 else str(v if v is not None else ""))
    kljucevi = [k for k in zadnje if k not in ("id",)]
    kartice = "".join(
        f'<div class="kartica-stat"><div class="naziv">{e(k)}</div>'
        f'<div>{vrijednost(k)}</div></div>' for k in kljucevi[:14])
    redovi = [f'<tr><td>{e(str(m.get("measured_at", ""))[:16])}</td>'
              f'<td>{e(str(m.get("cpu_percent", "")))}</td>'
              f'<td>{round((m.get("ram_used_bytes") or 0)/2**30,1)} GiB</td>'
              f'<td>{e(str(m.get("load1", "")))}</td></tr>'
              for m in povijest["items"]]
    return f"""<h1>{i18n.t("nav_posluzitelj", lang)}</h1>
<h2>{i18n.t("posluzitelj_uzivo", lang)}</h2>
<div class="kartice">{kartice}</div>
<h2>{i18n.t("posluzitelj_povijest", lang)}</h2>
{_tablica([i18n.t("mjerenje", lang), "CPU %", "RAM", "load"], redovi)}
{_stranicenje(par, povijest, "/posluzitelj", lang)}
<script>setTimeout(function(){{location.reload();}},60000);</script>"""


def ekran_sifrarnici(par, lang, pobiranje_id=None):
    with _spoji() as conn:
        kategorije = api.list_categories(conn, search=par.get("q", ""),
                                         per_page=100)["items"]
        strucnjaci = api.list_experts(conn, per_page=100)["items"]
    redovi_kat = [
        f'<tr><td>{e(k["code"])}</td><td>{e(k["name_hr"])}</td>'
        f'<td>{e(k["name_en"] or "")}</td><td>{e(k["name_uk"] or "")}</td>'
        f'<td>{k["sort_order"]}</td><td>{"✓" if k["is_active"] else "—"}</td></tr>'
        for k in kategorije]
    redovi_str = [
        f'<tr><td>{e(s["slug"])}</td><td>{e(s["full_name"])}</td>'
        f'<td>{e(s["area"] or "")}</td><td>{"admin" if s["is_admin"] else ""}</td>'
        f'<td>{"✓" if s["is_active"] else "—"}</td></tr>' for s in strucnjaci]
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
<h2>{i18n.t("strucnjaci", lang)}</h2>
{_tablica(["slug", i18n.t("naziv", lang), i18n.t("podrucje", lang), "admin",
           i18n.t("aktivan", lang)], redovi_str)}
<form method="post" action="/upravljanje/strucnjak">
<label>slug <input name="slug" required></label>
<label>{i18n.t("naziv", lang)} <input name="full_name" required></label>
<label>{i18n.t("podrucje", lang)} <input name="area"></label>
<button type="submit">{i18n.t("spremi", lang)}</button></form>"""


EKRANI = {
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

    with _spoji() as conn:
        if akcija == "val-novi":
            rez = api.create_wave(
                conn, v("naziv"), int(v("razine", "1") or 1),
                v("opis") or None, actor=actor, vrste=vrste_iz_obrasca(),
                snimke_opseg=v("snimke_opseg"),
                lighthouse_opseg=v("lighthouse_opseg"),
                w3c_opseg=v("w3c_opseg"),
                domene=domene_iz_obrasca())
            return f"/podaci/pobiranje/{rez['id']}"
        if akcija == "val-vrste":
            api.set_job_types(conn, int(v("id")), vrste_iz_obrasca(),
                              snimke_opseg=v("snimke_opseg"),
                              lighthouse_opseg=v("lighthouse_opseg"),
                              w3c_opseg=v("w3c_opseg"), actor=actor)
            return f"/podaci/pobiranje/{int(v('id'))}"
        if akcija == "val-uredi":
            api.uredi_wave(conn, int(v("id")), v("naziv"),
                           int(v("razine", "1") or 1), v("opis") or None,
                           vrste_iz_obrasca(),
                           snimke_opseg=v("snimke_opseg"),
                           lighthouse_opseg=v("lighthouse_opseg"),
                           w3c_opseg=v("w3c_opseg"), actor=actor)
            return f"/podaci/pobiranje/{int(v('id'))}"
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
        if akcija == "strucnjak":
            api.upsert_expert(conn, v("slug"), v("full_name"), v("area"),
                              actor=actor)
            return "/sifrarnici"
    raise ValueError(f"nepoznata akcija: {akcija}")
