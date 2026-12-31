"""Veličina kao metapodatak i brisanje datoteka nakon obrade (ADR 0043).

Baza s metapodacima je relevantna: putanja, veličina i hash ostaju u
bazi, a fizičke datoteke dokumenata, stranica i resursa brišu se kad je
pobiranje završeno i sve uključene obrade gotove (embedding, OCR/vision,
tvrdnje, te tehnologije i W3C jer čitaju HTML/CSS s diska). Slike i
snimke zaslona nikad se ne brišu. Naznaka u bazi je file_deleted_at.

Trajni worker (servis praprod-brisanje-datoteka) provjerava svakih
60 sekundi i usput retroaktivno dopunjava veličine s diska i iz
Content-Length zaglavlja. Jednokratno: --jednom.
"""
import argparse
import json
import os
import time

PODACI_DIR = os.environ.get("PODACI_DIR", "/opt/praprod/podaci")
SLIKOVNE_EKSTENZIJE = {"jpg", "jpeg", "png", "gif", "webp", "svg",
                       "bmp", "tif", "tiff", "ico", "avif"}

# Uvjet spremnosti pobiranja za brisanje datoteka (ADR 0043).
SQL_SPREMNA = """
SELECT c.id, c.name FROM crawling c
WHERE c.status = 'done'
  AND (c.claims_generated_at IS NOT NULL
       OR EXISTS (SELECT 1 FROM claim cl WHERE cl.crawling_id = c.id))
  AND (NOT c.job_embedding OR NOT EXISTS (
        SELECT 1 FROM text_chunk tc
        LEFT JOIN page p ON p.id = tc.page_id
        LEFT JOIN document_text dt ON dt.id = tc.document_text_id
        LEFT JOIN page_resource r ON r.id = dt.page_resource_id
        JOIN crawling_domain cd
          ON cd.id = coalesce(p.crawling_domain_id, r.crawling_domain_id)
        WHERE cd.crawling_id = c.id AND tc.embedding IS NULL))
  AND (NOT c.job_ocr OR NOT EXISTS (
        SELECT 1 FROM page_resource pr
        JOIN crawling_domain cd ON cd.id = pr.crawling_domain_id
        WHERE cd.crawling_id = c.id
          AND (pr.is_document
               OR (pr.mime_type LIKE 'image/%%'
                   AND coalesce(pr.file_size_bytes, 0) > 20000))
          AND NOT EXISTS (SELECT 1 FROM document_text dt
                          WHERE dt.page_resource_id = pr.id
                            AND dt.status = 'done'
                            AND coalesce(dt.char_count, 0) > 20)
          AND coalesce(pr.ocr_status, '') NOT IN ('ok', 'bez-teksta', 'nedostupno')))
  AND (NOT c.job_technologies OR NOT EXISTS (
        SELECT 1 FROM crawling_domain cd
        WHERE cd.crawling_id = c.id AND cd.status = 'done'
          AND (cd.technologies_checked_at IS NULL
               OR cd.technologies_checked_at < cd.enddate)))
  AND (NOT c.job_w3c OR NOT EXISTS (
        SELECT 1 FROM page p
        JOIN crawling_domain cd ON cd.id = p.crawling_domain_id
        WHERE cd.crawling_id = c.id AND p.status_code = 200
          AND p.html_local_path IS NOT NULL AND p.file_deleted_at IS NULL
          AND (c.w3c_scope = 'sve' OR p.level = 1)
          AND NOT EXISTS (SELECT 1 FROM page_w3c_result w
                          WHERE w.page_id = p.id)))
ORDER BY c.id
"""


def je_slika(resource_type, mime_type, file_type):
    """Slika se nikad ne briše (odluka vlasnika, ADR 0043)."""
    if (resource_type or "").lower() == "image":
        return True
    if (mime_type or "").lower().startswith("image/"):
        return True
    return (file_type or "").lower().lstrip(".") in SLIKOVNE_EKSTENZIJE


def sigurna_putanja(putanja, baza=None):
    """Puna putanja ispod PODACI_DIR ili None; snimke se ne diraju."""
    if not putanja:
        return None
    baza_real = os.path.realpath(baza or PODACI_DIR)
    puna = os.path.realpath(os.path.join(baza_real, putanja))
    return puna if puna.startswith(baza_real + os.sep) else None


def _spoji():
    import psycopg
    return psycopg.connect(os.environ["DATABASE_URL"])


