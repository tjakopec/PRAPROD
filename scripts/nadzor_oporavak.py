"""Nadzor zaglavljenih poslova (ADR 0105).

Jedini kontinuirani posao na razini sustava. Svakih --poll-seconds
provjerava poslove u tijeku koji imaju heartbeat/napredak:

- pobiranje domena (`crawling_domain.last_progress_at`),
- snimke i Lighthouse (`page_job.heartbeat_at`),
- embedding (`embedding_job.heartbeat_at`).

Posao bez napretka dulje od --prag-minuta zaustavlja se kao završna
greška (`failed`) s razlogom da je bio zaglavljen i prekinut bez
ponovnog pokušaja. Ne vraća se u red, ne pokreće se ponovno i nadzor
ne restartira servise. Ljudi u analizi odlučuju što dalje s takvim
poslom (novo pobiranje ili izričita ručna radnja gdje sučelje to
dopušta).

Svaka radnja bilježi se u upravljanje_log (actor
'nadzor-zaglavljeni') i u journal. Bez --trajni radi jednu provjeru
i izlazi. Okruženje: DATABASE_URL.
"""
import argparse
import json
import os
import time

DB = os.environ.get("DATABASE_URL",
                    "dbname=praprod_db user=praprod host=127.0.0.1")
PRAG_MINUTA = 20


def _log(cur, action, entity, entity_id, details):
    cur.execute(
        "INSERT INTO upravljanje_log (actor, action, entity, entity_id, "
        "details) VALUES (%s,%s,%s,%s,%s)",
        ("nadzor-zaglavljeni", action, entity, entity_id,
         json.dumps(details, ensure_ascii=False)))


def _razlog(prag_minuta, worker=None):
    razlog = (f"zaglavljen: posao bez napretka više od {prag_minuta} "
              "min, prekinut bez ponovnog pokušaja")
    if worker:
        razlog += f"; zadnji worker {worker}"
    return razlog


