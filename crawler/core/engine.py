"""Motor pobiranja: red poslova (crawling_domain.status) + BFS po domeni.

Worker uzima posao s FOR UPDATE SKIP LOCKED, pa više workera može raditi
istodobno bez sudaranja. Statusi: queued -> running -> done | failed
(blocked_robots/skipped postavlja čovjek ili buduća pravila).
"""
import time
from datetime import timedelta
from urllib.parse import urlparse

from config.settings import Settings
from core.page_processor import ProlaznaDnsGreska, crawl_single_page
from utils.etika import USER_AGENT, EtikaPobiranja
from utils.url_tools import normalize_url

NOVA_STATISTIKA = {
    "stranice": 0, "stranice_ok": 0, "resursi": 0, "resursi_dedup": 0,
    "dokumenti": 0, "dokumenti_tekst": 0, "chunkovi": 0,
    "vanjske_poveznice": 0, "robots_blokirano": 0, "poddomene_u_red": 0,
    "aliasi": 0,
    "greske": 0, "disk_novi_bajtovi": 0,
}

# ADR 0122: jedina iznimka od bez-ponavljanja (ADR 0105) je
# prolazni DNS pad. Domena se odgađa na kraj reda, najviše
# 3 pokušaja ukupno unutar 15 minuta od prvog pada; zatim je
# greška završna. Bez beskrajnog čekanja i bez blokiranja reda.
DNS_MAX_POKUSAJA = 3
DNS_PROZOR = timedelta(minutes=15)
DNS_RAZMAK = timedelta(minutes=5)

# Round-robin domena (ADR 0130): velika domena nakon kvote stranica
# ili vremena vraca se na kraj reda, da zadani broj niti uvijek radi
# na razlicitim domenama i nijedna ne ceka veliku. Polite razmak
# 2 s/host ne mijenja se; stranice se ne pobiru dvaput (is_crawled).
ROUND_ROBIN_STRANICA = 200
ROUND_ROBIN_SEKUNDI = 600


def dns_odluka(dns_pokusaja_prije, prvi_pad, sada):
    """Odluka nakon prolaznog DNS pada (ADR 0122).

    Vraća (pokusaj, prvi_pad, rok, sljedeci_pokusaj, zavrsno).
    Pokušaji se ciljaju na +5 i +10 minuta od prvog pada, treći
    najkasnije na roku od 15 minuta. Ako red pokušaj pomakne
    iza roka, pad nakon roka završan je i prije trećeg pokušaja.
    """
    pokusaj = min(int(dns_pokusaja_prije or 0) + 1,
                  DNS_MAX_POKUSAJA)
    prvi_pad = prvi_pad or sada
    rok = prvi_pad + DNS_PROZOR
    if pokusaj >= DNS_MAX_POKUSAJA or sada >= rok:
        return pokusaj, prvi_pad, rok, None, True
    cilj = prvi_pad + DNS_RAZMAK * pokusaj
    sljedeci = min(max(cilj, sada + DNS_RAZMAK), rok)
    return pokusaj, prvi_pad, rok, sljedeci, False


def _spoji(settings):
    import psycopg
    return psycopg.connect(settings.database_url)