def dopuni_velicine(conn, limit=1000):
    """Retroaktivna veličina: iz drugog stupca, zaglavlja i s diska."""
    statistika = {"resursi": 0, "stranice": 0, "dokumenti": 0}
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE page_resource SET file_size_bytes = content_length_bytes "
            "WHERE file_size_bytes IS NULL "
            "AND content_length_bytes IS NOT NULL")
        statistika["resursi"] += cur.rowcount
        cur.execute(
            "UPDATE page_resource SET content_length_bytes = file_size_bytes "
            "WHERE content_length_bytes IS NULL "
            "AND file_size_bytes IS NOT NULL")
        cur.execute(
            "UPDATE page_resource r SET file_size_bytes = v.velicina, "
            "content_length_bytes = v.velicina FROM ("
            " SELECT id, max((value)::bigint) AS velicina"
            " FROM page_resource, LATERAL jsonb_each_text("
            "   coalesce(response_headers_jsonb, '{}'::jsonb))"
            " WHERE file_size_bytes IS NULL AND lower(key) = 'content-length'"
            "   AND value ~ '^[0-9]+$' GROUP BY id) v "
            "WHERE r.id = v.id AND r.file_size_bytes IS NULL")
        statistika["resursi"] += cur.rowcount
        cur.execute(
            "UPDATE document_text SET char_count = length(extracted_text) "
            "WHERE char_count IS NULL AND extracted_text IS NOT NULL")
        statistika["dokumenti"] += cur.rowcount
        cur.execute(
            "SELECT id, html_local_path FROM page "
            "WHERE html_bytes IS NULL AND html_local_path IS NOT NULL "
            "LIMIT %s", (limit,))
        stranice = cur.fetchall()
        cur.execute(
            "SELECT id, local_path FROM page_resource "
            "WHERE file_size_bytes IS NULL AND local_path IS NOT NULL "
            "LIMIT %s", (limit,))
        resursi = cur.fetchall()
    for tablica, stupac, redovi, kljuc in (
            ("page", "html_bytes", stranice, "stranice"),
            ("page_resource", "file_size_bytes", resursi, "resursi")):
        for red_id, putanja in redovi:
            puna = sigurna_putanja(putanja)
            if not puna or not os.path.isfile(puna):
                continue
            velicina = os.path.getsize(puna)
            with conn.cursor() as cur:
                if tablica == "page_resource":
                    cur.execute(
                        "UPDATE page_resource SET file_size_bytes = %s, "
                        "content_length_bytes = coalesce("
                        "content_length_bytes, %s) WHERE id = %s "
                        "AND file_size_bytes IS NULL",
                        (velicina, velicina, red_id))
                else:
                    cur.execute(
                        f"UPDATE {tablica} SET {stupac} = %s WHERE id = %s "
                        f"AND {stupac} IS NULL", (velicina, red_id))
                statistika[kljuc] += cur.rowcount
    conn.commit()
    return statistika


def _preostale_reference(cur, putanje):
    """Putanje koje još referencira neobrisan zapis, slika ili snimka."""
    preostale = set()
    if not putanje:
        return preostale
    popis = list(putanje)
    for sql in (
            "SELECT html_local_path FROM page WHERE file_deleted_at IS NULL "
            "AND html_local_path = ANY(%s)",
            "SELECT local_path FROM page_resource "
            "WHERE file_deleted_at IS NULL AND local_path = ANY(%s)",
            "SELECT screenshot_path FROM page "
            "WHERE screenshot_path = ANY(%s)",
            "SELECT datoteka FROM praprod_snimka WHERE datoteka = ANY(%s)"):
        cur.execute(sql, (popis,))
        preostale |= {r[0] for r in cur.fetchall() if r[0]}
    return preostale


def _ukloni_fizicki(putanje):
    obrisano = bajtova = 0
    for putanja in putanje:
        puna = sigurna_putanja(putanja)
        if not puna:
            continue
        try:
            velicina = os.path.getsize(puna)
            os.remove(puna)
            obrisano += 1
            bajtova += velicina
        except FileNotFoundError:
            pass
        except OSError as e:
            print(f"  brisanje {putanja}: {e}", flush=True)
    return obrisano, bajtova


def pocisti_oznacene(conn):
    """Fizički ukloni označene datoteke bez preostale reference.

    Pokriva i prekid workera između označavanja i uklanjanja.
    """
    with conn.cursor() as cur:
        cur.execute(
            "SELECT DISTINCT html_local_path FROM page "
            "WHERE file_deleted_at IS NOT NULL "
            "AND html_local_path IS NOT NULL")
        putanje = {r[0] for r in cur.fetchall()}
        cur.execute(
            "SELECT DISTINCT local_path FROM page_resource "
            "WHERE file_deleted_at IS NOT NULL AND local_path IS NOT NULL")
        putanje |= {r[0] for r in cur.fetchall()}
        putanje -= _preostale_reference(cur, putanje)
    return _ukloni_fizicki(putanje)


