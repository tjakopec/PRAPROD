"""Povezivanje dnevnog pulsa s tablicama pobiranja (korak 5).

Dnevni puls pocetnih stranica (praprod_snapshot, arhiva po danu) vodi se
i u istim tablicama kao pobiranje: val 'Dnevni puls' (razina 1) ->
crawling_domain po domeni -> page pocetne stranice (trenutno stanje).
Snimke i Lighthouse rezultati dobivaju page_id FK, ocjene se upisuju i
u page_lighthouse_result, a putanja snimke u page.screenshot_path.
Idempotentno; pokrece se nakon snapshot.py / snimke.py / lighthouse.py
(snapshot.py ga poziva sam na kraju).

Primjer (ffosai):
  set -a; . /etc/praprod/praprod.env; set +a
  /opt/praprod/venv/bin/python scripts/povezi_puls.py
"""
import json
import os
import sys

VAL = "Dnevni puls"
INDIKATORI = ("performance", "accessibility", "best_practices", "seo")


def _val_id(cur):
    cur.execute("SELECT id FROM crawling WHERE name = %s ORDER BY id LIMIT 1",
                (VAL,))
    red = cur.fetchone()
    if red:
        return red[0]
    cur.execute(
        "INSERT INTO crawling (name, description, startdate, "
        "levels_crawling, is_active, status) VALUES (%s,%s,"
        "CURRENT_TIMESTAMP,1,TRUE,'active') RETURNING id",
        (VAL, "Dnevni puls pocetnih stranica uzorka (razina 1)"))
    return cur.fetchone()[0]