def stavi_u_red(conn, domena, naziv_vala, razine, kategorija="nepoznata",
                izvor="rucno", url=None, opis=None, prioritet=0):
    """Stvara (ili pronalazi) val i posao za domenu u statusu queued.

    Vraća (crawling_id, crawling_domain_id, je_li_novi_posao).
    """
    # Upisan smije biti i puni URL; u bazu ide goli host bez www.
    domena = domena.strip().lower()
    if "://" in domena:
        domena = domena.split("://", 1)[1]
    domena = domena.split("/")[0].split("?")[0].split("#")[0]
    domena = domena.split("@")[-1].split(":")[0].strip(".")
    if domena.startswith("www."):
        domena = domena[4:]
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO domains (domainname) VALUES (%s) "
            "ON CONFLICT (domainname) DO UPDATE SET domainname = EXCLUDED.domainname "
            "RETURNING id", (domena,))
        domain_id = cur.fetchone()[0]
        cur.execute(
            "SELECT id FROM domain_history WHERE domain_id = %s "
            "ORDER BY date_obtained DESC, id DESC LIMIT 1", (domain_id,))
        red = cur.fetchone()
        if red:
            domain_history_id = red[0]
        else:
            cur.execute(
                "INSERT INTO domain_history (domain_id, date_obtained) "
                "VALUES (%s, CURRENT_DATE) RETURNING id", (domain_id,))
            domain_history_id = cur.fetchone()[0]
        cur.execute("SELECT id FROM crawling WHERE name = %s ORDER BY id LIMIT 1",
                    (naziv_vala,))
        red = cur.fetchone()
        if red:
            crawling_id = red[0]
            cur.execute(
                # Pauza vlasnika se ne poništava dodavanjem domene (ADR 0017).
                "UPDATE crawling SET levels_crawling = %s, "
                "is_active = status <> 'paused', "
                "status = CASE WHEN status = 'paused' THEN 'paused' "
                "ELSE 'active' END, "
                "enddate = CASE WHEN status = 'paused' THEN enddate "
                "ELSE NULL END WHERE id = %s", (razine, crawling_id))
        else:
            cur.execute(
                "INSERT INTO crawling (name, description, startdate, "
                "levels_crawling, user_agent, is_active, status) VALUES "
                "(%s,%s,CURRENT_TIMESTAMP,%s,%s,TRUE,'active') RETURNING id",
                (naziv_vala, opis, razine, USER_AGENT))
            crawling_id = cur.fetchone()[0]
        realurl = normalize_url(url or f"https://www.{domena}/")
        # Normalizirani host bez www i poznati aliasi (ADR 0065):
        # ista domena ne ulazi dvaput u isto pobiranje.
        cur.execute(
            "SELECT cd.id, cd.status FROM crawling_domain cd "
            "WHERE cd.crawling_id = %s AND cd.alias_of_id IS NULL AND "
            "(cd.normalized_host = %s OR (cd.domain_history_id = %s "
            "AND cd.is_subdomain = FALSE)) "
            "UNION SELECT a.crawling_domain_id, 'alias' "
            "FROM crawling_domain_alias a WHERE a.crawling_id = %s "
            "AND a.alias_domain = %s ORDER BY 1 LIMIT 1",
            (crawling_id, domena, domain_history_id, crawling_id, domena))
        red = cur.fetchone()
        if red:
            conn.commit()
            return crawling_id, red[0], False
        cur.execute(
            "INSERT INTO crawling_domain (domain_history_id, crawling_id, "
            "realurl, normalized_host, domain_type, tld, status, source, "
            "priority, category_id) "
            "VALUES (%s,%s,%s,%s,'free_hr','hr','queued',%s,%s,"
            "(SELECT id FROM domain_category WHERE code = %s)) "
            "ON CONFLICT (crawling_id, normalized_host) "
            "WHERE alias_of_id IS NULL AND normalized_host IS NOT NULL "
            "DO NOTHING RETURNING id",
            (domain_history_id, crawling_id, realurl, domena, izvor,
             prioritet, kategorija))
        red = cur.fetchone()
        if not red:
            conn.commit()
            return crawling_id, None, False
        cd_id = red[0]
    conn.commit()
    return crawling_id, cd_id, True


