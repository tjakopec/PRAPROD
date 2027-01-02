"""Podaci u bazi: top-down pregled pobranih podataka (ADR 0016).

Pobiranja (tablica crawling) -> domene pobiranja (crawling_domain,
uključujući poddomene i domene bez stranica, s nulama) -> stranice i
pronađene poddomene -> detalji stranice (snimka, naslov, status,
veličina, tehnologije, W3C, Lighthouse, dokumenti).

Sve liste: pretraživanje + straničenje, zadano 10 po stranici.
Samo čitanje; mutacije ostaju u api/upravljanje.py.
"""
import math
import urllib.parse

PO_STRANICI = 10


def host_iz_url(url):
    """Host iz URL-a bez www. i porta; '' ako ga nema."""
    if not url:
        return ""
    host = urllib.parse.urlparse(
        url if "://" in url else "//" + url).hostname or ""
    return host.lower().removeprefix("www.")


def prikazni_host(domainname, realurl, is_subdomain):
    """Ime domene u pregledu: poddomena se vodi pod roditeljskom domenom,
    pa je pravi host u realurl; ostale domene prikazuju domainname."""
    if is_subdomain:
        return host_iz_url(realurl) or (domainname or "")
    return (domainname or host_iz_url(realurl) or "").lower()


def je_poddomena(host, roditelj):
    host, roditelj = (host or "").lower(), (roditelj or "").lower()
    return bool(host and roditelj and host != roditelj
                and host.endswith("." + roditelj))


def klikabilna_poddomena(host, crawling_domain_id):
    """Klik samo za .hr poddomene koje pobiremo (imaju crawling_domain);
    ne-.hr domene ne pobiremo pa nemaju pregled."""
    return bool(crawling_domain_id) and (host or "").lower().endswith(".hr")


def _stranica(page, per_page=PO_STRANICI):
    return max(1, int(page or 1)), min(100, max(1, int(per_page or PO_STRANICI)))


def _rezultat(items, total, page, per_page):
    return {"items": items, "total": total, "page": page,
            "per_page": per_page,
            "pages": max(1, math.ceil(total / per_page))}


def _popis(conn, sql, parametri, page, per_page=PO_STRANICI,
           count_sql=None, count_parametri=None):
    page, per_page = _stranica(page, per_page)
    with conn.cursor() as cur:
        cur.execute(count_sql or f"SELECT count(*) FROM ({sql}) t",
                    parametri if count_parametri is None else count_parametri)
        total = cur.fetchone()[0]
        cur.execute(sql + " LIMIT %s OFFSET %s",
                    (*parametri, per_page, (page - 1) * per_page))
        stupci = [d.name for d in cur.description]
        items = [dict(zip(stupci, red)) for red in cur.fetchall()]
    return _rezultat(items, total, page, per_page)


def _jedan(conn, sql, parametri):
    with conn.cursor() as cur:
        cur.execute(sql, parametri)
        red = cur.fetchone()
        if not red:
            return None
        return dict(zip([d.name for d in cur.description], red))


def _svi(conn, sql, parametri=()):
    with conn.cursor() as cur:
        cur.execute(sql, parametri)
        stupci = [d.name for d in cur.description]
        return [dict(zip(stupci, red)) for red in cur.fetchall()]