def zaustavi_zaglavljene(conn, prag_minuta=PRAG_MINUTA):
    """Zaustavi zaglavljene poslove kao završne greške, bez retryja.

    Vraća popis radnji s vrstom, id-jem, pobiranjem i novim statusom.
    Pauzirano pobiranje se ne dira: pauza je čovjekova odluka, a ne
    zaglavljivanje.
    """
    radnje = []
    with conn.cursor() as cur:
        cur.execute(
            "SELECT cd.id, cd.crawling_id, cd.normalized_host, "
            "cd.locked_by, cd.attempts "
            "FROM crawling_domain cd "
            "JOIN crawling c ON c.id = cd.crawling_id "
            "WHERE cd.status = 'running' AND c.status = 'active' "
            "AND COALESCE(cd.last_progress_at, cd.locked_at) "
            "    < CURRENT_TIMESTAMP - (%s || ' minutes')::interval "
            "ORDER BY cd.id FOR UPDATE OF cd SKIP LOCKED",
            (str(prag_minuta),))
        for cd_id, crawling_id, host, worker, attempts in cur.fetchall():
            razlog = _razlog(prag_minuta, worker)
            cur.execute(
                "UPDATE crawling_domain SET status = 'failed', "
                "locked_by = NULL, locked_at = NULL, last_error = %s, "
                "enddate = CURRENT_TIMESTAMP "
                "WHERE id = %s AND status = 'running'",
                (razlog, cd_id))
            if not cur.rowcount:
                continue
            _log(cur, "zaglavljen:failed", "crawling_domain", cd_id, {
                "crawling_id": crawling_id, "host": host,
                "prijasnji_worker": worker, "attempts": attempts,
                "prag_minuta": prag_minuta, "razlog": razlog})
            radnje.append({"vrsta": "pobiranje", "id": cd_id,
                           "crawling_id": crawling_id, "host": host,
                           "prijasnji_worker": worker,
                           "novi_status": "failed"})

        cur.execute(
            "SELECT j.id, j.crawling_id, j.kind, j.attempts, p.url "
            "FROM page_job j "
            "JOIN page p ON p.id = j.page_id "
            "JOIN crawling c ON c.id = j.crawling_id "
            "WHERE j.status = 'running' "
            "AND c.status NOT IN ('paused','draft') "
            "AND COALESCE(j.heartbeat_at, j.updated_at) "
            "    < CURRENT_TIMESTAMP - (%s || ' minutes')::interval "
            "ORDER BY j.id FOR UPDATE OF j SKIP LOCKED",
            (str(prag_minuta),))
        for job_id, crawling_id, kind, attempts, url in cur.fetchall():
            razlog = _razlog(prag_minuta)
            cur.execute(
                "UPDATE page_job SET status = 'failed', "
                "last_error = %s, heartbeat_at = NULL, "
                "updated_at = CURRENT_TIMESTAMP "
                "WHERE id = %s AND status = 'running'",
                (razlog, job_id))
            if not cur.rowcount:
                continue
            _log(cur, "zaglavljen:failed", "page_job", job_id, {
                "crawling_id": crawling_id, "kind": kind, "url": url,
                "attempts": attempts, "prag_minuta": prag_minuta,
                "razlog": razlog})
            radnje.append({"vrsta": kind, "id": job_id,
                           "crawling_id": crawling_id, "host": url,
                           "prijasnji_worker": None,
                           "novi_status": "failed"})

        cur.execute(
            "SELECT j.id, j.crawling_id, j.attempts, j.text_chunk_id "
            "FROM embedding_job j "
            "JOIN crawling c ON c.id = j.crawling_id "
            "WHERE j.status = 'running' "
            "AND c.status NOT IN ('paused','draft') "
            "AND COALESCE(j.heartbeat_at, j.updated_at) "
            "    < CURRENT_TIMESTAMP - (%s || ' minutes')::interval "
            "ORDER BY j.id FOR UPDATE OF j SKIP LOCKED",
            (str(prag_minuta),))
        for job_id, crawling_id, attempts, chunk_id in cur.fetchall():
            razlog = _razlog(prag_minuta)
            cur.execute(
                "UPDATE embedding_job SET status = 'failed', "
                "last_error = %s, heartbeat_at = NULL, "
                "updated_at = CURRENT_TIMESTAMP "
                "WHERE id = %s AND status = 'running'",
                (razlog, job_id))
            if not cur.rowcount:
                continue
            _log(cur, "zaglavljen:failed", "embedding_job", job_id, {
                "crawling_id": crawling_id,
                "text_chunk_id": chunk_id, "attempts": attempts,
                "prag_minuta": prag_minuta, "razlog": razlog})
            radnje.append({"vrsta": "embedding", "id": job_id,
                           "crawling_id": crawling_id,
                           "host": f"chunk {chunk_id}",
                           "prijasnji_worker": None,
                           "novi_status": "failed"})
    conn.commit()
    return radnje


# Staro ime zadržano samo kao uvozna sukladnost; ponašanje je novo
# (zaustavljanje, ne vraćanje u red).
vrati_zaglavljene = zaustavi_zaglavljene


def provjeri(conn, prag_minuta=PRAG_MINUTA):
    radnje = zaustavi_zaglavljene(conn, prag_minuta=prag_minuta)
    for r in radnje:
        print(f"nadzor: {r['vrsta']} posao {r['id']} "
              f"(pobiranje {r['crawling_id']}, {r['host']}) "
              "zaglavljen, prekinut bez ponovnog pokušaja",
              flush=True)
    return radnje


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--trajni", action="store_true",
                        help="trajni nadzor zaglavljenih poslova "
                             "(ADR 0105)")
    parser.add_argument("--poll-seconds", type=int, default=60,
                        help="razmak provjera nadzora")
    parser.add_argument("--prag-minuta", type=int, default=PRAG_MINUTA,
                        help="minute bez napretka prije zaustavljanja")
    args = parser.parse_args()
    import psycopg
    while True:
        try:
            with psycopg.connect(DB) as conn:
                provjeri(conn, prag_minuta=args.prag_minuta)
        except Exception as e:
            print(f"greška nadzora: {e}", flush=True)
            if not args.trajni:
                raise
        if not args.trajni:
            return
        time.sleep(max(5, args.poll_seconds))


if __name__ == "__main__":
    main()
