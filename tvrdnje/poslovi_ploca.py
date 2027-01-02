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


def oblikuj_trajanje(sati, lang, u_koraku=False):
    if sati is None:
        return i18n.t("poslovi_nepoznato", lang)
    if sati <= 0:
        # „Gotovo“ samo kad stvarno nema ni posla ni pobiranja u
        # tijeku; vrsta bez posla u redu uz nezavršene domene
        # aktivnog pobiranja u koraku je i čeka pobiranje (ADR 0128).
        if u_koraku:
            return i18n.t("poslovi_u_koraku", lang)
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
    procjena = max(procjene) if procjene else None
    return {"ukupno": ukupno,
            "procjena_sati": procjena,
            "ima_nepoznato": nepoznato,
            # Ukupno je „u koraku“ samo kad nijedna vrsta nema
            # procjenu dulju od nule, a neka čeka pobiranje.
            "u_koraku": bool(any(v.get("u_koraku") for v in vrste)
                             and not (procjena and procjena > 0))}


def _broj(cur, sql, parametri=()):
    cur.execute(sql, parametri)
    red = cur.fetchone()
    return int(red[0] or 0) if red else 0


# Ključ vrste na ploči -> stupac uključene vrste u crawling.
_STUPAC_VRSTE = (
    ("pobiranje", "job_crawl"),
    ("embedding", "job_embedding"),
    ("ocr", "job_ocr"),
    ("snimke", "job_screenshots"),
    ("lighthouse", "job_lighthouse"),
    ("tehnologije", "job_technologies"),
    ("w3c", "job_w3c"),
    ("postkvantna", "job_post_quantum"),
    ("semantika", "job_semantics"),
    ("sigurnost", "job_security_privacy"),
    ("graf", "job_link_graph"),
    ("ai", "job_ai_readiness"),
    ("odrzivost", "job_green_web"),
    ("portovi", "job_port_scan"),
    ("preglednik", "job_browser_security"),
    ("mrezna", "job_network_dns"),
)


# Redoslijed izvodjenja po pobiranju (ADR 0130): pobiranje, analize
# po domeni/stranici, OCR, embedding, portovi na kraju.
REDOSLIJED_IZVODENJA = (
    "pobiranje", "tehnologije", "snimke", "lighthouse", "w3c",
    "postkvantna", "semantika", "sigurnost", "graf", "ai",
    "odrzivost", "preglednik", "mrezna", "ocr", "embedding",
    "portovi")


def poredaj_vrste(vrste):
    red = {kljuc: i for i, kljuc in enumerate(REDOSLIJED_IZVODENJA)}
    return sorted(vrste, key=lambda v: red.get(v["kljuc"], 999))


def _nedovrsene_vrste(cur, status, u):
    """Vrste kojima aktivno pobiranje još može stvoriti posao.

    Jedan prolaz kroz nezavršene domene (queued/running/paused)
    aktivnih pobiranja: vrsta je u skupu ako je uključena na
    pobiranju koje još ima nezavršenih domena (ADR 0128). Za
    pauzirano/gotovo skup je prazan — tamo se tempo ne prikazuje.
    """
    if status != "active":
        return set()
    zbrojevi = ", ".join(
        f"coalesce(sum(case when c.{stupac} then 1 else 0 end), 0)"
        for _, stupac in _STUPAC_VRSTE)
    cur.execute(
        f"SELECT {zbrojevi} FROM crawling_domain cd "
        "JOIN crawling c ON c.id=cd.crawling_id "
        "AND c.status=%s AND (%s::int IS NULL OR c.id=%s) "
        "AND (%s::int IS NULL OR c.id<>%s) "
        "WHERE cd.status IN ('queued','running','paused')", u)
    red = cur.fetchone() or ()
    return {kljuc for (kljuc, _), broj in zip(_STUPAC_VRSTE, red)
            if broj}