# ------------------------------------------------------------- pobiranja
def list_crawlings(conn, search="", status="", page=1, per_page=PO_STRANICI):
    """Sva pobiranja (crawling) sa sumarnom statistikom i datumima."""
    uvjeti, parametri = ["TRUE"], []
    if search:
        uvjeti.append("(c.name ILIKE %s OR c.description ILIKE %s)")
        parametri += [f"%{search}%"] * 2
    if status:
        uvjeti.append("c.status = %s"); parametri.append(status)
    sql = (
        "SELECT c.id, c.name, c.description, c.status, c.levels_crawling, "
        "c.thread_count, c.last_level_subdomains_only, "
        "c.job_crawl, c.job_embedding, c.job_ocr, c.job_screenshots, "
        "c.job_lighthouse, c.job_technologies, c.job_w3c, c.job_post_quantum, "
        "c.job_semantics, c.job_security_privacy, c.job_link_graph, "
        "c.job_port_scan, c.job_browser_security, c.job_ai_readiness, "
        "c.job_network_dns, c.job_green_web, "
        "c.screenshot_scope, "
        "c.lighthouse_scope, c.w3c_scope, c.browser_security_scope, "
        "c.startdate, c.enddate, "
        # Domene i poddomene odvojeno (ADR 0055): domene su samo
        # početne domene pobiranja, poddomene ukupno pronađene
        # poddomene bez domena (jedna domena + 25 poddomena = 1 i 25).
        "count(DISTINCT cd.id) FILTER (WHERE NOT cd.is_subdomain "
        "AND cd.alias_of_id IS NULL) AS domene, "
        "count(DISTINCT cd.id) FILTER (WHERE cd.is_subdomain "
        "AND cd.alias_of_id IS NULL) AS poddomene, "
        "count(DISTINCT cd.id) FILTER (WHERE cd.status='done') AS gotove, "
        "count(DISTINCT cd.id) FILTER (WHERE cd.status='queued') AS u_redu, "
        "count(DISTINCT cd.id) FILTER (WHERE cd.status='running') AS u_tijeku, "
        "count(DISTINCT cd.id) FILTER (WHERE cd.status='failed') AS pale, "
        "count(DISTINCT cd.id) FILTER (WHERE cd.status IN "
        "('queued','running','paused')) AS neodradene "
        "FROM crawling c LEFT JOIN crawling_domain cd ON cd.crawling_id = c.id "
        f"WHERE {' AND '.join(uvjeti)} GROUP BY c.id ORDER BY c.startdate DESC, c.id DESC")
    rez = _popis(conn, sql, parametri, page, per_page,
                 count_sql="SELECT count(*) FROM crawling c WHERE "
                           + " AND ".join(uvjeti),
                 count_parametri=parametri)
    ids = [c["id"] for c in rez["items"]]
    stranice = {r["crawling_id"]: r["n"] for r in _svi(
        conn,
        "SELECT cd.crawling_id, count(*) AS n FROM page p "
        "JOIN crawling_domain cd ON cd.id = p.crawling_domain_id "
        "WHERE cd.crawling_id = ANY(%s) GROUP BY cd.crawling_id",
        (ids,))} if ids else {}
    resursi = {r["crawling_id"]: r for r in _svi(
        conn,
        "SELECT cd.crawling_id, count(*) AS resursi, "
        "count(*) FILTER (WHERE r.is_document) AS dokumenti "
        "FROM page_resource r "
        "JOIN crawling_domain cd ON cd.id = r.crawling_domain_id "
        "WHERE cd.crawling_id = ANY(%s) GROUP BY cd.crawling_id",
        (ids,))} if ids else {}
    # Zauzeće diska po pobiranju (ADR 0036): zbroj veličina različitih
    # datoteka tog pobiranja (HTML stranica, resursi/dokumenti, snimke)
    # iz veličina zapisanih u bazi. Datoteke su content-addressed pa se
    # ista putanja unutar pobiranja broji jednom; dijeljena datoteka
    # broji se u svakom pobiranju koje je referencira.
    disk = {r["crawling_id"]: r["disk"] for r in _svi(
        conn,
        "SELECT crawling_id, coalesce(sum(velicina), 0) AS disk FROM ("
        "  SELECT cd.crawling_id, p.html_local_path AS putanja, "
        "         max(p.html_bytes) AS velicina FROM page p "
        "  JOIN crawling_domain cd ON cd.id = p.crawling_domain_id "
        "  WHERE cd.crawling_id = ANY(%s) "
        "    AND coalesce(p.html_local_path, '') <> '' "
        "    AND p.file_deleted_at IS NULL "
        "  GROUP BY cd.crawling_id, p.html_local_path "
        "  UNION ALL "
        "  SELECT cd.crawling_id, r.local_path, max(r.file_size_bytes) "
        "  FROM page_resource r "
        "  JOIN crawling_domain cd ON cd.id = r.crawling_domain_id "
        "  WHERE cd.crawling_id = ANY(%s) "
        "    AND coalesce(r.local_path, '') <> '' "
        "    AND r.file_deleted_at IS NULL "
        "  GROUP BY cd.crawling_id, r.local_path "
        "  UNION ALL "
        "  SELECT cd.crawling_id, s.datoteka, max(s.velicina) "
        "  FROM praprod_snimka s "
        "  JOIN page p ON p.id = s.page_id "
        "  JOIN crawling_domain cd ON cd.id = p.crawling_domain_id "
        "  WHERE cd.crawling_id = ANY(%s) "
        "    AND coalesce(s.datoteka, '') <> '' "
        "  GROUP BY cd.crawling_id, s.datoteka"
        ") t GROUP BY crawling_id",
        (ids, ids, ids))} if ids else {}
    lokacije = lokacije_pobiranja(conn, ids)
    cloud = cloud_domene_pobiranja(conn, ids)
    for c in rez["items"]:
        c["stranice"] = stranice.get(c["id"], 0)
        c["resursi"] = resursi.get(c["id"], {}).get("resursi", 0)
        c["dokumenti"] = resursi.get(c["id"], {}).get("dokumenti", 0)
        c["disk_bajtova"] = int(disk.get(c["id"], 0) or 0)
        c["lokacije"] = lokacije.get(c["id"], [])
        c["cloud_domene"] = cloud.get(c["id"], [])
    # Ukupan broj svih pobiranja za vrh zaslona (ADR 0103), bez
    # obzira na pretraživanje/filtar statusa.
    redovi = _svi(conn, "SELECT count(*) AS n FROM crawling")
    rez["ukupno_sve"] = redovi[0]["n"] if redovi else rez["total"]
    return rez