def zabiljezi_dns_pad(conn, crawling_domain_id, worker_id, greska):
    """Zapiše prolazni DNS pad: odgoda na kraj reda ili završna
    greška (ADR 0122). Vraća dict s ishodom za statistiku.

    Prijelaz radi samo dok je posao running i u vlasništvu ovog
    workera; pauza/otkazivanje čovjeka ili nadzor zaglavljenih
    imaju prednost i ne prepisuju se.
    """
    poruka = str(greska.greska)[:1000]
    with conn.cursor() as cur:
        cur.execute(
            "SELECT status, locked_by, dns_attempts, "
            "dns_first_failed_at, CURRENT_TIMESTAMP "
            "FROM crawling_domain WHERE id = %s FOR UPDATE",
            (crawling_domain_id,))
        red = cur.fetchone()
        if not red or red[0] != "running" or red[1] != worker_id:
            conn.rollback()
            return {"zaustavljeno": "dns_pad_prekinut"}
        pokusaj, prvi_pad, rok, sljedeci, zavrsno = dns_odluka(
            red[2], red[3], red[4])
        if zavrsno:
            cur.execute(
                "UPDATE page SET is_crawled = TRUE, "
                "robots_allowed = TRUE, status_code = 999, "
                "remarks = %s, timestamp = CURRENT_TIMESTAMP "
                "WHERE id = %s",
                (f"Failed: {poruka[:200]}", greska.page_id))
            cur.execute(
                "UPDATE crawling_domain SET status = 'failed', "
                "enddate = CURRENT_TIMESTAMP, "
                "last_progress_at = CURRENT_TIMESTAMP, "
                "locked_by = NULL, locked_at = NULL, "
                "dns_attempts = %s, dns_first_failed_at = %s, "
                "dns_next_attempt_at = NULL, dns_last_error = %s, "
                "last_error = %s WHERE id = %s",
                (pokusaj, prvi_pad, poruka, poruka,
                 crawling_domain_id))
            ishod = {"zaustavljeno": "dns_zavrsna_greska",
                     "dns_pokusaj": pokusaj, "dns_rok": rok}
        else:
            cur.execute(
                "UPDATE page SET is_crawled = FALSE, "
                "robots_allowed = TRUE, status_code = NULL, "
                "remarks = %s, timestamp = CURRENT_TIMESTAMP "
                "WHERE id = %s",
                (f"DNS temporary failure, domain deferred "
                 f"(attempt {pokusaj}/{DNS_MAX_POKUSAJA}, ADR 0122): "
                 f"{poruka[:160]}", greska.page_id))
            cur.execute(
                "UPDATE crawling_domain SET status = 'queued', "
                "enddate = NULL, "
                "last_progress_at = CURRENT_TIMESTAMP, "
                "locked_by = NULL, locked_at = NULL, "
                "dns_attempts = %s, dns_first_failed_at = %s, "
                "dns_next_attempt_at = %s, dns_last_error = %s, "
                "last_error = %s, "
                "queue_order = nextval("
                "'crawling_domain_queue_order_seq') "
                "WHERE id = %s",
                (pokusaj, prvi_pad, sljedeci, poruka, poruka,
                 crawling_domain_id))
            ishod = {"zaustavljeno": "dns_odgodeno",
                     "dns_pokusaj": pokusaj,
                     "dns_sljedeci_pokusaj": sljedeci,
                     "dns_rok": rok}
    conn.commit()
    return ishod


def uzmi_posao(conn, worker_id, crawling_domain_id=None,
               zastarjelo_minuta=20, crawling_id=None,
               bez_poddomena=False):
    """Atomski uzima sljedeći posao iz reda (FOR UPDATE SKIP LOCKED).

    crawling_id ogranicava worker na jedan val; bez_poddomena preskace
    poslove nastale otkrivanjem poddomena (source='poddomena'), da val
    ne naraste nekontrolirano - poddomene cekaju u redu za odluku.

    Red je FIFO po pobiranju (ADR 0072): najstarije pobiranje
    prvo, novo pobiranje ide na kraj reda i ne preskace starija;
    unutar pobiranja prioritet pa redoslijed stvaranja posla.
    Posao u statusu 'running' bez napretka ne preuzima drugi worker:
    nadzor zaglavljenih ga zaustavlja kao završnu grešku bez ponovnog
    pokušaja (ADR 0105).

    Broj niti pobiranja (ADR 0097, crawling.thread_count) ograničava
    koliko domena istog pobiranja smije istodobno biti u tijeku;
    pobiranje na stropu preskače se i uzima se posao sljedećeg
    pobiranja (FIFO se ne blokira). Preuzimanje je serijalizirano
    advisory lockom da dva workera istodobno ne probiju strop.
    Izričiti crawling_domain_id (ručni posao operatera) strop ne
    primjenjuje.

    Domena odgođena zbog prolaznog DNS pada (ADR 0122) ne uzima
    se prije dns_next_attempt_at i ide na kraj reda
    (queue_order); ostale domene rade dalje bez čekanja.
    """
    with conn.cursor() as cur:
        if not crawling_domain_id:
            cur.execute(
                "SELECT pg_advisory_xact_lock("
                "hashtext('praprod-uzmi-posao'))")
        if crawling_domain_id:
            uvjet, parametri = "cd.id = %s AND cd.status IN ('queued','failed','paused')", \
                (crawling_domain_id,)
        else:
            uvjet, parametri = (
                "cd.status = 'queued' AND "
                "(cd.dns_next_attempt_at IS NULL OR "
                "cd.dns_next_attempt_at <= CURRENT_TIMESTAMP)"), ()
            if crawling_id:
                uvjet += " AND cd.crawling_id = %s"
                parametri += (crawling_id,)
            if bez_poddomena:
                uvjet += " AND COALESCE(cd.source, '') <> 'poddomena'"
            uvjet += " AND cd.alias_of_id IS NULL"
        cur.execute(
            ("UPDATE crawling_domain cd SET status = 'running', locked_by = %s, "
            "locked_at = CURRENT_TIMESTAMP, "
            "last_progress_at = CURRENT_TIMESTAMP, attempts = attempts + 1, "
            "startdate = COALESCE(cd.startdate, CURRENT_TIMESTAMP), "
            "enddate = NULL, "
            # Ručno pokretanje završne greške čovjekova je odluka i
            # resetira DNS brojač; automatski DNS retry ga čuva.
            "dns_attempts = CASE WHEN cd.status = 'failed' "
            "THEN 0 ELSE cd.dns_attempts END, "
            "dns_first_failed_at = CASE WHEN cd.status = 'failed' "
            "THEN NULL ELSE cd.dns_first_failed_at END, "
            "dns_next_attempt_at = CASE WHEN cd.status = 'failed' "
            "THEN NULL ELSE cd.dns_next_attempt_at END, "
            "dns_last_error = CASE WHEN cd.status = 'failed' "
            "THEN NULL ELSE cd.dns_last_error END, "
            "last_error = CASE WHEN cd.status <> 'failed' "
            "AND cd.dns_attempts > 0 THEN cd.last_error ELSE NULL END "
            "WHERE cd.id = (SELECT cd2.id FROM crawling_domain cd2 "
            "JOIN crawling c2 ON c2.id = cd2.crawling_id "
            f"WHERE c2.status = 'active' AND c2.job_crawl "
            f"AND {uvjet.replace('cd.', 'cd2.')} ")
            # Strop niti pobiranja (ADR 0097): svježe running poslovi
            # istog pobiranja moraju biti ispod thread_count. Kod
            # izričitog posla uvjet je tautologija (ručni override).
            + ("" if crawling_domain_id else
               "AND (SELECT count(*) FROM crawling_domain r "
               "WHERE r.crawling_id = cd2.crawling_id "
               "AND r.status = 'running') "
               "< c2.thread_count ")
            + "ORDER BY cd2.crawling_id, cd2.priority DESC, "
              "cd2.queue_order, cd2.id "
            "FOR UPDATE SKIP LOCKED LIMIT 1) "
            "RETURNING cd.id",
            (worker_id, *parametri))
        red = cur.fetchone()
    conn.commit()
    return red[0] if red else None