def povezi(conn):
    """Povezuje najnoviji snapshot svake domene; vraca statistiku."""
    statistika = {"domena": 0, "stranica": 0, "snapshot_povezano": 0,
                  "snimki_povezano": 0, "lighthouse_povezano": 0,
                  "lighthouse_ocjena": 0}
    with conn.cursor() as cur:
        val_id = _val_id(cur)
        cur.execute(
            "SELECT DISTINCT ON (domena) id, domena, kategorija, url, "
            "status, naslov, opis, jezik, sadrzaj_hash, tekst_anon, "
            "robots_dopusteno FROM praprod_snapshot "
            "ORDER BY domena, ts DESC, id DESC")
        snapshotovi = cur.fetchall()
        for (snap_id, domena, kategorija, url, status, naslov, opis,
             jezik, hash_, tekst, robots) in snapshotovi:
            cur.execute(
                "INSERT INTO domains (domainname, source) VALUES (%s,'puls') "
                "ON CONFLICT (domainname) DO UPDATE SET domainname = "
                "EXCLUDED.domainname RETURNING id", (domena,))
            domain_id = cur.fetchone()[0]
            cur.execute(
                "SELECT id FROM domain_history WHERE domain_id = %s "
                "ORDER BY date_obtained DESC, id DESC LIMIT 1", (domain_id,))
            red = cur.fetchone()
            if red:
                dh_id = red[0]
            else:
                cur.execute(
                    "INSERT INTO domain_history (domain_id, date_obtained) "
                    "VALUES (%s, CURRENT_DATE) RETURNING id", (domain_id,))
                dh_id = cur.fetchone()[0]
            cur.execute(
                "SELECT id FROM crawling_domain WHERE crawling_id = %s "
                "AND domain_history_id = %s AND is_subdomain = FALSE "
                "ORDER BY id LIMIT 1", (val_id, dh_id))
            red = cur.fetchone()
            if red:
                cd_id = red[0]
                cur.execute(
                    "UPDATE crawling_domain SET realurl = %s, "
                    "status = 'done', enddate = CURRENT_TIMESTAMP "
                    "WHERE id = %s", (url, cd_id))
            else:
                cur.execute(
                    "INSERT INTO crawling_domain (domain_history_id, "
                    "crawling_id, realurl, domain_type, tld, status, source, "
                    "category_id) VALUES (%s,%s,%s,'free_hr','hr','done',"
                    "'puls',(SELECT id FROM domain_category "
                    "WHERE code = %s)) RETURNING id",
                    (dh_id, val_id, url, kategorija or "nepoznata"))
                cd_id = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO page (crawling_domain_id, url, level, "
                "is_crawled, timestamp, status_code, textcontent_clean, "
                "gdpr_anonymized, text_hash_sha256, title, "
                "meta_description, lang, robots_allowed) VALUES "
                "(%s,%s,1,TRUE,CURRENT_TIMESTAMP,%s,%s,TRUE,%s,%s,%s,%s,%s) "
                "ON CONFLICT (crawling_domain_id, url) DO UPDATE SET "
                "timestamp = CURRENT_TIMESTAMP, "
                "status_code = EXCLUDED.status_code, "
                "textcontent_clean = EXCLUDED.textcontent_clean, "
                "text_hash_sha256 = EXCLUDED.text_hash_sha256, "
                "title = EXCLUDED.title, "
                "meta_description = EXCLUDED.meta_description, "
                "lang = EXCLUDED.lang, "
                "robots_allowed = EXCLUDED.robots_allowed RETURNING id",
                (cd_id, url, status, tekst, hash_, naslov, opis, jezik,
                 robots))
            page_id = cur.fetchone()[0]
            cur.execute("UPDATE praprod_snapshot SET page_id = %s "
                        "WHERE id = %s", (page_id, snap_id))
            statistika["snapshot_povezano"] += cur.rowcount
            cur.execute(
                "UPDATE praprod_snimka SET page_id = %s WHERE domena = %s "
                "AND (page_id IS NULL OR page_id <> %s)",
                (page_id, domena, page_id))
            statistika["snimki_povezano"] += cur.rowcount
            cur.execute(
                "UPDATE page SET screenshot_path = (SELECT datoteka FROM "
                "praprod_snimka WHERE domena = %s AND status = 'ok' "
                "ORDER BY ts DESC LIMIT 1) WHERE id = %s",
                (domena, page_id))
            cur.execute(
                "UPDATE praprod_lighthouse SET page_id = %s "
                "WHERE domena = %s AND (page_id IS NULL OR page_id <> %s)",
                (page_id, domena, page_id))
            statistika["lighthouse_povezano"] += cur.rowcount
            # Ocjene u page_lighthouse_result (sifrarnik indikatora)
            cur.execute(
                "SELECT performance, accessibility, best_practices, seo "
                "FROM praprod_lighthouse WHERE domena = %s "
                "AND status = 'ok' ORDER BY ts DESC LIMIT 1", (domena,))
            ocjene = cur.fetchone()
            if ocjene:
                for naziv, ocjena in zip(INDIKATORI, ocjene):
                    if ocjena is None:
                        continue
                    cur.execute(
                        "INSERT INTO lighthouse_indicator "
                        "(lighthouse_category_id, name) VALUES "
                        "((SELECT id FROM lighthouse_category WHERE name = %s),"
                        " %s) ON CONFLICT DO NOTHING",
                        (naziv.replace("_", "-"), naziv))
                    cur.execute(
                        "SELECT id FROM lighthouse_indicator WHERE name = %s",
                        (naziv,))
                    indikator_id = cur.fetchone()[0]
                    cur.execute(
                        "DELETE FROM page_lighthouse_result WHERE "
                        "page_id = %s AND lighthouse_indicator_id = %s",
                        (page_id, indikator_id))
                    cur.execute(
                        "INSERT INTO page_lighthouse_result (page_id, "
                        "lighthouse_indicator_id, score) VALUES (%s,%s,%s)",
                        (page_id, indikator_id, ocjena / 100))  # shema: 0-1
                    statistika["lighthouse_ocjena"] += 1
            statistika["domena"] += 1
            statistika["stranica"] += 1
    conn.commit()
    return statistika


def main():
    import psycopg
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        statistika = povezi(conn)
    print(json.dumps(statistika, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