def lokacije_pobiranja(conn, ids):
    """Lokacije poslužitelja za kartu pobiranja (ADR 0060/0061):
    geolokacija je jednom po IP-u (ADR 0059), ovdje se grupira po
    koordinatama; "posluzitelja" = različitih IP adresa na lokaciji,
    "domena" = zapisa domena/poddomena koji na nju pokazuju,
    "domene_popis" = nazivi tih domena/poddomena (ADR 0066, za
    popis na klik kruga karte i modalni panel "Vidi sve").
    Spojeni alias poslovi (alias_of_id) ne broje se ni ne navode.
    Domene na cloud sustavu (ADR 0070) ne crtaju se kao točke:
    anycast IP rubnog poslužitelja nije lokacija ustanove; njih
    vraća cloud_domene_pobiranja za popis ispod karte.
    Vraća {crawling_id: [lokacija, ...]}."""
    lokacije = {}
    if not ids:
        return lokacije
    for r in _svi(
            conn,
            "SELECT cd.crawling_id, geo.latitude, geo.longitude, "
            "geo.city_name, geo.country_code, geo.country_name, "
            "count(DISTINCT geo.ip_address) AS posluzitelja, "
            "count(DISTINCT cd.id) AS domena, "
            "array_agg(DISTINCT COALESCE(NULLIF(cd.normalized_host, ''), "
            + _HOST_SQL + ") ORDER BY COALESCE("
            "NULLIF(cd.normalized_host, ''), " + _HOST_SQL + ")) "
            "AS domene_popis "
            "FROM crawling_domain cd "
            "JOIN domain_history dh ON dh.id = cd.domain_history_id "
            "JOIN domains d ON d.id = dh.domain_id "
            "JOIN ip_geolocation geo ON geo.ip_address = "
            "COALESCE(cd.ipv4_address, cd.ipv6_address) "
            "WHERE cd.crawling_id = ANY(%s) "
            "AND cd.alias_of_id IS NULL "
            "AND cd.cloud_system_id IS NULL "
            "AND geo.cloud_system_id IS NULL "
            "AND geo.latitude IS NOT NULL "
            "AND geo.longitude IS NOT NULL "
            "GROUP BY cd.crawling_id, geo.latitude, geo.longitude, "
            "geo.city_name, geo.country_code, geo.country_name "
            "ORDER BY posluzitelja DESC, domena DESC",
            (list(ids),)):
        lokacije.setdefault(r["crawling_id"], []).append(r)
    return lokacije


def cloud_domene_pobiranja(conn, ids):
    """Domene/poddomene na cloud sustavu po pobiranju (ADR 0070),
    grupirane po sustavu iz šifrarnika, za popis ispod karte
    poslužitelja umjesto točke na karti. Oznaka vrijedi s domene
    ili s IP-a (jednom po IP-u). Spojeni alias poslovi ne broje
    se ni ne navode. Vraća {crawling_id: [sustav, ...]}."""
    cloud = {}
    if not ids:
        return cloud
    for r in _svi(
            conn,
            "SELECT cd.crawling_id, cs.code AS cloud_code, "
            "cs.name_hr AS cloud_name_hr, cs.name_en AS cloud_name_en, "
            "count(DISTINCT cd.id) AS domena, "
            "array_agg(DISTINCT COALESCE(NULLIF(cd.normalized_host, ''), "
            + _HOST_SQL + ") ORDER BY COALESCE("
            "NULLIF(cd.normalized_host, ''), " + _HOST_SQL + ")) "
            "AS domene_popis "
            "FROM crawling_domain cd "
            "JOIN domain_history dh ON dh.id = cd.domain_history_id "
            "JOIN domains d ON d.id = dh.domain_id "
            "LEFT JOIN ip_geolocation geo ON geo.ip_address = "
            "COALESCE(cd.ipv4_address, cd.ipv6_address) "
            "JOIN cloud_system cs ON cs.id = "
            "COALESCE(cd.cloud_system_id, geo.cloud_system_id) "
            "WHERE cd.crawling_id = ANY(%s) "
            "AND cd.alias_of_id IS NULL "
            "GROUP BY cd.crawling_id, cs.code, cs.name_hr, cs.name_en, "
            "cs.sort_order ORDER BY cs.sort_order, cs.code",
            (list(ids),)):
        cloud.setdefault(r["crawling_id"], []).append(r)
    return cloud


def nedostupne_lokacije_pobiranja(conn, crawling_id):
    """Domene/poddomene pobiranja čija se lokacija poslužitelja ne
    moze znati jer su na cloud sustavu (ADR 0070/0079): naziv
    domene, IP adresa na koju upucuje (rubni poslužitelj) i cloud
    sustav iz šifrarnika, za panel "Nedostupne lokacije" na
    pregledu pobiranja prije popisa Domena. Oznaka vrijedi s
    domene ili s IP-a (jednom po IP-u). Spojeni alias poslovi ne
    navode se. Vraća popis redova sortiran po sustavu i domeni."""
    return _svi(
        conn,
        "SELECT COALESCE(NULLIF(cd.normalized_host, ''), "
        + _HOST_SQL + ") AS host, "
        "host(COALESCE(cd.ipv4_address, cd.ipv6_address)) "
        "AS ip_address, cs.code AS cloud_code, "
        "cs.name_hr AS cloud_name_hr, cs.name_en AS cloud_name_en "
        "FROM crawling_domain cd "
        "JOIN domain_history dh ON dh.id = cd.domain_history_id "
        "JOIN domains d ON d.id = dh.domain_id "
        "LEFT JOIN ip_geolocation geo ON geo.ip_address = "
        "COALESCE(cd.ipv4_address, cd.ipv6_address) "
        "JOIN cloud_system cs ON cs.id = "
        "COALESCE(cd.cloud_system_id, geo.cloud_system_id) "
        "WHERE cd.crawling_id = %s "
        "AND cd.alias_of_id IS NULL "
        "ORDER BY cs.sort_order, cs.code, host",
        (crawling_id,))


def get_crawling(conn, crawling_id):
    return _jedan(conn,
                  "SELECT id, name, description, status, levels_crawling, thread_count, "
                  "last_level_subdomains_only, "
                  "job_crawl, job_embedding, job_ocr, job_screenshots, "
                  "job_lighthouse, job_technologies, job_w3c, job_post_quantum, "
                  "job_semantics, job_security_privacy, job_link_graph, "
                  "job_port_scan, job_browser_security, job_ai_readiness, "
                  "job_network_dns, job_green_web, "
                  "screenshot_scope, "
                  "lighthouse_scope, w3c_scope, browser_security_scope, "
                  "startdate, enddate, (SELECT count(*) FROM crawling_domain cd "
                  "WHERE cd.crawling_id = crawling.id AND cd.status IN "
                  "('queued','running','paused')) AS neodradene "
                  "FROM crawling WHERE id = %s",
                  (crawling_id,))


