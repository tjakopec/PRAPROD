"""Nadzor i samostalni oporavak sustava (ADR 0073).

Vlasnikova odluka: sustav se sam nastavlja kad zapne, bez čekanja
čovjeka ili AI agenta. Trajni worker svakih --poll-seconds:

1. Vraća u red poslove pobiranja domena koji su u statusu 'running',
   a nemaju napretka (last_progress_at, odnosno locked_at za poslove
   preuzete prije migracije 021) dulje od --prag-minuta. To se događa
   kad worker nestane usred posla (restart servisa pri deployu, pad
   procesa): posao inače ostaje 'running' bez vlasnika i pobiranje
   stoji. Posao koji je preuzet previše puta prelazi u 'failed' s
   razlogom, da se ne vrti u krug. Posao pauziranog pobiranja prelazi
   u 'paused', kao što bi ga crawler sam ostavio.
2. Ponovno pokreće pale praprod servise s dopuštenog popisa (workeri
   i tvrdnje), uz hlađenje po servisu da pokvaren servis ne ulazi u
   restart petlju. Stari jednokratni workeri poddomena namjerno se
   ne pokreću.

Svaka radnja bilježi se u upravljanje_log (actor 'nadzor-oporavak')
i u journal. Bez --trajni radi jednu provjeru i izlazi.
Okruženje: DATABASE_URL.
"""
import argparse
import json
import os
import subprocess
import sys
import time

DB = os.environ.get("DATABASE_URL",
                    "dbname=praprod_db user=praprod host=127.0.0.1")
PRAG_MINUTA = 20
MAX_POKUSAJA = 10
HLADJENJE_S = 600

# Servisi koje nadzor smije ponovno pokrenuti kad padnu. Template
# instance (praprod-crawler@13) pokrivaju se prefiksom.
DOPUSTENI_PREFIKSI = (
    "praprod-crawler@",
    "praprod-embedding@",
    "praprod-vision-ocr",
    "praprod-snimke",
    "praprod-lighthouse",
    "praprod-w3c",
    "praprod-tehnologije",
    "praprod-statistika-domene",
    "praprod-postkvantna",
    "praprod-dodatne-analize",
    "praprod-zavrsetak",
    "praprod-brisanje-datoteka",
    "praprod-upravljac-opterecenja",
    "praprod-tvrdnje",
)
# Stari jednokratni workeri vala poddomena: pali su namjerno i ne
# smiju se oživljavati.
ZABRANJENI_PREFIKSI = ("praprod-crawler-poddomene@",)


def _log(cur, action, entity_id, details):
    cur.execute(
        "INSERT INTO upravljanje_log (actor, action, entity, entity_id, "
        "details) VALUES (%s,%s,%s,%s,%s)",
        ("nadzor-oporavak", action, "crawling_domain", entity_id,
         json.dumps(details)))


def vrati_zaglavljene(conn, prag_minuta=PRAG_MINUTA,
                      max_pokusaja=MAX_POKUSAJA):
    """Vraća u red 'running' poslove bez napretka dulje od praga.

    Vraća popis radnji: dict s id, host, prijasnji_worker i novi_status.
    """
    radnje = []
    with conn.cursor() as cur:
        cur.execute(
            "SELECT cd.id, cd.crawling_id, cd.normalized_host, "
            "cd.locked_by, cd.attempts, c.status "
            "FROM crawling_domain cd "
            "JOIN crawling c ON c.id = cd.crawling_id "
            "WHERE cd.status = 'running' "
            "AND COALESCE(cd.last_progress_at, cd.locked_at) "
            "    < CURRENT_TIMESTAMP - (%s || ' minutes')::interval "
            "ORDER BY cd.id FOR UPDATE OF cd SKIP LOCKED",
            (str(prag_minuta),))
        zaglavljeni = cur.fetchall()
        for cd_id, crawling_id, host, worker, attempts, status_pobiranja \
                in zaglavljeni:
            if status_pobiranja == "paused":
                novi = "paused"
                razlog = ("nadzor: worker nestao, pobiranje je "
                          "pauzirano pa posao čeka pauziran")
            elif attempts >= max_pokusaja:
                novi = "failed"
                razlog = (f"nadzor: posao bez napretka više od "
                          f"{prag_minuta} min i {attempts} pokušaja; "
                          f"zadnji worker {worker}")
            else:
                novi = "queued"
                razlog = (f"nadzor: posao bez napretka više od "
                          f"{prag_minuta} min, vraćen u red; "
                          f"prijašnji worker {worker}")
            cur.execute(
                "UPDATE crawling_domain SET status = %s, "
                "locked_by = NULL, locked_at = NULL, last_error = %s, "
                "enddate = CASE WHEN %s = 'failed' "
                "THEN CURRENT_TIMESTAMP ELSE enddate END "
                "WHERE id = %s",
                (novi, razlog, novi, cd_id))
            _log(cur, f"watchdog:{novi}", cd_id, {
                "crawling_id": crawling_id, "host": host,
                "prijasnji_worker": worker, "attempts": attempts,
                "prag_minuta": prag_minuta})
            radnje.append({"id": cd_id, "crawling_id": crawling_id,
                           "host": host, "prijasnji_worker": worker,
                           "novi_status": novi})
    conn.commit()
    return radnje


