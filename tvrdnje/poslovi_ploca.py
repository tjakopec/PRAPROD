"""Ploča poslova na nadzornoj ploči (samo prijavljeni).

Sažetak svih poslova u redu čekanja s okvirnom procjenom vremena iz
tempa zadnjeg sata, razrada po vrsti i grafovi (inline SVG, bez
vanjskih biblioteka): preostalo po vrsti i završeno pobiranje po satu
zadnja 24 sata. Procjena nije točna: ovisi o veličini domena,
opterećenju stroja i poslovima koji tek nastaju (npr. novi chunkovi).
"""
import html
import math

try:
    import i18n
except ImportError:
    from tvrdnje import i18n

# Izmjereni tempo embeddinga 2026-12-31 (ADR 0051): bge-m3
# sentence-transformers na dvije L40 ~28.900 chunkova/min; konzervativno
# 20.000/min jer GPU dijele glavni model i Ollama. Koristi se dok
# embedded_at (migracija 008) ne skupi sat mjerenja.
EMBEDDING_TEMPO_SAT = 1200000

# Izmjereno 2026-12-31 na ffosaiju: lokalni vnu provjeri 10 naslovnica
# (HTML+CSS) za ~8 s; s upisom detalja konzervativno 120 stranica/sat
# (30 s/stranici). Minimum dok mjerenje zadnjeg sata ne skupi uzorak,
# inače 1 gotova stranica u satu daje procjenu 10 h za 10 poslova.
W3C_TEMPO_SAT_MIN = 120

# Izmjereno 2026-12-31 (ADR 0092): snimka ~3,64 s, Lighthouse ~13,85 s
# po stranici na jednom workeru. Minimum tempa dok satno mjerenje ok
# rezultata ne skupi uzorak, da 2 greške ne daju procjenu od 1 h.
TEMPO_MIN = {"snimke": 900, "lighthouse": 240}


def w3c_tempo(sat, deset_minuta):
    """Tempo W3C-a: satno mjerenje, ekstrapolacija zadnjih 10 min i
    izmjereni minimum (ADR 0041)."""
    return max(sat, deset_minuta * 6, W3C_TEMPO_SAT_MIN)


def ocr_tempo(sat, deset_minuta):
    """Tempo OCR-a iz zabilježenih pokušaja (ADR 0042).

    Bez izmišljenog minimuma: trajanje ovisi o broju stranica i vision
    fallbacku. Zadnjih 10 minuta ekstrapolira se da prvi završeni batch
    ne izgleda kao tempo od nekoliko dokumenata na sat.
    """
    return max(sat, deset_minuta * 6)


def e(x):
    return html.escape(str(x if x is not None else ""))


def procjena_sati(ceka, tempo_sat):
    """Sati do kraja uz tempo zadnjeg sata; None ako tempo nepoznat."""
    if not ceka:
        return 0.0
    if not tempo_sat:
        return None
    return ceka / tempo_sat


def oblikuj_trajanje(sati, lang):
    if sati is None:
        return i18n.t("poslovi_nepoznato", lang)
    if sati <= 0:
        return i18n.t("poslovi_gotovo", lang)
    if sati < 1:
        return f"~{max(1, round(sati * 60))} min"
    if sati < 48:
        return f"~{sati:.1f} h".replace(".", ",")
    return f"~{sati / 24:.1f} d".replace(".", ",")


def _preostalo(v):
    """Preostali posao vrste: čeka u redu + već u tijeku (ADR 0098)."""
    return v["ceka"] + v.get("radi", 0)


def sazetak(vrste):
    """Ukupno čeka i ukupna procjena (poslovi rade usporedo: najdulja vrsta)."""
    ukupno = sum(v["ceka"] for v in vrste)
    procjene = [v["procjena_sati"] for v in vrste
                if v["procjena_sati"] is not None]
    nepoznato = any(_preostalo(v) and v["procjena_sati"] is None
                    for v in vrste)
    return {"ukupno": ukupno,
            "procjena_sati": max(procjene) if procjene else None,
            "ima_nepoznato": nepoznato}


def _broj(cur, sql, parametri=()):
    cur.execute(sql, parametri)
    red = cur.fetchone()
    return int(red[0] or 0) if red else 0