# ---------------------------------------------------------------- domene
_HOST_SQL = ("CASE WHEN cd.is_subdomain THEN "
             "regexp_replace(split_part(split_part(cd.realurl, '://', 2), '/', 1), "
             "'^www\\.', '') ELSE d.domainname END")


def list_crawling_domains(conn, crawling_id, search="", status="",
                          page=1, per_page=PO_STRANICI):
    """Domene jednog pobiranja sa statistikom; i one bez stranica (nule)."""
    uvjeti, parametri = ["cd.crawling_id = %s"], [crawling_id]
    if search:
        uvjeti.append(f"({_HOST_SQL} ILIKE %s OR d.domainname ILIKE %s "
                      "OR cd.realurl ILIKE %s)")
        parametri += [f"%{search}%"] * 3
    if status:
        uvjeti.append("cd.status = %s"); parametri.append(status)
    sql = (
        f"SELECT cd.id, cd.crawling_id, d.domainname, cd.realurl, "
        f"{_HOST_SQL} AS host, cd.is_subdomain, cd.status, cd.source, "
        "cd.startdate, cd.enddate, cd.status_code, "
        "(SELECT count(*) FROM page p WHERE p.crawling_domain_id = cd.id) AS stranice, "
        "(SELECT count(*) FROM page_resource r WHERE r.crawling_domain_id = cd.id "
        " AND r.is_document) AS dokumenti, "
        "(SELECT count(*) FROM page_resource r WHERE r.crawling_domain_id = cd.id) "
        "AS resursi, "
        "COALESCE((SELECT array_agg(a.alias_domain ORDER BY a.alias_domain) "
        "FROM crawling_domain_alias a WHERE a.crawling_id = cd.crawling_id), "
        "'{}') AS aliasi "
        "FROM crawling_domain cd "
        "JOIN domain_history dh ON dh.id = cd.domain_history_id "
        "JOIN domains d ON d.id = dh.domain_id "
        f"WHERE {' AND '.join(uvjeti)} "
        "ORDER BY cd.is_subdomain, host, cd.id")
    rez = _popis(conn, sql, parametri, page, per_page)
    for stavka in rez["items"]:
        stavka["host"] = prikazni_host(stavka["domainname"], stavka["realurl"],
                                       stavka["is_subdomain"])
        stavka["poddomene"] = count_subdomains(conn, stavka)
    return rez