def _primijeni_u_koraku(vrste, nedovrsene):
    """Tempo, procjena i oznaka „u koraku“ po vrsti (ADR 0128).

    Tempo je stvarno završeno zadnji sat i ne gasi se na 0 kad je
    red prazan; izmišljeni minimumi tempa (rezerva embeddinga,
    minimum W3C-a, snimki i Lighthousea) primjenjuju se pri
    izračunu vrste samo dok vrsta ima preostalog posla. Vrsta bez
    preostalog posla, ali s nezavršenim domenama aktivnog
    pobiranja na kojem je uključena, u koraku je (čeka pobiranje),
    a ne gotova.
    """
    for v in vrste:
        v["u_koraku"] = bool(not _preostalo(v)
                             and v["kljuc"] in nedovrsene)
        v["procjena_sati"] = procjena_sati(_preostalo(v),
                                           v["tempo_sat"])
    return vrste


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
        "greske": _broj(cur, "SELECT count(*) FROM crawling_domain cd "
                             "JOIN crawling c ON c.id=cd.crawling_id "
                             "AND c.job_crawl AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                             "WHERE cd.status='failed'", (u)),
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
    # Red embedding_job (ADR 0093, 0105): ceka = queued, radi =
    # running, greske = zavrsne greske (bez odgode/ponavljanja).
    # Prije se brojalo skeniranjem text_chunk spajanjem stranica i
    # dokumenata, a radi je uvijek bilo 0 iako su workeri radili.
    zajednicki_emb = ("FROM embedding_job j "
                      "JOIN crawling c ON c.id=j.crawling_id "
                      "AND c.job_embedding AND c.status=%s "
                      "AND (%s::int IS NULL OR c.id=%s) "
                      "AND (%s::int IS NULL OR c.id<>%s) ")
    ceka_emb = _broj(cur, "SELECT count(*) " + zajednicki_emb +
                     "WHERE j.status='queued'", (u))
    radi_emb = _broj(cur, "SELECT count(*) " + zajednicki_emb +
                     "WHERE j.status='running'", (u))
    greske_emb = _broj(cur, "SELECT count(*) " + zajednicki_emb +
                       "WHERE j.status='failed'", (u))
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
                  # Rezervni tempo samo dok ima preostalog posla;
                  # bez posla prikazuje se stvarno završeno zadnji
                  # sat (ADR 0128).
                  "tempo_sat": tempo_emb or (
                      EMBEDDING_TEMPO_SAT
                      if status == "active" and ceka_emb + radi_emb
                      else 0)})
    for kljuc, stupac, tablica, uvjet in (
            ("ocr", "job_ocr", None, None),
            ("snimke", "job_screenshots", "praprod_snimka", "screenshot_scope"),
            ("lighthouse", "job_lighthouse", "praprod_lighthouse",
             "lighthouse_scope")):
        if kljuc == "ocr":
            # Isti uvjet kao kandidati workera (ADR 0105):
            # dokumenti i slike veće od 20 kB bez gotovog teksta duljeg
            # od praga i još nepokušani. Zabilježena greška završna je
            # za ovo pobiranje i prikazuje se zasebno.
            uvjet_vrste = ("(pr.is_document OR (pr.mime_type LIKE "
                           "'image/%%' AND "
                           "coalesce(pr.file_size_bytes,0) > 20000))")
            ceka = _broj(cur, "SELECT count(DISTINCT "
                              "coalesce(pr.document_id, -pr.id)) "
                              "FROM page_resource pr "
                              "JOIN crawling_domain cd "
                              "ON cd.id=pr.crawling_domain_id "
                              "JOIN crawling c ON c.id=cd.crawling_id "
                              "AND c.job_ocr AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                              f"WHERE {uvjet_vrste} AND NOT EXISTS "
                              "(SELECT 1 FROM document_text dt WHERE "
                              "dt.page_resource_id=pr.id AND dt.status='done' "
                              "AND coalesce(dt.char_count,0) > 20) "
                              "AND pr.ocr_checked_at IS NULL",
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
                                "'greska')",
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
            # Red page_job (ADR 0092, 0105): ceka = queued, radi =
            # running, greske = završne greške (failed).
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
                         "AND j.status='queued'", (u))
            radi = _broj(cur, "SELECT count(*) " + zajednicki +
                         "AND j.status='running'", (u))
            greske = _broj(cur, "SELECT count(*) " + zajednicki +
                           "AND j.status='failed'", (u))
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
                  "greske": _broj(
                      cur, "SELECT count(*) FROM crawling_domain cd "
                           "JOIN crawling c ON c.id=cd.crawling_id "
                           "AND c.job_technologies AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                           "WHERE cd.technologies_error IS NOT NULL", (u)),
                  "tempo_sat": tempo_teh})
    ceka_w3c = _broj(cur, "SELECT count(*) FROM page p "
                          "JOIN crawling_domain cd "
                          "ON cd.id=p.crawling_domain_id "
                          "JOIN crawling c ON c.id=cd.crawling_id "
                          "AND c.job_w3c AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                          "WHERE p.status_code=200 AND p.html_local_path IS NOT NULL "
                          "AND (c.w3c_scope='sve' OR p.level=1) "
                          "AND NOT EXISTS (SELECT 1 FROM page_w3c_result r "
                          "WHERE r.page_id=p.id)", (u))
    sat_w3c = _broj(cur, "SELECT count(*) FROM page_w3c_result r "
                         "JOIN page p ON p.id=r.page_id "
                         "JOIN crawling_domain cd "
                         "ON cd.id=p.crawling_domain_id "
                         "JOIN crawling c ON c.id=cd.crawling_id "
                         "AND c.job_w3c AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                         "WHERE r.checked_at > now() - interval '1 hour'",
                    (u))
    deset_w3c = _broj(cur, "SELECT count(*) FROM page_w3c_result r "
                           "JOIN page p ON p.id=r.page_id "
                           "JOIN crawling_domain cd "
                           "ON cd.id=p.crawling_domain_id "
                           "JOIN crawling c ON c.id=cd.crawling_id "
                           "AND c.job_w3c AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                           "WHERE r.checked_at > now() - interval '10 minutes'",
                      (u))
    vrste.append({
        "kljuc": "w3c",
        "greske": _broj(cur, "SELECT count(*) FROM page_w3c_result r "
                             "JOIN page p ON p.id=r.page_id "
                             "JOIN crawling_domain cd "
                             "ON cd.id=p.crawling_domain_id "
                             "JOIN crawling c ON c.id=cd.crawling_id "
                             "AND c.job_w3c AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                             "WHERE r.error IS NOT NULL", (u)),
        "ceka": ceka_w3c,
        "radi": 0,
        # Minimum i ekstrapolacija samo dok ima preostalog posla;
        # bez posla tempo je stvarno završeno zadnji sat (ADR 0128).
        "tempo_sat": (w3c_tempo(sat_w3c, deset_w3c)
                      if ceka_w3c else sat_w3c)})
    vrste.append({
        "kljuc": "postkvantna",
        "greske": _broj(cur, "SELECT count(*) FROM domain_pq_tls q "
                             "JOIN crawling_domain cd "
                             "ON cd.id=q.crawling_domain_id "
                             "JOIN crawling c ON c.id=cd.crawling_id "
                             "AND c.job_post_quantum AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                             "WHERE q.error IS NOT NULL AND q.error <> ''", (u)),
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
    for kljuc, stupac, provjereno, stupac_greske in (
            ("semantika", "job_semantics", "semantics_checked_at",
             "semantics_error"),
            ("sigurnost", "job_security_privacy", "security_checked_at",
             "security_error"),
            ("graf", "job_link_graph", "link_graph_checked_at",
             "link_graph_error"),
            ("ai", "job_ai_readiness", "ai_readiness_checked_at",
             "ai_readiness_error"),
            ("odrzivost", "job_green_web", "green_checked_at",
             "green_error")):
        vrste.append({
            "kljuc": kljuc,
            "greske": _broj(
                cur, "SELECT count(*) FROM crawling_domain cd "
                     "JOIN crawling c ON c.id=cd.crawling_id "
                     f"AND c.{stupac} AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                     f"WHERE cd.{stupac_greske} IS NOT NULL", (u)),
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
    # Skeniranje portova (ADR 0109): čeka = neprovjerena domena
    # (bez ponovne provjere), u tijeku = zapis skeniranja running,
    # greške = završne greške; filtered je podatak, ne greška.
    vrste.append({
        "kljuc": "portovi",
        "greske": _broj(
            cur, "SELECT count(*) FROM crawling_domain cd "
                 "JOIN crawling c ON c.id=cd.crawling_id "
                 "AND c.job_port_scan AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                 "WHERE cd.ports_error IS NOT NULL", (u)),
        "ceka": _broj(
            cur, "SELECT count(*) FROM crawling_domain cd "
                 "JOIN crawling c ON c.id=cd.crawling_id "
                 "AND c.job_port_scan AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                 "WHERE cd.alias_of_id IS NULL "
                 "AND cd.status IN ('done','failed','skipped') "
                 "AND cd.ports_checked_at IS NULL "
                 "AND NOT EXISTS (SELECT 1 FROM domain_port_scan s "
                 "WHERE s.crawling_domain_id=cd.id "
                 "AND s.status='running')", (u)),
        "radi": _broj(
            cur, "SELECT count(*) FROM domain_port_scan s "
                 "JOIN crawling_domain cd "
                 "ON cd.id=s.crawling_domain_id "
                 "JOIN crawling c ON c.id=cd.crawling_id "
                 "AND c.job_port_scan AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                 "WHERE s.status='running'", (u)),
        "tempo_sat": _broj(
            cur, "SELECT count(*) FROM crawling_domain cd "
                 "JOIN crawling c ON c.id=cd.crawling_id "
                 "AND c.job_port_scan AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                 "WHERE cd.ports_checked_at > "
                 "now() - interval '1 hour'", (u))})
    # Sigurnost preglednika (ADR 0112): čeka = neprovjerena
    # stranica u opsegu, greške = završne greške provjere.
    vrste.append({
        "kljuc": "preglednik",
        "greske": _broj(
            cur, "SELECT count(*) FROM page_browser_security s "
                 "JOIN crawling_domain cd "
                 "ON cd.id=s.crawling_domain_id "
                 "JOIN crawling c ON c.id=cd.crawling_id "
                 "AND c.job_browser_security AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                 "WHERE s.status='greska'", (u)),
        "ceka": _broj(
            cur, "SELECT count(*) FROM page p "
                 "JOIN crawling_domain cd "
                 "ON cd.id=p.crawling_domain_id "
                 "JOIN crawling c ON c.id=cd.crawling_id "
                 "AND c.job_browser_security AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                 "WHERE cd.alias_of_id IS NULL "
                 "AND p.status_code=200 AND p.robots_allowed "
                 "AND (c.browser_security_scope='sve' "
                 "OR p.level=1) "
                 "AND NOT EXISTS (SELECT 1 "
                 "FROM page_browser_security s "
                 "WHERE s.page_id=p.id)", (u)),
        "radi": 0,
        "tempo_sat": _broj(
            cur, "SELECT count(*) FROM page_browser_security s "
                 "JOIN crawling_domain cd "
                 "ON cd.id=s.crawling_domain_id "
                 "JOIN crawling c ON c.id=cd.crawling_id "
                 "AND c.job_browser_security AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                 "WHERE s.checked_at > "
                 "now() - interval '1 hour'", (u))})
    # Mrežna i DNS infrastruktura (ADR 0125): čeka = neprovjerena
    # domena, greške = završne greške mjerenja.
    vrste.append({
        "kljuc": "mrezna",
        "greske": _broj(
            cur, "SELECT count(*) FROM crawling_domain cd "
                 "JOIN crawling c ON c.id=cd.crawling_id "
                 "AND c.job_network_dns AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                 "WHERE cd.network_dns_error IS NOT NULL", (u)),
        "ceka": _broj(
            cur, "SELECT count(*) FROM crawling_domain cd "
                 "JOIN crawling c ON c.id=cd.crawling_id "
                 "AND c.job_network_dns AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                 "WHERE cd.alias_of_id IS NULL "
                 "AND cd.status IN ('done','failed','skipped') "
                 "AND cd.network_dns_checked_at IS NULL", (u)),
        "radi": 0,
        "tempo_sat": _broj(
            cur, "SELECT count(*) FROM crawling_domain cd "
                 "JOIN crawling c ON c.id=cd.crawling_id "
                 "AND c.job_network_dns AND c.status=%s AND (%s::int IS NULL OR c.id=%s) AND (%s::int IS NULL OR c.id<>%s) "
                 "WHERE cd.network_dns_checked_at > "
                 "now() - interval '1 hour'", (u))})
    # Procjena gleda preostali posao (čeka + u tijeku, ADR 0098);
    # tempo ostaje stvarno završeno zadnji sat i kad je red prazan,
    # a vrsta koja čeka nezavršene domene aktivnog pobiranja
    # označena je „u koraku“, ne „gotovo“ (ADR 0128).
    return poredaj_vrste(
        _primijeni_u_koraku(vrste, _nedovrsene_vrste(cur, status, u)))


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
        po_satu = _po_satu(cur)
    return vrste, po_satu, dodatno


def _po_satu(cur):
    """Završeno pobiranje po satu, zadnja 24 sata (graf)."""
    cur.execute(
        "SELECT date_trunc('hour', cd.enddate) AS sat, count(*) "
        "FROM crawling_domain cd JOIN crawling c "
        "ON c.id=cd.crawling_id AND c.status='active' "
        "WHERE cd.status='done' AND cd.enddate > "
        "now() - interval '24 hours' GROUP BY sat ORDER BY sat")
    return [(str(r[0])[11:16], int(r[1])) for r in cur.fetchall()]


# Paneli nadzorne ploče iza prvog (ADR 0129): svaki je zasebna
# poveznica (?panel=...), podaci se iz baze učitavaju tek na klik,
# ne pri otvaranju programa. Prvi panel (poslovi u redu čekanja,
# aktivna pobiranja) učitava se odmah kao i dosad. „tvrdnje“
# prikazuje app.py (kartice/tablice tvrdnji), ovdje je samo
# poveznica da popis ostane na jednom mjestu.
PANELI = (("popis", "poslovi_popis"),
          ("graf-preostalo", "poslovi_graf_preostalo"),
          ("graf-sat", "poslovi_graf_sat"),
          ("pauzirano", "poslovi_pauzirano"),
          ("gotovo", "poslovi_gotovo_panel"),
          ("tvrdnje", "nav_tvrdnje"))
_PANEL_STATUS = {"pauzirano": "paused", "gotovo": "done"}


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



# Popis poslova po vrsti (ADR 0101): svaka vrsta na ploči je
# hide/show, u početku skriveno; otvaranjem se učitava popis poslova
# svih aktivnosti i svih pobiranja (s nazivom pobiranja), 10 po
# stranici, klik na posao otvara detalje. Završeni poslovi se ne
# listaju (popis bi narastao na milijune); listaju se čekanje, u
# tijeku, pauzirano i greške. Učitava se samo odabrana vrsta
# (?poslovi_vrsta=...&poslovi_stranica=...), ostale ostaju zatvorene.
POSLOVI_PO_STRANICI = 10

_DOMENA = ("JOIN domain_history dh ON dh.id=cd.domain_history_id "
           "JOIN domains d ON d.id=dh.domain_id "
           "JOIN crawling c ON c.id=cd.crawling_id ")
_EPOHA = "extract(epoch FROM (now() - %s))"


def _upit_poslova(kljuc):
    """(osnovni upit, poredak) poslova vrste; stupci su ujednačeni:
    id, pobiranje, domena, status, početak, trajanje_s, greška,
    pokušaji, dodatno."""
    if kljuc == "pobiranje":
        return ("SELECT cd.id, c.name, d.domainname, cd.status, "
                "cd.startdate, extract(epoch FROM "
                "(coalesce(cd.enddate, now()) - cd.startdate)), "
                "coalesce(cd.last_error, cd.remarks), cd.attempts, "
                "coalesce(cd.realurl, '') || "
                "CASE WHEN cd.dns_attempts > 0 THEN "
                "' · DNS ' || cd.dns_attempts || '/3' || "
                "CASE WHEN cd.status = 'queued' AND "
                "cd.dns_next_attempt_at IS NOT NULL THEN ' · ' || "
                "to_char(cd.dns_next_attempt_at, "
                "'YYYY-MM-DD HH24:MI:SS') ELSE '' END ELSE '' END "
                "FROM crawling_domain cd " + _DOMENA +
                "WHERE c.job_crawl AND cd.status IN "
                "('queued','running','paused','failed')",
                "CASE cd.status WHEN 'running' THEN 0 "
                "WHEN 'queued' THEN 1 WHEN 'paused' THEN 2 ELSE 3 END, "
                "c.id, cd.id")
    if kljuc == "embedding":
        return ("SELECT j.id, c.name, "
                "coalesce(d1.domainname, d2.domainname), j.status, "
                "j.created_at, " + _EPOHA % "j.created_at" + ", "
                "j.last_error, j.attempts, 'chunk ' || j.text_chunk_id "
                "FROM embedding_job j "
                "JOIN crawling c ON c.id=j.crawling_id "
                "AND c.job_embedding "
                "LEFT JOIN text_chunk tc ON tc.id=j.text_chunk_id "
                "LEFT JOIN page p ON p.id=tc.page_id "
                "LEFT JOIN crawling_domain cd1 "
                "ON cd1.id=p.crawling_domain_id "
                "LEFT JOIN domain_history dh1 "
                "ON dh1.id=cd1.domain_history_id "
                "LEFT JOIN domains d1 ON d1.id=dh1.domain_id "
                "LEFT JOIN document_text dt "
                "ON dt.id=tc.document_text_id "
                "LEFT JOIN page_resource pr "
                "ON pr.id=dt.page_resource_id "
                "LEFT JOIN crawling_domain cd2 "
                "ON cd2.id=pr.crawling_domain_id "
                "LEFT JOIN domain_history dh2 "
                "ON dh2.id=cd2.domain_history_id "
                "LEFT JOIN domains d2 ON d2.id=dh2.domain_id "
                "WHERE j.status IN ('queued','running','failed')",
                "j.crawling_id, j.id")
    if kljuc == "ocr":
        return ("SELECT pr.id, c.name, d.domainname, "
                "coalesce(pr.ocr_status, 'queued'), pr.ocr_checked_at, "
                + _EPOHA % "pr.created_at" + ", pr.ocr_error, NULL, "
                "pr.resource_url FROM page_resource pr "
                "JOIN crawling_domain cd "
                "ON cd.id=pr.crawling_domain_id " + _DOMENA +
                "WHERE c.job_ocr AND (pr.is_document OR "
                "(pr.mime_type LIKE 'image/%%' AND "
                "coalesce(pr.file_size_bytes,0) > 20000)) "
                "AND NOT EXISTS (SELECT 1 FROM document_text dt WHERE "
                "dt.page_resource_id=pr.id AND dt.status='done' "
                "AND coalesce(dt.char_count,0) > 20) "
                "AND (pr.ocr_checked_at IS NULL OR pr.ocr_status IN "
                "('ne-moze-renderirati','nema-datoteke','greska'))",
                "c.id, pr.id")
    if kljuc in ("snimke", "lighthouse"):
        stupac = ("job_screenshots" if kljuc == "snimke"
                  else "job_lighthouse")
        opseg = ("screenshot_scope" if kljuc == "snimke"
                 else "lighthouse_scope")
        return ("SELECT j.id, c.name, d.domainname, j.status, "
                "j.created_at, " + _EPOHA % "j.created_at" + ", "
                "j.last_error, j.attempts, p.url FROM page_job j "
                "JOIN page p ON p.id=j.page_id "
                "JOIN crawling_domain cd "
                "ON cd.id=p.crawling_domain_id " + _DOMENA +
                f"WHERE c.{stupac} AND j.kind='{kljuc}' "
                "AND j.status IN ('queued','running','failed') "
                "AND p.status_code=200 AND p.robots_allowed "
                f"AND (c.{opseg}='sve' OR p.level=1)",
                "CASE j.status WHEN 'running' THEN 0 "
                "WHEN 'queued' THEN 1 ELSE 2 END, c.id, j.id")
    if kljuc == "w3c":
        return ("SELECT p.id, c.name, d.domainname, "
                "CASE WHEN r.error IS NOT NULL THEN 'failed' "
                "ELSE 'queued' END, "
                "coalesce(r.checked_at, p.timestamp), "
                + _EPOHA % "coalesce(r.checked_at, p.timestamp)" +
                ", coalesce(r.error, ''), NULL, p.url FROM page p "
                "JOIN crawling_domain cd "
                "ON cd.id=p.crawling_domain_id " + _DOMENA +
                "LEFT JOIN page_w3c_result r ON r.page_id=p.id "
                "WHERE c.job_w3c AND p.status_code=200 "
                "AND p.html_local_path IS NOT NULL "
                "AND (c.w3c_scope='sve' OR p.level=1) "
                "AND (r.id IS NULL OR r.error IS NOT NULL)",
                "CASE WHEN r.error IS NULL THEN 0 ELSE 1 END, c.id, p.id")
    if kljuc == "postkvantna":
        return ("SELECT cd.id, c.name, d.domainname, "
                "CASE WHEN q.error IS NOT NULL THEN 'failed' "
                "ELSE 'queued' END, "
                "coalesce(q.measured_at, cd.startdate), "
                "extract(epoch FROM "
                "(now() - coalesce(q.measured_at, cd.startdate))), "
                "coalesce(q.error, ''), NULL, cd.realurl "
                "FROM crawling_domain cd " + _DOMENA +
                "LEFT JOIN LATERAL (SELECT * FROM domain_pq_tls q2 "
                "WHERE q2.crawling_domain_id=cd.id "
                "ORDER BY q2.measured_at DESC, q2.id DESC LIMIT 1) q "
                "ON TRUE "
                "WHERE c.job_post_quantum "
                "AND (q.id IS NULL OR q.error IS NOT NULL)",
                "CASE WHEN q.error IS NULL THEN 0 ELSE 1 END, c.id, cd.id")
    if kljuc == "portovi":
        # Skeniranje portova (ADR 0109): čeka/u tijeku/greška po
        # domeni; filtered ishod je završen podatak, ne lista se.
        return ("SELECT cd.id, c.name, d.domainname, "
                "CASE WHEN cd.ports_error IS NOT NULL THEN 'failed' "
                "WHEN s.status='running' THEN 'running' "
                "ELSE 'queued' END, "
                "coalesce(s.started_at, cd.enddate), "
                "extract(epoch FROM (now() - "
                "coalesce(s.started_at, cd.enddate))), "
                "coalesce(cd.ports_error, ''), NULL, "
                "coalesce(s.ip_address::text, cd.realurl) "
                "FROM crawling_domain cd " + _DOMENA +
                "LEFT JOIN domain_port_scan s "
                "ON s.crawling_domain_id=cd.id "
                "WHERE c.job_port_scan AND cd.alias_of_id IS NULL "
                "AND cd.status IN ('done','failed','skipped') "
                "AND (cd.ports_checked_at IS NULL "
                "OR cd.ports_error IS NOT NULL)",
                "CASE WHEN cd.ports_error IS NOT NULL THEN 2 "
                "WHEN s.status='running' THEN 0 ELSE 1 END, "
                "c.id, cd.id")
    if kljuc == "preglednik":
        return ("SELECT p.id, c.name, d.domainname, "
                "CASE WHEN s.status='greska' THEN 'failed' "
                "ELSE 'queued' END, "
                "coalesce(s.checked_at, p.timestamp), "
                + _EPOHA % "coalesce(s.checked_at, p.timestamp)" +
                ", coalesce(s.error, ''), NULL, p.url FROM page p "
                "JOIN crawling_domain cd "
                "ON cd.id=p.crawling_domain_id " + _DOMENA +
                "LEFT JOIN page_browser_security s "
                "ON s.page_id=p.id "
                "WHERE c.job_browser_security "
                "AND p.status_code=200 AND p.robots_allowed "
                "AND (c.browser_security_scope='sve' "
                "OR p.level=1) "
                "AND (s.id IS NULL OR s.status='greska')",
                "CASE WHEN s.id IS NULL THEN 0 ELSE 1 END, "
                "c.id, p.id")
    if kljuc == "mrezna":
        return ("SELECT cd.id, c.name, d.domainname, "
                "CASE WHEN cd.network_dns_error IS NOT NULL "
                "THEN 'failed' ELSE 'queued' END, "
                "coalesce(cd.network_dns_checked_at, cd.enddate), "
                "extract(epoch FROM (now() - "
                "coalesce(cd.network_dns_checked_at, cd.enddate))), "
                "coalesce(cd.network_dns_error, ''), NULL, "
                "cd.realurl "
                "FROM crawling_domain cd " + _DOMENA +
                "WHERE c.job_network_dns AND cd.alias_of_id IS NULL "
                "AND cd.status IN ('done','failed','skipped') "
                "AND (cd.network_dns_checked_at IS NULL "
                "OR cd.network_dns_error IS NOT NULL)",
                "CASE WHEN cd.network_dns_error IS NULL THEN 0 "
                "ELSE 1 END, c.id, cd.id")
    stupci = {"tehnologije": ("job_technologies",
                               "technologies_checked_at",
                               "technologies_error"),
              "semantika": ("job_semantics", "semantics_checked_at",
                            "semantics_error"),
              "sigurnost": ("job_security_privacy",
                            "security_checked_at", "security_error"),
              "graf": ("job_link_graph", "link_graph_checked_at",
                       "link_graph_error"),
              "ai": ("job_ai_readiness", "ai_readiness_checked_at",
                     "ai_readiness_error"),
              "odrzivost": ("job_green_web", "green_checked_at",
                            "green_error")}
    if kljuc in stupci:
        stupac, provjereno, stupac_greske = stupci[kljuc]
        return ("SELECT cd.id, c.name, d.domainname, "
                f"CASE WHEN cd.{stupac_greske} IS NOT NULL "
                "THEN 'failed' ELSE 'queued' END, "
                f"coalesce(cd.{provjereno}, cd.enddate), "
                f"extract(epoch FROM (now() - "
                f"coalesce(cd.{provjereno}, cd.enddate))), "
                f"coalesce(cd.{stupac_greske}, ''), NULL, cd.realurl "
                "FROM crawling_domain cd "
                + _DOMENA +
                f"WHERE c.{stupac} AND cd.status='done' AND "
                f"((cd.{provjereno} IS NULL OR "
                f"cd.{provjereno} < cd.enddate) "
                f"OR cd.{stupac_greske} IS NOT NULL)",
                f"CASE WHEN cd.{stupac_greske} IS NULL THEN 0 "
                "ELSE 1 END, c.id, cd.id")
    return None


def poslovi_vrste(conn, kljuc, stranica=1):
    """(ukupno, poslovi stranice) vrste iz svih pobiranja."""
    upit = _upit_poslova(kljuc)
    if upit is None:
        return 0, []
    osnovni, poredak = upit
    stranica = max(1, int(stranica or 1))
    with conn.cursor() as cur:
        ukupno = _broj(cur, f"SELECT count(*) FROM ({osnovni}) t")
        cur.execute(osnovni + f" ORDER BY {poredak} LIMIT %s OFFSET %s",
                    (POSLOVI_PO_STRANICI,
                     (stranica - 1) * POSLOVI_PO_STRANICI))
        redovi = cur.fetchall()
    kljucevi = ("id", "pobiranje", "domena", "status", "pocetak",
                "trajanje_s", "greska", "pokusaji", "dodatno")
    return ukupno, [dict(zip(kljucevi, r)) for r in redovi]


def _trajanje_posla(sekunde, lang):
    if sekunde is None:
        return "—"
    sekunde = max(0, int(sekunde))
    if sekunde < 60:
        return f"{sekunde} s"
    if sekunde < 3600:
        return f"{sekunde // 60} min"
    if sekunde < 86400:
        return f"{sekunde // 3600} h {sekunde % 3600 // 60} min"
    return f"{sekunde // 86400} d {sekunde % 86400 // 3600} h"


def _status_posla(status, lang):
    kljuc = "status_" + str(status or "")
    oznaka = i18n.t(kljuc, lang)
    return oznaka if oznaka != kljuc else str(status or "")


def _posao_html(posao, lang):
    """Jedan posao: hide/show, klik otvara sve detalje."""
    detalji = [
        ("domena", posao.get("domena")),
        ("poslovi_pobiranje_naziv", posao.get("pobiranje")),
        ("status", _status_posla(posao.get("status"), lang)),
        ("poslovi_pocetak",
         str(posao["pocetak"])[:19] if posao.get("pocetak") else "—"),
        ("poslovi_trajanje",
         _trajanje_posla(posao.get("trajanje_s"), lang)),
        ("greska", posao.get("greska") or "—"),
        ("poslovi_pokusaji",
         posao["pokusaji"] if posao.get("pokusaji") is not None
         else "—"),
        ("poslovi_dodatno", posao.get("dodatno") or "—"),
    ]
    redovi = "".join(
        f'<tr><td>{e(i18n.t(k, lang))}</td>'
        f'<td style="text-align:right">{e(v)}</td></tr>'
        for k, v in detalji)
    return (f'<details class="posao"><summary>'
            f'<strong>{e(posao.get("domena") or "—")}</strong> · '
            f'{e(posao.get("pobiranje") or "")} · '
            f'{e(_status_posla(posao.get("status"), lang))}</summary>'
            f'<div class="tab-omot"><table>{redovi}</table></div>'
            f'</details>')


def _popis_poslova_html(lang, kljuc, ukupno, poslovi, stranica):
    """Popis poslova odabrane vrste sa straničenjem po 10."""
    if not poslovi:
        return f'<p class="meta">{e(i18n.t("poslovi_nema_poslova", lang))}</p>'
    stranica = max(1, int(stranica or 1))
    stranica_ukupno = max(1, -(-ukupno // POSLOVI_PO_STRANICI))
    dijelovi = []
    if stranica > 1:
        dijelovi.append(
            f'<a href="/?panel=popis&poslovi_vrsta={kljuc}'
            f'&poslovi_stranica={stranica - 1}#poslovi-{kljuc}">'
            f'{e(i18n.t("prethodna", lang))}</a>')
    dijelovi.append(
        f'{e(i18n.t("stranica_od", lang))} {stranica}/{stranica_ukupno} '
        f'({e(i18n.t("ukupno_redova", lang))}: '
        f'{ukupno:,})'.replace(",", "."))
    if stranica < stranica_ukupno:
        dijelovi.append(
            f'<a href="/?panel=popis&poslovi_vrsta={kljuc}'
            f'&poslovi_stranica={stranica + 1}#poslovi-{kljuc}">'
            f'{e(i18n.t("sljedeca", lang))}</a>')
    return ("".join(_posao_html(p, lang) for p in poslovi)
            + '<p class="stranicenje">' + " · ".join(dijelovi) + "</p>")


def _vrsta_hide_show(lang, v, odabrana, popis_html=""):
    """Vrsta posla kao hide/show (zatvoreno zadano, ADR 0101).

    Cijeli redak vrste je poveznica (ADR 0110): klik bilo gdje na
    redak učitava popis te vrste otvoren, klik na otvorenu vrstu
    vraća zatvoreno stanje. Nativni <details> ovdje se ne koristi
    jer bi klik izvan teksta poveznice otvorio prazan panel — popis
    se učitava tek odabirom vrste."""
    kljuc = v["kljuc"]
    otvoreno = kljuc == odabrana
    veza = "/?panel=popis" if otvoreno else f"/?panel=popis&poslovi_vrsta={kljuc}#poslovi-{kljuc}"
    strelica = "▾" if otvoreno else "▸"
    broj = f"{_preostalo(v):,}".replace(",", ".")
    return (f'<div class="vrsta-poslovi" id="poslovi-{kljuc}">'
            f'<a class="vrsta-poslovi-red" href="{veza}" '
            f'aria-expanded="{"true" if otvoreno else "false"}">'
            f'<span aria-hidden="true">{strelica}</span> '
            f'{_oznaka_vrste(v, lang)} ({broj})</a>'
            + (popis_html if otvoreno else "") + "</div>")


def _popis_vrsta_html(lang, vrste, odabrana, popis):
    """Hide/show popis samo vrsta s više od 0 poslova (ADR 0104).

    Vrsta s odgođenim/završnim greškama i trenutačno odabrana vrsta
    ostaju vidljive da se popis i greške ne izgube; glavna tablica
    vrsta ostaje kakva je."""
    vidljive = [v for v in vrste
                if _preostalo(v) > 0 or v.get("greske")
                or v["kljuc"] == odabrana]
    if not vidljive:
        return f'<p class="meta">{e(i18n.t("poslovi_nema_poslova", lang))}</p>'
    return "".join(_vrsta_hide_show(lang, v, odabrana, popis or "")
                   for v in vidljive)


def _hide_panel(lang, naslov_kljuc, vrste, otvoreno=False):
    if not vrste:
        return ""
    ukupno = sum(_preostalo(v) for v in vrste)
    ukupno_tekst = f"{ukupno:,}".replace(",", ".")
    redovi = "".join(
        f'<tr><td>{_oznaka_vrste(v, lang)}</td>'
        f'<td style="text-align:right"><strong>{_preostalo(v):,}</strong></td></tr>'
        .replace(",", ".") for v in vrste)
    naslov = f'{e(i18n.t(naslov_kljuc, lang))} ({ukupno_tekst})'
    tablica = f'<div class="tab-omot"><table>{redovi}</table></div>'
    if otvoreno:
        # Otvoren klikom poveznice (ADR 0129): panel se prikazuje
        # izravno, bez dodatnog klika na sklopivi naslov.
        return (f'<div class="panel" style="margin-bottom:1.4rem">'
                f'<h2>{naslov}</h2>{tablica}</div>')
    return (f'<details class="panel"><summary><h2>{naslov}</h2></summary>'
            f'{tablica}</details>')



def _poveznice_panela(lang, odabrani):
    """Poveznice ostalih panela; svaka učitava samo svoj panel."""
    dijelovi = []
    for kljuc, naslov_kljuc in PANELI:
        if kljuc == odabrani:
            dijelovi.append(
                f'<a href="/" aria-current="page">'
                f'{e(i18n.t(naslov_kljuc, lang))} ▾</a>')
        else:
            dijelovi.append(
                f'<a href="/?panel={kljuc}">'
                f'{e(i18n.t(naslov_kljuc, lang))} ▸</a>')
    return ('<p class="paneli-poveznice" style="display:flex;'
            'flex-wrap:wrap;gap:1.2rem;font-size:1.15rem">'
            + "".join(dijelovi) + "</p>")


def panel(lang, vrste=None, po_satu=None, dodatno=None, wave_id=None,
          par=None, popis=None, conn=None):
    """HTML nadzorne ploče; bez podataka čita bazu (DATABASE_URL).

    Pri otvaranju učitava se samo prvi panel (poslovi u redu
    čekanja, aktivna pobiranja). Ostali paneli (popis poslova po
    vrsti, grafovi, pauzirano, gotovo) zasebne su poveznice
    (?panel=...) i podaci im se iz baze učitavaju tek na klik
    (ADR 0129); prije su se pri svakom otvaranju računale brojke
    za sva tri statusa pobiranja, što je s puno podataka u bazi
    postalo podatkovno zahtjevno. Podaci i redoslijed isti su kao
    prije, mijenja se samo trenutak učitavanja.
    """
    par = par or {}
    odabrana = par.get("poslovi_vrsta", "")
    odabrani_panel = par.get("panel", "")
    if odabrana and not odabrani_panel:
        # Stare poveznice popisa poslova (?poslovi_vrsta=...).
        odabrani_panel = "popis"
    if odabrani_panel not in dict(PANELI):
        odabrani_panel = ""
    try:
        stranica = max(1, int(par.get("poslovi_stranica", 1) or 1))
    except (TypeError, ValueError):
        stranica = 1
    if vrste is None:
        zatvori = False
        if conn is None:
            import os
            import psycopg
            conn = psycopg.connect(os.environ["DATABASE_URL"])
            zatvori = True
        try:
            with conn.cursor() as cur:
                vrste = _vrste_za_status(cur, "active")
                if odabrani_panel == "graf-sat":
                    po_satu = _po_satu(cur)
                elif odabrani_panel in _PANEL_STATUS:
                    dodatno = {odabrani_panel: _vrste_za_status(
                        cur, _PANEL_STATUS[odabrani_panel])}
            if (odabrani_panel == "popis" and odabrana
                    and _upit_poslova(odabrana) is not None):
                ukupno, poslovi = poslovi_vrste(conn, odabrana, stranica)
                popis = _popis_poslova_html(lang, odabrana, ukupno,
                                            poslovi, stranica)
        finally:
            if zatvori:
                conn.close()
    uk = sazetak(vrste)
    napomena = (f' {e(i18n.t("poslovi_dio_nepoznat", lang))}'
                if uk["ima_nepoznato"] else "")
    redovi = "".join(
        f'<tr><td>{_oznaka_vrste(v, lang)}</td>'
        f'<td style="text-align:right"><strong>{v["ceka"]:,}</strong></td>'
        f'<td style="text-align:right">{v["radi"]}</td>'
        f'<td style="text-align:right">{v["tempo_sat"]:,}</td>'
        f'<td style="text-align:right">{e(oblikuj_trajanje(v["procjena_sati"], lang,
                                     v.get("u_koraku", False)))}</td></tr>'
        .replace(",", ".") for v in vrste)
    prvi = f"""<div class="panel" style="margin-bottom:1.4rem">
<h2>{e(i18n.t("poslovi_naslov", lang))}</h2>
<p style="font-size:1.3rem"><strong>{uk["ukupno"]:,}</strong>
{e(i18n.t("poslovi_ceka", lang))} ·
{e(i18n.t("poslovi_procjena", lang))}
<strong>{e(oblikuj_trajanje(uk["procjena_sati"], lang, uk["u_koraku"]))}</strong>{napomena}</p>
<p class="meta">{e(i18n.t("poslovi_sva_aktivna", lang))} {e(i18n.t("poslovi_napomena", lang))}</p>
<div class="tab-omot"><table><tr>
<th>{e(i18n.t("vrsta", lang))}</th>
<th style="text-align:right">{e(i18n.t("poslovi_ceka_stupac", lang))}</th>
<th style="text-align:right">{e(i18n.t("status_running", lang))}</th>
<th style="text-align:right">{e(i18n.t("poslovi_tempo", lang))}</th>
<th style="text-align:right">{e(i18n.t("poslovi_procjena", lang))}</th></tr>
{redovi}</table></div>
</div>""".replace(f'{uk["ukupno"]:,}', f'{uk["ukupno"]:,}'.replace(",", "."))
    dijelovi = [prvi, _poveznice_panela(lang, odabrani_panel)]
    if odabrani_panel == "popis":
        dijelovi.append(
            f'<div class="panel" style="margin-bottom:1.4rem">'
            f'<h2>{e(i18n.t("poslovi_popis", lang))}</h2>'
            f'{_popis_vrsta_html(lang, vrste, odabrana, popis)}</div>')
    elif odabrani_panel == "graf-preostalo":
        dijelovi.append(
            f'<div class="panel" style="margin-bottom:1.4rem">'
            f'<h2>{e(i18n.t("poslovi_graf_preostalo", lang))}</h2>'
            f'{_graf_preostalo(vrste, lang)}</div>')
    elif odabrani_panel == "graf-sat":
        dijelovi.append(
            f'<div class="panel" style="margin-bottom:1.4rem">'
            f'<h2>{e(i18n.t("poslovi_graf_sat", lang))}</h2>'
            f'{_graf_po_satu(po_satu or [], lang)}</div>')
    elif odabrani_panel in _PANEL_STATUS:
        naslov_kljuc = dict(PANELI)[odabrani_panel]
        dijelovi.append(_hide_panel(
            lang, naslov_kljuc, (dodatno or {}).get(odabrani_panel),
            otvoreno=True))
    return "".join(dijelovi)