def pali_servisi(run=subprocess.run):
    """Pali praprod servisi s dopuštenog popisa."""
    izlaz = run(["systemctl", "list-units", "praprod-*",
                 "--state=failed", "--no-legend", "--plain"],
                capture_output=True, text=True, timeout=30)
    servisi = []
    for red in izlaz.stdout.splitlines():
        dijelovi = red.split()
        if not dijelovi:
            continue
        servis = dijelovi[0]
        if servis.startswith(ZABRANJENI_PREFIKSI):
            continue
        if servis.startswith(DOPUSTENI_PREFIKSI):
            servisi.append(servis)
    return servisi


def ponovno_pokreni(servisi, zadnji_restart, sada=None,
                    hladjenje_s=HLADJENJE_S, run=subprocess.run):
    """Restart palih servisa uz hlađenje; vraća pokrenute servise."""
    sada = time.monotonic() if sada is None else sada
    pokrenuti = []
    for servis in servisi:
        if sada - zadnji_restart.get(servis, -hladjenje_s) < hladjenje_s:
            continue
        zadnji_restart[servis] = sada
        run(["systemctl", "restart", servis],
            capture_output=True, text=True, timeout=120)
        pokrenuti.append(servis)
    return pokrenuti


def provjeri(conn, zadnji_restart, prag_minuta=PRAG_MINUTA):
    radnje = vrati_zaglavljene(conn, prag_minuta=prag_minuta)
    for r in radnje:
        print(f"nadzor: domena {r['host']} (posao {r['id']}, "
              f"pobiranje {r['crawling_id']}) bez napretka, "
              f"prijašnji worker {r['prijasnji_worker']} "
              f"-> {r['novi_status']}", flush=True)
    try:
        pokrenuti = ponovno_pokreni(pali_servisi(), zadnji_restart)
    except Exception as e:  # systemctl nedostupan ne ruši provjeru baze
        print(f"nadzor: provjera servisa nije uspjela: {e}", flush=True)
        pokrenuti = []
    for servis in pokrenuti:
        print(f"nadzor: ponovno pokrenut pali servis {servis}",
              flush=True)
    return radnje, pokrenuti


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--trajni", action="store_true",
                        help="trajni worker: provjerava u krug (ADR 0073)")
    parser.add_argument("--poll-seconds", type=int, default=60,
                        help="razmak provjera trajnog workera")
    parser.add_argument("--prag-minuta", type=int, default=PRAG_MINUTA,
                        help="minute bez napretka prije vraćanja u red")
    args = parser.parse_args()
    import psycopg
    zadnji_restart = {}
    while True:
        try:
            with psycopg.connect(DB) as conn:
                provjeri(conn, zadnji_restart,
                         prag_minuta=args.prag_minuta)
        except Exception as e:  # worker ne smije pasti zbog jedne provjere
            print(f"greška nadzora: {e}", flush=True)
            if not args.trajni:
                raise
        if not args.trajni:
            return
        time.sleep(max(5, args.poll_seconds))


if __name__ == "__main__":
    main()