def get_crawling_domain(conn, cd_id):
    red = _jedan(
        conn,
        "SELECT cd.*, c.name AS pobiranje, d.domainname, "
        "kat.code AS kategorija, "
        "(SELECT count(*) FROM page p WHERE p.crawling_domain_id = cd.id) AS stranice, "
        "(SELECT count(*) FROM page_resource r WHERE r.crawling_domain_id = cd.id "
        " AND r.is_document) AS dokumenti, "
        "(SELECT count(*) FROM page_resource r WHERE r.crawling_domain_id = cd.id) "
        "AS resursi, "
        "COALESCE((SELECT array_agg(a.alias_domain ORDER BY a.alias_domain) "
        "FROM crawling_domain_alias a WHERE a.crawling_id = cd.crawling_id), "
        "'{}') AS aliasi, "
        "pq.hostname AS pq_hostname, pq.port AS pq_port, "
        "pq.measured_at AS pq_measured_at, pq.tls_version AS pq_tls_version, "
        "pq.cipher AS pq_cipher, pq.negotiated_group AS pq_negotiated_group, "
        "pq.pq_supported AS pq_supported, pq.pq_groups AS pq_groups, "
        "pq.probed_groups AS pq_probed_groups, "
        "pq.cert_subject AS pq_cert_subject, pq.cert_issuer AS pq_cert_issuer, "
        "pq.cert_not_before AS pq_cert_not_before, "
        "pq.cert_not_after AS pq_cert_not_after, "
        "pq.cert_signature_algorithm AS pq_cert_signature_algorithm, "
        "pq.cert_public_key_algorithm AS pq_cert_public_key_algorithm, "
        "pq.cert_key_size AS pq_cert_key_size, pq.cert_san AS pq_cert_san, "
        "pq.error AS pq_error, "
        "(SELECT count(*) FROM domain_pq_tls q "
        " WHERE q.crawling_domain_id = cd.id) AS pq_mjerenja, "
        "geo.ip_address AS geo_ip, geo.latitude AS geo_latitude, "
        "geo.longitude AS geo_longitude, "
        "geo.country_code AS geo_country_code, "
        "geo.country_name AS geo_country_name, "
        "geo.city_name AS geo_city_name, geo.time_zone AS geo_time_zone, "
        "geo.source AS geo_source, "
        "cs.code AS cloud_code, cs.name_hr AS cloud_name_hr, "
        "cs.name_en AS cloud_name_en, "
        "gcs.code AS geo_cloud_code, gcs.name_hr AS geo_cloud_name_hr, "
        "gcs.name_en AS geo_cloud_name_en "
        "FROM crawling_domain cd "
        "LEFT JOIN ip_geolocation geo ON geo.ip_address = "
        "COALESCE(cd.ipv4_address, cd.ipv6_address) "
        "LEFT JOIN cloud_system cs ON cs.id = cd.cloud_system_id "
        "LEFT JOIN cloud_system gcs ON gcs.id = geo.cloud_system_id "
        "LEFT JOIN LATERAL (SELECT * FROM domain_pq_tls q "
        " WHERE q.crawling_domain_id = cd.id "
        " ORDER BY q.measured_at DESC, q.id DESC LIMIT 1) pq ON TRUE "
        "JOIN crawling c ON c.id = cd.crawling_id "
        "JOIN domain_history dh ON dh.id = cd.domain_history_id "
        "JOIN domains d ON d.id = dh.domain_id "
        "LEFT JOIN domain_category kat ON kat.id = cd.category_id "
        "WHERE cd.id = %s", (cd_id,))
    if red:
        red["host"] = prikazni_host(red["domainname"], red["realurl"],
                                    red["is_subdomain"])
        # tehnologije naslovnice s dokazom (ADR 0078); vezna
        # tablica, pricuva plosnati domain_technology
        try:
            red["tehnologije"] = _svi(
                conn,
                "SELECT t.name AS technology_name, "
                "t.category_hr, t.category_en, t.website, "
                "cdt.version, cdt.confidence_score, "
                "cdt.evidence_text, cdt.evidence_model, "
                "cdt.tool_source, cdt.signals_jsonb "
                "FROM crawling_domain_technology cdt "
                "JOIN technology t ON t.id = cdt.technology_id "
                "WHERE cdt.crawling_domain_id = %s "
                "ORDER BY t.category_hr, t.name", (cd_id,))
        except Exception:
            red["tehnologije"] = []
        # dodatne analize (ADR 0100); prije migracije 031 prazno
        for kljuc, sql in (
            ("semantika",
             "SELECT st.code, st.category, st.name_hr, st.name_en, "
             "st.description_hr, st.description_en, f.value, "
             "f.evidence, NULL AS severity, NULL AS solution_hr, "
             "NULL AS solution_en, NULL AS target_host, "
             "NULL AS link_count FROM domain_semantic_finding f "
             "JOIN semantic_type st ON st.id = f.semantic_type_id "
             "WHERE f.crawling_domain_id = %s "
             "ORDER BY st.category, st.code, f.value"),
            ("sigurnost",
             "SELECT st.code, st.category, st.name_hr, st.name_en, "
             "st.description_hr, st.description_en, f.value, "
             "f.evidence, st.severity, st.solution_hr, "
             "st.solution_en, NULL AS target_host, "
             "NULL AS link_count FROM domain_security_finding f "
             "JOIN security_finding_type st "
             "ON st.id = f.finding_type_id "
             "WHERE f.crawling_domain_id = %s "
             "ORDER BY st.sort_order, st.code, f.value"),
            ("trece_strane",
             "SELECT s.code, s.category, s.name_hr, s.name_en, "
             "t.host, t.resource_count FROM domain_third_party t "
             "JOIN third_party_service s ON s.id = t.service_id "
             "WHERE t.crawling_domain_id = %s ORDER BY s.code, t.host"),
            ("ai",
             "SELECT st.code, st.category, st.name_hr, st.name_en, "
             "st.description_hr, st.description_en, f.value, "
             "f.evidence, st.severity, st.solution_hr, "
             "st.solution_en, NULL AS target_host, "
             "NULL AS link_count FROM domain_ai_finding f "
             "JOIN ai_finding_type st "
             "ON st.id = f.finding_type_id "
             "WHERE f.crawling_domain_id = %s "
             "ORDER BY st.sort_order, st.code, f.value"),
            ("odrzivost",
             "SELECT st.code, st.category, st.name_hr, st.name_en, "
             "st.description_hr, st.description_en, f.value, "
             "f.evidence, st.severity, st.solution_hr, "
             "st.solution_en, NULL AS target_host, "
             "NULL AS link_count FROM domain_green_finding f "
             "JOIN green_finding_type st "
             "ON st.id = f.finding_type_id "
             "WHERE f.crawling_domain_id = %s "
             "ORDER BY st.sort_order, st.code, f.value"),
            ("graf",
             "SELECT r.code, NULL AS category, r.name_hr, r.name_en, "
             "r.description_hr, r.description_en, NULL AS value, "
             "NULL AS evidence, NULL AS severity, "
             "NULL AS solution_hr, NULL AS solution_en, "
             "e.target_host, e.link_count FROM domain_link_edge e "
             "LEFT JOIN link_relation r ON r.id = e.relation_id "
             "WHERE e.source_domain_id = %s "
             "ORDER BY e.link_count DESC, e.target_host LIMIT 50"),
        ):
            try:
                red[kljuc] = _svi(conn, sql, (cd_id,))
            except Exception:
                red[kljuc] = []
        # skeniranje portova (ADR 0109); prije migracije 033 prazno
        try:
            red["port_sken"] = _jedan(
                conn,
                "SELECT ip_address::text AS ip_address, status, "
                "source_domain_id, tcp_open, tcp_filtered, "
                "tcp_closed, udp_open, udp_open_filtered, "
                "udp_filtered, udp_closed, duration_s, tool, note, "
                "started_at, finished_at FROM domain_port_scan "
                "WHERE crawling_domain_id = %s", (cd_id,))
            red["portovi"] = _svi(
                conn,
                "SELECT pt.code, pt.category, pt.name_hr, "
                "pt.name_en, pt.description_hr, pt.description_en, "
                "o.protocol, o.port_number, o.state, o.service, "
                "o.evidence FROM domain_open_port o "
                "JOIN port_type pt ON pt.id = o.port_type_id "
                "WHERE o.crawling_domain_id = %s "
                "ORDER BY o.protocol, o.port_number", (cd_id,))
        except Exception:
            red["port_sken"], red["portovi"] = None, []
        # Sigurnost preglednika (ADR 0112); prije migracije 034 prazno
        try:
            red["preglednik_nalazi"] = _svi(
                conn,
                "SELECT s.id, s.status, s.threat_name, s.method, "
                "s.evidence, s.screenshot_path, s.error, "
                "s.confirmation_status, s.confirmed_by, "
                "s.confirmed_at, s.checked_at, p.url, "
                "t.code, t.name_hr, t.name_en, t.description_hr, "
                "t.description_en FROM page_browser_security s "
                "JOIN page p ON p.id = s.page_id "
                "LEFT JOIN browser_security_finding_type t "
                "ON t.id = s.finding_type_id "
                "WHERE s.crawling_domain_id = %s "
                "ORDER BY (s.status = 'nalaz') DESC, s.checked_at",
                (cd_id,))
            red["preglednik_provjereno"] = sum(
                1 for n in red["preglednik_nalazi"]
                if n["status"] in ("ok", "nalaz"))
        except Exception:
            red["preglednik_nalazi"] = []
            red["preglednik_provjereno"] = 0
        # Mrežna i DNS infrastruktura (ADR 0125); prije 039 prazno
        try:
            red["mrezna_dns"] = _jedan(
                conn,
                "SELECT n.status, n.host, n.ipv4_addresses, "
                "n.ipv6_addresses, n.ipv6_reachable, n.ipv6_note, "
                "n.asn, n.asn_name, n.asn_country, n.ip_prefix, "
                "cs.name_hr AS cloud_name_hr, "
                "cs.name_en AS cloud_name_en, n.dnssec_enabled, "
                "n.spf_record, n.dkim_selectors, n.dmarc_record, "
                "n.mta_sts_record, n.tls_rpt_record, n.bimi_record, "
                "n.caa_records, n.ns_records, n.mx_records, "
                "n.http2, n.http3, n.http3_method, n.alpn_protocol, "
                "n.alt_svc, n.note, n.error, n.checked_at "
                "FROM domain_network_dns n "
                "LEFT JOIN cloud_system cs "
                "ON cs.id = n.cloud_system_id "
                "WHERE n.crawling_domain_id = %s", (cd_id,))
        except Exception:
            red["mrezna_dns"] = None
        if not red["tehnologije"]:
            red["tehnologije"] = _svi(
                conn,
                "SELECT technology_name, category_name AS category_en, "
                "category_name AS category_hr, version, "
                "confidence_score, NULL AS evidence_text, "
                "NULL AS evidence_model, 'vlastita-detekcija' "
                "AS tool_source, NULL AS website, NULL AS signals_jsonb "
                "FROM domain_technology WHERE crawling_domain_id = %s "
                "ORDER BY category_name, technology_name", (cd_id,))
    return red