def obrisi_pobiranje(conn, crawling_id, naziv=""):
    """Označi i obriši datoteke jednog spremnog pobiranja (bez slika)."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT p.id, p.html_local_path, p.html_bytes FROM page p "
            "JOIN crawling_domain cd ON cd.id = p.crawling_domain_id "
            "WHERE cd.crawling_id = %s AND p.html_local_path IS NOT NULL "
            "AND p.file_deleted_at IS NULL", (crawling_id,))
        stranice = cur.fetchall()
        cur.execute(
            "SELECT r.id, r.local_path, r.file_size_bytes, "
            "r.resource_type, r.mime_type, r.file_type "
            "FROM page_resource r "
            "JOIN crawling_domain cd ON cd.id = r.crawling_domain_id "
            "WHERE cd.crawling_id = %s AND r.local_path IS NOT NULL "
            "AND r.file_deleted_at IS NULL", (crawling_id,))
        resursi = [r for r in cur.fetchall()
                   if not je_slika(r[3], r[4], r[5])]
        if not stranice and not resursi:
            return {"pobiranje": crawling_id, "stranice": 0, "resursi": 0,
                    "datoteke": 0, "bajtovi": 0}
        if stranice:
            cur.execute(
                "UPDATE page SET file_deleted_at = CURRENT_TIMESTAMP "
                "WHERE id = ANY(%s)", ([r[0] for r in stranice],))
        if resursi:
            cur.execute(
                "UPDATE page_resource SET file_deleted_at = CURRENT_TIMESTAMP "
                "WHERE id = ANY(%s)", ([r[0] for r in resursi],))
        putanje = {r[1] for r in stranice} | {r[1] for r in resursi}
        putanje -= _preostale_reference(cur, putanje)
        cur.execute(
            "INSERT INTO upravljanje_log "
            "(actor, action, entity, entity_id, details) "
            "VALUES ('sustav', 'brisanje_datoteka', 'crawling', %s, %s)",
            (crawling_id, json.dumps({
                "name": naziv, "stranice": len(stranice),
                "resursi": len(resursi), "datoteke": len(putanje)})))
    conn.commit()
    datoteke, bajtovi = _ukloni_fizicki(putanje)
    return {"pobiranje": crawling_id, "stranice": len(stranice),
            "resursi": len(resursi), "datoteke": datoteke,
            "bajtovi": bajtovi}


def jedan_ciklus(conn=None):
    vlastita = conn is None
    conn = conn or _spoji()
    try:
        velicine = dopuni_velicine(conn)
        with conn.cursor() as cur:
            cur.execute(SQL_SPREMNA)
            spremna = cur.fetchall()
        rezultati = [obrisi_pobiranje(conn, cid, naziv)
                     for cid, naziv in spremna]
        datoteke, bajtovi = pocisti_oznacene(conn)
        ukupno = {
            "velicine": velicine,
            "pobiranja": len(rezultati),
            "stranice": sum(r["stranice"] for r in rezultati),
            "resursi": sum(r["resursi"] for r in rezultati),
            "datoteke": sum(r["datoteke"] for r in rezultati) + datoteke,
            "bajtovi": sum(r["bajtovi"] for r in rezultati) + bajtovi,
        }
        if any(ukupno[k] for k in ("stranice", "resursi", "datoteke")):
            print(f"brisanje datoteka: {ukupno}", flush=True)
        return ukupno
    finally:
        if vlastita:
            conn.close()


def run_trajan(poll_seconds=60, max_ciklusa=None, spavaj=time.sleep,
               ciklus=None):
    ciklus = ciklus or jedan_ciklus
    ukupno = 0
    broj = 0
    while max_ciklusa is None or broj < max_ciklusa:
        broj += 1
        try:
            ukupno += ciklus()["datoteke"]
        except Exception as e:  # worker ne pada na grešci ciklusa
            print(f"  brisanje datoteka greška: {e}", flush=True)
        if max_ciklusa is None or broj < max_ciklusa:
            spavaj(poll_seconds)
    return ukupno


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trajni", action="store_true")
    parser.add_argument("--jednom", action="store_true")
    parser.add_argument("--poll-seconds", type=int, default=60)
    args = parser.parse_args()
    if args.trajni:
        run_trajan(poll_seconds=args.poll_seconds)
    else:
        print(jedan_ciklus())


if __name__ == "__main__":
    main()