def _vrste_za_status(cur, status, wave_id=None, iskljuci_id=None):
    """Brojke po vrsti za status, jedno pobiranje ili bez njega (ADR 0032)."""
    u=(status, wave_id, wave_id, iskljuci_id, iskljuci_id)
    assert status in ("active", "paused", "done")
    vrste = []
    # Čeka = samo queued, u tijeku = running, kao kod ostalih vrsta
    # (ADR 0098). Prije je čeka uključivalo i running, pa su stupci
    # Čeka i U tijeku pokazivali isti broj kad je red bio prazan, a
    # upravljač opterećenja dvostruko je brojao poslove u tijeku.
    vrste.append({
        "kljuc": "pobiranje",
        "ceka": _broj(cur, "SELECT count(*) FROM crawling_domain cd "
                           "JOIN crawling c ON c.id=cd.crawling_id "
                           "AND c.job_crawl AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                           "WHERE cd.status='queued'", (u)),
        "radi": _broj(cur, "SELECT count(*) FROM crawling_domain cd "
                           "JOIN crawling c ON c.id=cd.crawling_id "
                           "AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) WHERE cd.status='running'",
                      (u)),
        "tempo_sat": _broj(cur, "SELECT count(*) FROM crawling_domain cd "
                                "JOIN crawling c ON c.id=cd.crawling_id "
                                "AND c.job_crawl AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) WHERE cd.status='done' "
                                "AND cd.enddate > now() - interval '1 hour'",
                           (u))})
    # Red embedding_job (ADR 0093): ceka = spremno sada, radi =
    # running, greske = odgodjeno ponavljanje + zavrsne greske.
    # Prije se brojalo skeniranjem text_chunk spajanjem stranica i
    # dokumenata, a radi je uvijek bilo 0 iako su workeri radili.
    zajednicki_emb = ("FROM embedding_job j "
                      "JOIN crawling c ON c.id=j.crawling_id "
                      "AND c.job_embedding AND c.status=%s "
                      "AND (%s::int IS NULL OR c.id=%s) "
                      "AND (%s::int IS NULL OR c.id<>%s) ")
    ceka_emb = _broj(cur, "SELECT count(*) " + zajednicki_emb +
                     "WHERE j.status='queued' "
                     "AND j.next_attempt_at <= now()", (u))
    radi_emb = _broj(cur, "SELECT count(*) " + zajednicki_emb +
                     "WHERE j.status='running'", (u))
    greske_emb = _broj(cur, "SELECT count(*) " + zajednicki_emb +
                       "WHERE j.status='failed' OR "
                       "(j.status='queued' AND j.attempts > 0 AND "
                       "j.next_attempt_at > now())", (u))
    tempo_emb = 0
    try:
        tempo_emb = _broj(cur, "SELECT count(*) FROM text_chunk tc "
                               "LEFT JOIN page p ON p.id=tc.page_id "
                               "LEFT JOIN document_text dt "
                               "ON dt.id=tc.document_text_id "
                               "LEFT JOIN page_resource pr "
                               "ON pr.id=dt.page_resource_id "
                               "WHERE tc.embedded_at > now() - interval '1 hour' "
                               "AND (p.crawling_domain_id IN (SELECT cd.id "
                               "FROM crawling_domain cd JOIN crawling c "
                               "ON c.id=cd.crawling_id AND c.job_embedding AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s)) "
                               "OR pr.crawling_domain_id IN (SELECT cd.id "
                               "FROM crawling_domain cd JOIN crawling c "
                               "ON c.id=cd.crawling_id AND c.job_embedding AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s)))",
                          (u+u))
    except Exception:
        cur.connection.rollback()
    vrste.append({"kljuc": "embedding", "ceka": ceka_emb,
                  "radi": radi_emb, "greske": greske_emb,
                  "tempo_sat": tempo_emb or (EMBEDDING_TEMPO_SAT
                                             if status == "active" else 0)})
    for kljuc, stupac, tablica, uvjet in (
            ("ocr", "job_ocr", None, None),
            ("snimke", "job_screenshots", "praprod_snimka", "screenshot_scope"),
            ("lighthouse", "job_lighthouse", "praprod_lighthouse",
             "lighthouse_scope")):
        if kljuc == "ocr":
            # Isti uvjet kao kandidati workera (ADR 0042/0048):
            # dokumenti i slike veće od 20 kB bez gotovog teksta duljeg
            # od praga, nepokušani ili greška starija od 24 sata.
            # Prije je ploča brojila samo dokumente, pa je pokazivala 0
            # dok su slike i svježe greške držale pobiranje aktivnim.
            # Svježe greške (ponavljanje za 24 sata) prikazuju se
            # zasebno, ne kao čekanje.
            uvjet_vrste = ("(pr.is_document OR (pr.mime_type LIKE "
                           "'image/%%' AND "
                           "coalesce(pr.file_size_bytes,0) > 20000))")
            ceka = _broj(cur, "SELECT count(*) FROM page_resource pr "
                              "JOIN crawling_domain cd "
                              "ON cd.id=pr.crawling_domain_id "
                              "JOIN crawling c ON c.id=cd.crawling_id "
                              "AND c.job_ocr AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                              f"WHERE {uvjet_vrste} AND NOT EXISTS "
                              "(SELECT 1 FROM document_text dt WHERE "
                              "dt.page_resource_id=pr.id AND dt.status='done' "
                              "AND coalesce(dt.char_count,0) > 20) "
                              "AND (pr.ocr_checked_at IS NULL OR "
                              "(pr.ocr_status IN ('ne-moze-renderirati',"
                              "'nema-datoteke','greska') AND "
                              "pr.ocr_checked_at < "
                              "now() - interval '24 hours'))",
                         (u))
            greske = _broj(cur, "SELECT count(*) FROM page_resource pr "
                                "JOIN crawling_domain cd "
                                "ON cd.id=pr.crawling_domain_id "
                                "JOIN crawling c ON c.id=cd.crawling_id "
                                "AND c.job_ocr AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                                f"WHERE {uvjet_vrste} AND NOT EXISTS "
                                "(SELECT 1 FROM document_text dt WHERE "
                                "dt.page_resource_id=pr.id AND dt.status='done' "
                                "AND coalesce(dt.char_count,0) > 20) "
                                "AND pr.ocr_status IN "
                                "('ne-moze-renderirati','nema-datoteke',"
                                "'greska') AND pr.ocr_checked_at >= "
                                "now() - interval '24 hours'",
                           (u))
            # Tempo iz pokušaja, ne created_at: OCR često ažurira
            # postojeći document_text pa created_at ostane star.
            tempo = ocr_tempo(
                _broj(cur, "SELECT count(*) FROM page_resource pr "
                           "JOIN crawling_domain cd "
                           "ON cd.id=pr.crawling_domain_id "
                           "JOIN crawling c ON c.id=cd.crawling_id "
                           "AND c.job_ocr AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                           f"WHERE {uvjet_vrste} AND pr.ocr_checked_at > "
                           "now() - interval '1 hour'",
                      (u)),
                _broj(cur, "SELECT count(*) FROM page_resource pr "
                           "JOIN crawling_domain cd "
                           "ON cd.id=pr.crawling_domain_id "
                           "JOIN crawling c ON c.id=cd.crawling_id "
                           "AND c.job_ocr AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                           f"WHERE {uvjet_vrste} AND pr.ocr_checked_at > "
                           "now() - interval '10 minutes'",
                      (u)))
        else:
            # Red page_job (ADR 0092): ceka = spremno sada, radi =
            # running, greske = odgođeno ponavljanje (zasebno, kao OCR);
            # završne greške (failed) ne vise u redu.
            zajednicki = ("FROM page_job j "
                          "JOIN page p ON p.id=j.page_id "
                          "JOIN crawling_domain cd "
                          "ON cd.id=p.crawling_domain_id "
                          "JOIN crawling c ON c.id=cd.crawling_id "
                          f"AND c.{stupac} AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                          f"WHERE j.kind='{kljuc}' "
                          "AND p.status_code=200 AND p.robots_allowed "
                          f"AND (c.{uvjet}='sve' OR p.level=1) ")
            ceka = _broj(cur, "SELECT count(*) " + zajednicki +
                         "AND j.status='queued' "
                         "AND j.next_attempt_at <= now()", (u))
            radi = _broj(cur, "SELECT count(*) " + zajednicki +
                         "AND j.status='running'", (u))
            greske = _broj(cur, "SELECT count(*) " + zajednicki +
                           "AND j.status='queued' AND j.attempts > 0 "
                           "AND j.next_attempt_at > now()", (u))
            tempo = max(_broj(
                cur, f"SELECT count(*) FROM {tablica} s "
                     "JOIN page p ON p.id=s.page_id "
                     "JOIN crawling_domain cd "
                     "ON cd.id=p.crawling_domain_id "
                     "JOIN crawling c ON c.id=cd.crawling_id "
                     f"AND c.{stupac} AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                     "WHERE s.status='ok' "
                     "AND s.ts > now() - interval '1 hour'", (u)),
                TEMPO_MIN[kljuc] if ceka + radi else 0)
        vrsta = {"kljuc": kljuc, "ceka": ceka,
                 "radi": radi if kljuc != "ocr" else 0,
                 "tempo_sat": tempo}
        if kljuc in ("ocr", "snimke", "lighthouse"):
            vrsta["greske"] = greske
        vrste.append(vrsta)
    ceka_teh = _broj(cur, "SELECT count(*) FROM crawling_domain cd "
                          "JOIN crawling c ON c.id=cd.crawling_id "
                          "AND c.job_technologies AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                          "WHERE cd.status='done' AND "
                          "(cd.technologies_checked_at IS NULL OR "
                          "cd.technologies_checked_at < cd.enddate)",
                     (u))
    tempo_teh = _broj(cur, "SELECT count(*) FROM crawling_domain cd "
                           "JOIN crawling c ON c.id=cd.crawling_id "
                           "AND c.job_technologies AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                           "WHERE cd.technologies_checked_at > "
                           "now() - interval '1 hour'", (u))
    vrste.append({"kljuc": "tehnologije", "ceka": ceka_teh, "radi": 0,
                  "tempo_sat": tempo_teh})
    vrste.append({
        "kljuc": "w3c",
        "ceka": _broj(cur, "SELECT count(*) FROM page p "
                           "JOIN crawling_domain cd "
                           "ON cd.id=p.crawling_domain_id "
                           "JOIN crawling c ON c.id=cd.crawling_id "
                           "AND c.job_w3c AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                           "WHERE p.status_code=200 AND p.html_local_path IS NOT NULL "
                           "AND (c.w3c_scope='sve' OR p.level=1) "
                           "AND NOT EXISTS (SELECT 1 FROM page_w3c_result r "
                           "WHERE r.page_id=p.id)", (u)),
        "radi": 0,
        "tempo_sat": w3c_tempo(
            _broj(cur, "SELECT count(*) FROM page_w3c_result r "
                       "JOIN page p ON p.id=r.page_id "
                       "JOIN crawling_domain cd "
                       "ON cd.id=p.crawling_domain_id "
                       "JOIN crawling c ON c.id=cd.crawling_id "
                       "AND c.job_w3c AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                       "WHERE r.checked_at > now() - interval '1 hour'",
                  (u)),
            _broj(cur, "SELECT count(*) FROM page_w3c_result r "
                       "JOIN page p ON p.id=r.page_id "
                       "JOIN crawling_domain cd "
                       "ON cd.id=p.crawling_domain_id "
                       "JOIN crawling c ON c.id=cd.crawling_id "
                       "AND c.job_w3c AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                       "WHERE r.checked_at > now() - interval '10 minutes'",
                  (u)))})
    vrste.append({
        "kljuc": "postkvantna",
        "ceka": _broj(cur, "SELECT count(*) FROM crawling_domain cd "
                           "JOIN crawling c ON c.id=cd.crawling_id "
                           "AND c.job_post_quantum AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                           "WHERE NOT EXISTS (SELECT 1 FROM domain_pq_tls q "
                           "WHERE q.crawling_domain_id=cd.id)", (u)),
        "radi": 0,
        "tempo_sat": _broj(cur, "SELECT count(*) FROM domain_pq_tls q "
                                "JOIN crawling_domain cd "
                                "ON cd.id=q.crawling_domain_id "
                                "JOIN crawling c ON c.id=cd.crawling_id "
                                "AND c.job_post_quantum AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                                "WHERE q.measured_at > now() - interval '1 hour'",
                           (u))})
    # Dodatne analize (ADR 0100): završena domena bez provjere vrste.
    for kljuc, stupac, provjereno in (
            ("semantika", "job_semantics", "semantics_checked_at"),
            ("sigurnost", "job_security_privacy", "security_checked_at"),
            ("graf", "job_link_graph", "link_graph_checked_at")):
        vrste.append({
            "kljuc": kljuc,
            "ceka": _broj(cur, "SELECT count(*) FROM crawling_domain cd "
                               "JOIN crawling c ON c.id=cd.crawling_id "
                               f"AND c.{stupac} AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                               "WHERE cd.status='done' AND "
                               f"(cd.{provjereno} IS NULL OR "
                               f"cd.{provjereno} < cd.enddate)", (u)),
            "radi": 0,
            "tempo_sat": _broj(
                cur, "SELECT count(*) FROM crawling_domain cd "
                     "JOIN crawling c ON c.id=cd.crawling_id "
                     f"AND c.{stupac} AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                     f"WHERE cd.{provjereno} > "
                     "now() - interval '1 hour'", (u))})
    for v in vrste:
        # Procjena i tempo gledaju preostali posao (čeka + u tijeku):
        # kad ništa ne čeka, ali poslovi još rade, procjena ne smije
        # pasti na „gotovo“ ni tempo na 0 (ADR 0098).
        if not _preostalo(v):
            v["tempo_sat"] = 0
        v["procjena_sati"] = procjena_sati(_preostalo(v), v["tempo_sat"])
    return vrste


def podaci_iz_baze(conn, wave_id=None):
    """Glavno sva aktivna pobiranja zajedno (ADR 0075).

    Nadzorna ploča je operativni izuzetak od globalnog odabira
    pobiranja (ADR 0032): red poslova je globalan i FIFO, pa ploča
    zbraja sva aktivna pobiranja bez obzira na odabrano. Prije je
    uz odabrano završeno pobiranje pokazivala 0 iako su druga
    pobiranja radila. Pauzirano i gotovo ostaju u hide panelima.
    wave_id se prima radi sučelja, ali ne sužava prikaz.
    """
    with conn.cursor() as cur:
        vrste = _vrste_za_status(cur, "active")
        dodatno = {"pauzirano": _vrste_za_status(cur, "paused"),
                   "gotovo": _vrste_za_status(cur, "done")}
        cur.execute(
            "SELECT date_trunc('hour', cd.enddate) AS sat, count(*) "
            "FROM crawling_domain cd JOIN crawling c "
            "ON c.id=cd.crawling_id AND c.status='active' "
            "WHERE cd.status='done' AND cd.enddate > "
            "now() - interval '24 hours' GROUP BY sat ORDER BY sat")
        po_satu = [(str(r[0])[11:16], int(r[1])) for r in cur.fetchall()]
    return vrste, po_satu, dodatno


def _graf_preostalo(vrste, lang):
    """Stupci preostalog po vrsti, logaritamska širina (embedding je velik)."""
    najveci = max([_preostalo(v) for v in vrste] + [1])
    redovi = []
    for v in vrste:
        sirina = (math.log10(_preostalo(v) + 1) / math.log10(najveci + 1) * 100
                  if _preostalo(v) else 0)
        redovi.append(
            f'<div style="display:flex;align-items:center;gap:.6rem;margin:.25rem 0">'
            f'<span style="width:9rem">{e(i18n.t("poslovi_" + v["kljuc"], lang))}</span>'
            f'<span style="flex:1;background:#eee;height:1.1rem">'
            f'<span style="display:block;height:100%;width:{sirina:.1f}%;'
            f'background:#b00020"></span></span>'
            f'<strong style="width:7rem;text-align:right">{_preostalo(v):,}</strong></div>'
            .replace(",", "."))
    return "".join(redovi)


def _graf_po_satu(po_satu, lang):
    if not po_satu:
        return f'<p class="meta">{e(i18n.t("poslovi_nema_podataka", lang))}</p>'
    najveci = max(n for _, n in po_satu) or 1
    stupci = "".join(
        f'<div title="{e(sat)}: {n}" style="flex:1;display:flex;'
        f'flex-direction:column;justify-content:flex-end;height:6rem">'
        f'<div style="background:#2050a0;height:{max(2, n / najveci * 100):.0f}%"></div>'
        f'<div style="font-size:.65rem;text-align:center">{e(sat[:2])}</div></div>'
        for sat, n in po_satu)
    return f'<div style="display:flex;gap:2px;align-items:flex-end">{stupci}</div>'


def _oznaka_vrste(v, lang):
    """Naziv vrste; uz njega odgođene greške (ADR 0048/0092)."""
    oznaka = e(i18n.t("poslovi_" + v["kljuc"], lang))
    if v.get("greske"):
        oznaka += (f' <span class="meta">{e(i18n.t("poslovi_greske", lang))}'
                   f': {v["greske"]:,}</span>'.replace(",", "."))
    return oznaka


def _hide_panel(lang, naslov_kljuc, vrste):
    if not vrste:
        return ""
    ukupno = sum(_preostalo(v) for v in vrste)
    redovi = "".join(
        f'<tr><td>{_oznaka_vrste(v, lang)}</td>'
        f'<td style="text-align:right"><strong>{_preostalo(v):,}</strong></td></tr>'
        .replace(",", ".") for v in vrste)
    return (f'<details class="panel"><summary><h2>'
            f'{e(i18n.t(naslov_kljuc, lang))} ({ukupno:,})</h2></summary>'
            f'<div class="tab-omot"><table>{redovi}</table></div></details>'
            .replace(f"({ukupno:,})", "(" + f"{ukupno:,}".replace(",", ".") + ")"))


def panel(lang, vrste=None, po_satu=None, dodatno=None, wave_id=None):
    """HTML panel; bez podataka čita bazu (DATABASE_URL)."""
    if vrste is None:
        import os
        import psycopg
        with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
            vrste, po_satu, dodatno = podaci_iz_baze(conn, wave_id)
    uk = sazetak(vrste)
    napomena = (f' {e(i18n.t("poslovi_dio_nepoznat", lang))}'
                if uk["ima_nepoznato"] else "")
    redovi = "".join(
        f'<tr><td>{_oznaka_vrste(v, lang)}</td>'
        f'<td style="text-align:right"><strong>{v["ceka"]:,}</strong></td>'
        f'<td style="text-align:right">{v["radi"]}</td>'
        f'<td style="text-align:right">{v["tempo_sat"]:,}</td>'
        f'<td style="text-align:right">{e(oblikuj_trajanje(v["procjena_sati"], lang))}</td></tr>'
        .replace(",", ".") for v in vrste)
    return f"""<div class="panel" style="margin-bottom:1.4rem">
<h2>{e(i18n.t("poslovi_naslov", lang))}</h2>
<p style="font-size:1.3rem"><strong>{uk["ukupno"]:,}</strong>
{e(i18n.t("poslovi_ceka", lang))} ·
{e(i18n.t("poslovi_procjena", lang))}
<strong>{e(oblikuj_trajanje(uk["procjena_sati"], lang))}</strong>{napomena}</p>
<p class="meta">{e(i18n.t("poslovi_sva_aktivna", lang))} {e(i18n.t("poslovi_napomena", lang))}</p>
<div class="tab-omot"><table><tr>
<th>{e(i18n.t("vrsta", lang))}</th>
<th style="text-align:right">{e(i18n.t("poslovi_ceka_stupac", lang))}</th>
<th style="text-align:right">{e(i18n.t("status_running", lang))}</th>
<th style="text-align:right">{e(i18n.t("poslovi_tempo", lang))}</th>
<th style="text-align:right">{e(i18n.t("poslovi_procjena", lang))}</th></tr>
{redovi}</table></div>
<h3>{e(i18n.t("poslovi_graf_preostalo", lang))}</h3>
{_graf_preostalo(vrste, lang)}
<h3>{e(i18n.t("poslovi_graf_sat", lang))}</h3>
{_graf_po_satu(po_satu or [], lang)}
</div>
{_hide_panel(lang, "poslovi_pauzirano", (dodatno or {}).get("pauzirano"))}
{_hide_panel(lang, "poslovi_gotovo_panel", (dodatno or {}).get("gotovo"))}""".replace(f'{uk["ukupno"]:,}', f'{uk["ukupno"]:,}'.replace(",", "."))