# -------------------------------------------------------------- poddomene
def _poddomene_sql():
    """Pronađene poddomene domene: poslovi poddomena istog pobiranja +
    vanjske poveznice i hostovi stranica ispod roditeljske domene.
    Parametri: crawling_id, cd_id, cd_id, uzorci roditelja i aliasa
    (%.ffos.unios.hr, %.ffos.hr) — poddomene aliasa prikazuju se uz
    domenu (ADR 0040)."""
    return (
        "SELECT host, "
        "(array_agg(cd_id ORDER BY prioritet, cd_id))[1] AS crawling_domain_id, "
        "(array_agg(status ORDER BY prioritet, cd_id))[1] AS status, "
        "sum(nalaza) AS nalaza FROM ("
        "  SELECT regexp_replace(split_part(split_part(x.realurl,'://',2),'/',1),"
        "         '^www\\.','') AS host, x.id AS cd_id, x.status AS status, "
        "         1 AS nalaza, "
        "         CASE x.status WHEN 'done' THEN 0 WHEN 'running' THEN 1 "
        "              WHEN 'queued' THEN 2 ELSE 3 END AS prioritet "
        "  FROM crawling_domain x WHERE x.crawling_id = %s AND x.is_subdomain "
        "  UNION ALL "
        "  SELECT regexp_replace(el.external_domain, '^www\\.', ''), "
        "         NULL, NULL, count(*), 9 "
        "  FROM external_link el JOIN page p ON p.id = el.page_id "
        "  WHERE p.crawling_domain_id = %s GROUP BY 1 "
        "  UNION ALL "
        "  SELECT regexp_replace(split_part(split_part(p.url,'://',2),'/',1),"
        "         '^www\\.',''), NULL, NULL, count(*), 9 "
        "  FROM page p WHERE p.crawling_domain_id = %s "
        "  GROUP BY 1"
        ") s WHERE host LIKE ANY(%s) GROUP BY host")