def pobiri_domenu(conn, crawling_domain_id, settings):
    """BFS pobiranje jedne domene iz reda; vraća statistiku."""
    pocetak = time.monotonic()
    statistika = dict(NOVA_STATISTIKA)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT cd.realurl, d.domainname, c.user_agent, c.levels_crawling, "
            "cd.crawling_id, cd.domain_history_id, cd.priority, "
            "cd.category_id, cd.domain_type, cd.tld, "
            "c.last_level_subdomains_only FROM crawling_domain cd "
            "JOIN domain_history dh ON dh.id = cd.domain_history_id "
            "JOIN domains d ON d.id = dh.domain_id "
            "JOIN crawling c ON c.id = cd.crawling_id WHERE cd.id = %s",
            (crawling_domain_id,))
        red = cur.fetchone()
        if not red:
            raise RuntimeError(f"crawling_domain {crawling_domain_id} ne postoji")
        (realurl, root_domain, user_agent, max_level, crawling_id, dh_id,
         priority, category_id, domain_type, tld,
         zadnja_samo_poddomene) = red
        realurl = normalize_url(realurl or f"https://www.{root_domain}/")
        user_agent = settings.user_agent or user_agent or USER_AGENT
        # Aliasi cijelog pobiranja (ADR 0040): poddomena aliasa
        # otkriva i sestrinske poddomene istog aliasa.
        cur.execute(
            "SELECT alias_domain FROM crawling_domain_alias "
            "WHERE crawling_id = %s", (crawling_id,))
        aliasi = {red[0] for red in cur.fetchall()}
        cur.execute(
            "INSERT INTO page (crawling_domain_id, url, parent_id, level, "
            "is_crawled) VALUES (%s,%s,NULL,1,FALSE) "
            "ON CONFLICT (crawling_domain_id, url) DO NOTHING",
            (crawling_domain_id, realurl))
    conn.commit()

    ctx = {
        "crawling_domain_id": crawling_domain_id,
        "crawling_id": crawling_id,
        "domain_history_id": dh_id,
        # Otkrivena poddomena nasljeđuje ove postavke (ADR 0039).
        "priority": priority,
        "category_id": category_id,
        "domain_type": domain_type,
        "tld": tld,
        "base_domain": urlparse(realurl).netloc,
        "aliasi": aliasi,
        "root_domain": root_domain,
        "max_level": max_level,
        "last_level_subdomains_only": bool(zadnja_samo_poddomene),
        "etika": EtikaPobiranja(min_razmak_s=settings.rate_limit_s,
                                user_agent=user_agent),
        "settings": settings,
        "user_agent": user_agent,
    }
    print(f"[+] Pobiranje {root_domain} ({realurl}), razine={max_level}, "
          f"razmak={settings.rate_limit_s}s/host, worker={settings.worker_id}",
          flush=True)
    zadnji_heartbeat = 0.0
    with conn.cursor() as cur:
        while True:
            # Upravljanje iz sučelja: pauza/otkazivanje posla ili vala
            cur.execute(
                "SELECT cd.status, c.status, cd.locked_by "
                "FROM crawling_domain cd "
                "JOIN crawling c ON c.id = cd.crawling_id WHERE cd.id = %s",
                (crawling_domain_id,))
            status_posla, status_vala, vlasnik = cur.fetchone()
            if vlasnik != settings.worker_id or status_posla == "failed":
                # Nadzor je zaglavljeni posao zaustavio kao završnu
                # grešku (ADR 0105); ovaj worker staje i ne dira ga.
                statistika["zaustavljeno"] = "zaglavljen_prekinut"
                print("[!] Posao je zaustavljen kao zaglavljen; "
                      "ovaj worker staje.", flush=True)
                break
            if status_posla in ("paused", "cancelled", "skipped") or status_vala == "paused":
                statistika["zaustavljeno"] = (
                    status_posla if status_posla in ("paused", "cancelled")
                    else "val_pauziran")
                if status_vala == "paused" and status_posla == "running":
                    cur.execute(
                        "UPDATE crawling_domain SET status = 'paused', "
                        "locked_by = NULL, locked_at = NULL WHERE id = %s",
                        (crawling_domain_id,))
                    conn.commit()
                print(f"[!] Posao zaustavljen iz sučelja: "
                      f"{statistika['zaustavljeno']}", flush=True)
                break
            if settings.max_pages and statistika["stranice"] >= settings.max_pages:
                print(f"[!] Dosegnut strop od {settings.max_pages} stranica.",
                      flush=True)
                break
            cur.execute(
                "SELECT id, url, level FROM page WHERE crawling_domain_id = %s "
                "AND is_crawled = FALSE ORDER BY level ASC, id ASC LIMIT 1",
                (crawling_domain_id,))
            cilj = cur.fetchone()
            if not cilj:
                break
            if (statistika["stranice"] >= ROUND_ROBIN_STRANICA
                    or time.monotonic() - pocetak >= ROUND_ROBIN_SEKUNDI):
                # Ima li drugih domena u redu ovog pobiranja? Ako ima,
                # ova ide na kraj reda (round-robin, ADR 0130); ako
                # nema, nastavlja do kraja bez vrtenja.
                cur.execute(
                    "SELECT count(*) FROM crawling_domain "
                    "WHERE crawling_id = %s AND status = 'queued' "
                    "AND alias_of_id IS NULL", (crawling_id,))
                if cur.fetchone()[0]:
                    cur.execute(
                        "UPDATE crawling_domain SET status = 'queued', "
                        "queue_order = nextval("
                        "'crawling_domain_queue_order_seq'), "
                        "locked_by = NULL, locked_at = NULL, "
                        "last_progress_at = CURRENT_TIMESTAMP "
                        "WHERE id = %s AND locked_by = %s",
                        (crawling_domain_id, settings.worker_id))
                    conn.commit()
                    statistika["zaustavljeno"] = "round_robin"
                    print(f"[+] Round-robin: {root_domain} na kraj reda "
                          f"nakon {statistika['stranice']} stranica.",
                          flush=True)
                    break
            try:
                crawl_single_page(conn, cur, ctx, cilj[0], cilj[1],
                                  cilj[2], statistika)
            except ProlaznaDnsGreska as e:
                # ADR 0122: domena ide na kraj reda ili je greška
                # završna nakon 3 pokušaja / 15 minuta.
                statistika.update(zabiljezi_dns_pad(
                    conn, crawling_domain_id, settings.worker_id, e))
                print(f"[!] DNS pad {root_domain}: "
                      f"{statistika['zaustavljeno']} "
                      f"(pokušaj {statistika.get('dns_pokusaj')}/"
                      f"{DNS_MAX_POKUSAJA})", flush=True)
                break
            # Heartbeat napretka (ADR 0073): nadzor po njemu razlikuje
            # dugo pobiranje koje radi od posla čiji je worker nestao.
            if time.monotonic() - zadnji_heartbeat >= 30:
                zadnji_heartbeat = time.monotonic()
                cur.execute(
                    "UPDATE crawling_domain "
                    "SET last_progress_at = CURRENT_TIMESTAMP "
                    "WHERE id = %s AND locked_by = %s",
                    (crawling_domain_id, settings.worker_id))
                conn.commit()
            if statistika["stranice"] % 10 == 0 and statistika["stranice"]:
                print(f"    stranice={statistika['stranice']} "
                      f"resursi={statistika['resursi']} "
                      f"dokumenti={statistika['dokumenti']} "
                      f"proslo={time.monotonic() - pocetak:.0f}s", flush=True)
    statistika["trajanje_s"] = round(time.monotonic() - pocetak, 1)
    statistika["crawling_domain_id"] = crawling_domain_id
    statistika["domena"] = root_domain
    return statistika


