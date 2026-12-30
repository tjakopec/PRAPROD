"""Dovrsenje ekstrakcije teksta dokumenata (korak 4).

Tijekom pobiranja tekst se izvlaci odmah; ovaj posao prolazi dokumente
kojima tekst nedostaje ili je ekstrakcija pala/bila nepodrzana, cita
datoteku s diska (content-addressed, page_resource.local_path) i ponovno
pokusava (PDF/DOCX/XLSX/PPTX/ODT/ODS/ODP/EPUB/RTF/TXT/CSV), upisuje
document_text i chunkove u text_chunk. Idempotentno.

Primjer (ffosai):
  set -a; . /etc/praprod/praprod.env; set +a
  /opt/praprod/venv/bin/python scripts/ekstrakcija_dokumenata.py
"""
import argparse
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))

from utils.anonimizator import anonimiziraj  # noqa: E402
from utils.dokumenti import chunkovi, izvuci_tekst  # noqa: E402


def ekstenzija(url, local_path=""):
    for izvor in (local_path or "", url or ""):
        dio = izvor.split("?")[0].rsplit(".", 1)
        if len(dio) == 2 and 1 < len(dio[1]) <= 5:
            return dio[1].lower()
    return ""


def obradjuj(conn, limit=0, data_dir=None):
    data_dir = data_dir or os.environ.get("PRAPROD_DATA_DIR",
                                          "/opt/praprod/podaci")
    sql = ("SELECT pr.id, pr.resource_url, pr.local_path, dt.id "
           "FROM page_resource pr "
           "LEFT JOIN document_text dt ON dt.page_resource_id = pr.id "
           "WHERE pr.is_document AND pr.local_path IS NOT NULL "
           "AND (dt.id IS NULL OR dt.status <> 'done') "
           "ORDER BY pr.id")
    if limit:
        sql += f" LIMIT {int(limit)}"
    with conn.cursor() as cur:
        cur.execute(sql)
        redovi = cur.fetchall()
    statistika = {"kandidata": len(redovi), "izvuceno": 0, "chunkova": 0,
                  "i_dalje_neuspjelo": 0, "nema_datoteke": 0}
    vidjeni = set()
    for pr_id, url, local_path, dt_id in redovi:
        putanja = local_path if os.path.isabs(local_path) else \
            os.path.join(data_dir, local_path)
        if putanja in vidjeni:
            continue
        vidjeni.add(putanja)
        if not os.path.exists(putanja):
            statistika["nema_datoteke"] += 1
            continue
        with open(putanja, "rb") as f:
            sadrzaj = f.read()
        tekst, alat, verzija, stranica, status, greska = izvuci_tekst(
            sadrzaj, ekstenzija(url, local_path))
        if status != "done" or not (tekst or "").strip():
            statistika["i_dalje_neuspjelo"] += 1
            continue
        tekst = anonimiziraj(tekst)
        with conn.cursor() as cur:
            if dt_id:
                cur.execute(
                    "UPDATE document_text SET extracted_text = %s, tool = %s, "
                    "tool_version = %s, page_count = %s, char_count = %s, "
                    "text_hash_sha256 = %s, anonymized = TRUE, "
                    "status = 'done', error = NULL WHERE id = %s "
                    "RETURNING id",
                    (tekst, alat, verzija, stranica, len(tekst),
                     hashlib.sha256(tekst.encode()).hexdigest(), dt_id))
            else:
                cur.execute(
                    "INSERT INTO document_text (page_resource_id, "
                    "extracted_text, tool, tool_version, page_count, "
                    "char_count, text_hash_sha256, anonymized, status) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,TRUE,'done') RETURNING id",
                    (pr_id, tekst, alat, verzija, stranica, len(tekst),
                     hashlib.sha256(tekst.encode()).hexdigest()))
            novi_dt = cur.fetchone()[0]
            cur.execute("DELETE FROM text_chunk WHERE document_text_id = %s "
                        "AND embedding IS NULL", (novi_dt,))
            for i, chunk in enumerate(chunkovi(tekst)):
                cur.execute(
                    "INSERT INTO text_chunk (document_text_id, chunk_index, "
                    "chunk_text, char_count) VALUES (%s,%s,%s,%s)",
                    (novi_dt, i, chunk, len(chunk)))
                statistika["chunkova"] += 1
        conn.commit()
        statistika["izvuceno"] += 1
    return statistika


def main(argv=None):
    p = argparse.ArgumentParser(description="Re-ekstrakcija dokumenata")
    p.add_argument("--limit", type=int, default=0)
    args = p.parse_args(argv)
    import psycopg
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        statistika = obradjuj(conn, args.limit)
    print(json.dumps(statistika, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