def list_subdomains(conn, domena, search="", page=1, per_page=PO_STRANICI):
    roditelji = [domena["host"]] + list(domena.get("aliasi") or [])
    parametri = [domena["crawling_id"], domena["id"], domena["id"],
                 [f"%.{r}" for r in roditelji]]
    sql = _poddomene_sql()
    if search:
        sql = f"SELECT * FROM ({sql}) t WHERE host ILIKE %s"
        parametri.append(f"%{search}%")
    sql += " ORDER BY host"
    rez = _popis(conn, sql, parametri, page, per_page)
    for stavka in rez["items"]:
        stavka["klikabilna"] = klikabilna_poddomena(
            stavka["host"], stavka["crawling_domain_id"])
    return rez


def count_subdomains(conn, domena):
    with conn.cursor() as cur:
        roditelji = [domena["host"]] + list(domena.get("aliasi") or [])
        cur.execute(f"SELECT count(*) FROM ({_poddomene_sql()}) t",
                    (domena["crawling_id"], domena["id"], domena["id"],
                     [f"%.{r}" for r in roditelji]))
        return cur.fetchone()[0]


# --------------------------------------------------------------- stranice
def list_domain_pages(conn, cd_id, search="", page=1, per_page=PO_STRANICI):
    """Stranice domene sa statistikom: dokumenti, Lighthouse, W3C."""
    uvjeti, parametri = ["p.crawling_domain_id = %s"], [cd_id]
    if search:
        uvjeti.append("(p.title ILIKE %s OR p.url ILIKE %s)")
        parametri += [f"%{search}%"] * 2
    sql = (
        "SELECT p.id, p.url, p.title, p.level, p.status_code, p.lang, "
        "p.html_bytes, p.timestamp, "
        "(SELECT count(*) FROM page_resource r WHERE r.page_id = p.id "
        " AND r.is_document) AS dokumenti, "
        "lh.performance AS lh_performance, lh.accessibility AS lh_accessibility, "
        "lh.best_practices AS lh_best_practices, lh.seo AS lh_seo, "
        "w.html_valid AS w3c_valjano, w.html_errors AS w3c_greske, "
        "w.html_warnings AS w3c_upozorenja, w.css_errors AS w3c_css_greske "
        "FROM page p "
        "LEFT JOIN LATERAL (SELECT * FROM praprod_lighthouse l "
        "  WHERE l.page_id = p.id ORDER BY l.ts DESC, l.id DESC LIMIT 1) lh ON TRUE "
        "LEFT JOIN LATERAL (SELECT * FROM page_w3c_result w "
        "  WHERE w.page_id = p.id ORDER BY w.checked_at DESC, w.id DESC LIMIT 1) w "
        "  ON TRUE "
        f"WHERE {' AND '.join(uvjeti)} ORDER BY p.level, p.url, p.id")
    return _popis(conn, sql, parametri, page, per_page)


def get_page(conn, page_id):
    """Detalji stranice: naslov, status, veličina, tehnologije, W3C,
    Lighthouse i snimka u trenutku pobiranja (ako je ima)."""
    red = _jedan(
        conn,
        "SELECT p.id, p.crawling_domain_id, p.url, p.final_url, p.title, "
        "p.parent_id, "
        "p.meta_description, p.level, p.status_code, p.content_type, p.lang, "
        "p.html_bytes, p.html_dom_element_count, p.timestamp, p.remarks, "
        "p.file_deleted_at, "
        "p.screenshot_path, cd.crawling_id, c.name AS pobiranje, "
        "d.domainname, cd.realurl, cd.is_subdomain, cd.server_header, "
        "(SELECT count(*) FROM page_resource r WHERE r.page_id = p.id "
        " AND r.is_document) AS dokumenti, "
        "(SELECT count(*) FROM page_resource r WHERE r.page_id = p.id) AS resursi "
        "FROM page p "
        "JOIN crawling_domain cd ON cd.id = p.crawling_domain_id "
        "JOIN crawling c ON c.id = cd.crawling_id "
        "JOIN domain_history dh ON dh.id = cd.domain_history_id "
        "JOIN domains d ON d.id = dh.domain_id WHERE p.id = %s", (page_id,))
    if not red:
        return None
    red["host"] = prikazni_host(red["domainname"], red["realurl"],
                                red["is_subdomain"])
    red["tehnologije"] = _svi(
        conn,
        "SELECT technology_name, category_name, version, confidence_score "
        "FROM domain_technology WHERE crawling_domain_id = %s "
        "ORDER BY category_name, technology_name",
        (red["crawling_domain_id"],))
    red["w3c"] = _jedan(
        conn,
        "SELECT html_valid, html_errors, html_warnings, css_valid, css_errors, "
        "css_warnings, css_files, checked_at FROM page_w3c_result "
        "WHERE page_id = %s ORDER BY checked_at DESC, id DESC LIMIT 1",
        (page_id,))
    red["w3c_greske_detalji"] = _svi(
        conn,
        "SELECT kind, type, message, line_no, column_no, extract, "
        "resource_url FROM page_w3c_error WHERE page_id = %s "
        "AND page_w3c_result_id = (SELECT id FROM page_w3c_result "
        "WHERE page_id = %s ORDER BY checked_at DESC, id DESC LIMIT 1) "
        "ORDER BY kind, type, line_no NULLS LAST, id",
        (page_id, page_id)) if red["w3c"] else []
    red["lighthouse"] = _jedan(
        conn,
        "SELECT status, performance, accessibility, best_practices, seo, "
        "lcp_ms, cls, tbt_ms, fcp_ms, wcag, wcag_broj, lighthouse_verzija, ts "
        "FROM praprod_lighthouse WHERE page_id = %s "
        "ORDER BY ts DESC, id DESC LIMIT 1", (page_id,))
    if not red["lighthouse"] or red["lighthouse"].get("performance") is None:
        ocjene = {r["name"]: r["score"] for r in _svi(
            conn,
            "SELECT i.name, r.score FROM page_lighthouse_result r "
            "JOIN lighthouse_indicator i ON i.id = r.lighthouse_indicator_id "
            "WHERE r.page_id = %s", (page_id,))}
        if ocjene:
            red["lighthouse"] = {
                "status": "ok",
                "performance": _postotak(ocjene.get("performance")),
                "accessibility": _postotak(ocjene.get("accessibility")),
                "best_practices": _postotak(ocjene.get("best_practices")),
                "seo": _postotak(ocjene.get("seo"))}
    # Poveznice (ADR 0113): razina je u retku, roditelj je stranica s
    # koje se došlo (parent_id), a poveznice na stranici iz page_link
    # s brojem pojavljivanja (duplikati jednom, uz broj).
    red["roditelj"] = _jedan(
        conn,
        "SELECT id, url, title, level FROM page WHERE id = %s",
        (red.get("parent_id"),)) if red.get("parent_id") else None
    red["poveznice"] = _svi(
        conn,
        "SELECT target_url AS url, target_host AS host, link_text, "
        "occurrences FROM page_link WHERE page_id = %s "
        "ORDER BY target_host, target_url", (page_id,))
    if not red["poveznice"]:
        # Pričuva za stranice pobrane prije page_link (ADR 0113):
        # unutarnje poveznice su podstranice (parent_id), vanjske su
        # u external_link; broj pojavljivanja tada nije zabilježen (1).
        red["poveznice"] = _svi(
            conn,
            "SELECT url, NULL AS host, title AS link_text, "
            "1 AS occurrences FROM page WHERE parent_id = %s "
            "UNION ALL "
            "SELECT external_url AS url, external_domain AS host, "
            "link_text, 1 AS occurrences FROM external_link "
            "WHERE page_id = %s ORDER BY url",
            (page_id, page_id))
    red["snimka"] = snimka_za_stranicu(red, _jedan(
        conn,
        "SELECT id, ts, status, datoteka, sirina, visina, velicina, opis "
        "FROM praprod_snimka WHERE page_id = %s "
        "ORDER BY (status = 'ok') DESC, ts DESC, id DESC LIMIT 1", (page_id,)))
    return red