def run_worker(max_jobs=0, crawling_domain_id=None, settings=None,
               crawling_id=None, bez_poddomena=False):
    """Obrađuje poslove iz reda dok ih ima (ili do max_jobs)."""
    settings = settings or Settings.from_env()
    rezultati = []
    with _spoji(settings) as conn:
        while not max_jobs or len(rezultati) < max_jobs:
            cd_id = uzmi_posao(conn, settings.worker_id, crawling_domain_id,
                               crawling_id=crawling_id,
                               bez_poddomena=bez_poddomena)
            if cd_id is None:
                print("[+] Red je prazan.", flush=True)
                break
            try:
                statistika = pobiri_domenu(conn, cd_id, settings)
            except Exception as e:
                conn.rollback()
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE crawling_domain SET status = 'failed', "
                        "last_error = %s, locked_by = NULL, locked_at = NULL "
                        "WHERE id = %s AND locked_by = %s",
                        (str(e)[:1000], cd_id, settings.worker_id))
                conn.commit()
                print(f"[-] Posao {cd_id} pao: {e}", flush=True)
                rezultati.append({"crawling_domain_id": cd_id, "greska": str(e)})
                if crawling_domain_id:
                    break
                continue
            if statistika.get("zaustavljeno"):
                rezultati.append(statistika)
                if crawling_domain_id:
                    break
                continue
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE crawling_domain SET status = 'done', "
                    "enddate = CURRENT_TIMESTAMP, "
                    "last_progress_at = CURRENT_TIMESTAMP, "
                    "dns_next_attempt_at = NULL, "
                    "locked_by = NULL, locked_at = NULL "
                    "WHERE id = %s AND locked_by = %s",
                    (cd_id, settings.worker_id))
            conn.commit()
            print(f"[+] Gotovo {statistika}", flush=True)
            rezultati.append(statistika)
            if crawling_domain_id:
                break
    return rezultati