def snimka_za_stranicu(stranica, snimka):
    """Snimka za detalj stranice, s pričuvom na page.screenshot_path.

    Novije snimke imaju zapis u praprod_snimka; stariji zapisi mogu imati
    samo putanju na stranici. Obje se prikazuju ispod naslova panela
    snimke, a datoteku poslužuje /snimka-stranice/<page_id>.
    """
    if snimka and snimka.get("status") == "ok" and snimka.get("datoteka"):
        return {**snimka, "url": f"/snimka/{snimka['id']}"}
    if stranica.get("screenshot_path"):
        return {"id": None, "status": "ok",
                "datoteka": stranica["screenshot_path"],
                "ts": stranica.get("timestamp"),
                "sirina": (snimka or {}).get("sirina"),
                "visina": (snimka or {}).get("visina"),
                "velicina": (snimka or {}).get("velicina"),
                "url": f"/snimka-stranice/{stranica['id']}"}
    return snimka


def _postotak(ocjena):
    return None if ocjena is None else round(float(ocjena) * 100)


def list_page_documents(conn, page_id, search="", page=1,
                        per_page=PO_STRANICI):
    uvjeti = ["r.page_id = %s", "r.is_document"]
    parametri = [page_id]
    if search:
        uvjeti.append("r.resource_url ILIKE %s")
        parametri.append(f"%{search}%")
    sql = (
        "SELECT r.id, r.resource_url, r.file_type, r.file_size_bytes, "
        "r.status_code, r.file_deleted_at, dt.status AS tekst_status, "
        "dt.char_count, r.document_id, dp.found_at, "
        "(SELECT count(*) FROM document_page x "
        " WHERE x.document_id = r.document_id) AS pojavljivanja "
        "FROM page_resource r "
        "LEFT JOIN document_page dp ON dp.page_resource_id = r.id "
        "LEFT JOIN LATERAL (SELECT * FROM document_text dt "
        "  WHERE dt.page_resource_id = r.id "
        "  OR (r.document_id IS NOT NULL "
        "      AND dt.document_id = r.document_id) "
        "  ORDER BY dt.id DESC LIMIT 1) dt "
        "  ON TRUE "
        f"WHERE {' AND '.join(uvjeti)} ORDER BY r.resource_url, r.id")
    return _popis(conn, sql, parametri, page, per_page)


def list_page_resources(conn, page_id, search="", page=1,
                        per_page=PO_STRANICI):
    """Svi resursi stranice s nazivima (resource_url je puni URL)."""
    uvjeti, parametri = ["r.page_id = %s"], [page_id]
    if search:
        uvjeti.append("r.resource_url ILIKE %s")
        parametri.append(f"%{search}%")
    sql = (
        "SELECT r.id, r.resource_url, r.resource_type, r.file_type, "
        "r.file_size_bytes, r.status_code, r.is_document, "
        "r.file_deleted_at "
        "FROM page_resource r "
        f"WHERE {' AND '.join(uvjeti)} ORDER BY r.resource_url, r.id")
    return _popis(conn, sql, parametri, page, per_page)