def run_trajan_worker(poll_s=10, settings=None, max_ciklusa=0,
                      spavaj=time.sleep, obradi=None):
    """Trajni worker: čeka poslove iz aktivnih pobiranja (ADR 0024).

    Posao se uzima istim putem kao jednokratni worker, pa vrijede sva
    pravila reda: samo pobiranja sa statusom 'active' i uključenom
    vrstom Pobiranje (job_crawl), pauza zaustavlja i posao u tijeku,
    razina je razina pobiranja. Kad je red prazan (npr. sve pauzirano),
    worker spava poll_s sekundi i provjerava ponovno, umjesto da se
    ugasi. max_ciklusa > 0 ograničava broj provjera (testovi).
    """
    settings = settings or Settings.from_env()
    if obradi is None:
        def obradi():
            return run_worker(max_jobs=1, settings=settings)
    print(f"[+] Trajni crawler worker {settings.worker_id}, "
          f"provjera reda svakih {poll_s} s.", flush=True)
    ciklusi = 0
    obradjeno = 0
    while not max_ciklusa or ciklusi < max_ciklusa:
        ciklusi += 1
        rezultati = obradi()
        if rezultati:
            obradjeno += len(rezultati)
        else:
            spavaj(poll_s)
    return obradjeno


def run_page_crawler(crawling_domain_id):
    """Sukladnost sa starim ulazom: pobiri točno taj posao iz reda."""
    return run_worker(max_jobs=1, crawling_domain_id=crawling_domain_id)
