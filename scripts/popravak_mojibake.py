"""Retroaktivni popravak mojibakea (ISO-8859-2 procitano kao MacRoman).

Prolazi document_text i page, popravlja tekst, ponovno radi chunkove
(embedding NULL, puni ga praprod-embedding-nastavak). Idempotentno.

Primjer (ffosai):
  set -a; . /etc/praprod/praprod.env; set +a
  /opt/praprod/venv/bin/python scripts/popravak_mojibake.py [--suhi]
"""
import argparse
import hashlib
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))

from utils.dokumenti import chunkovi, izvuci_tekst, popravi_mojibake  # noqa: E402

OZNAKE = "ËÊπ∆Ææ©»"


def _chunkovi(cur, tekst, page_id=None, document_text_id=None):
    cur.execute("DELETE FROM text_chunk WHERE page_id IS NOT DISTINCT "
                "FROM %s AND document_text_id IS NOT DISTINCT FROM %s",
                (page_id, document_text_id))
    dijelovi = chunkovi(tekst)
    for i, dio in enumerate(dijelovi):
        cur.execute(
            "INSERT INTO text_chunk (page_id, document_text_id, chunk_index,"
            " chunk_text, char_count) VALUES (%s,%s,%s,%s,%s)",
            (page_id, document_text_id, i, dio, len(dio)))
    return len(dijelovi)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suhi", action="store_true")
    args = ap.parse_args()
    import psycopg
    conn = psycopg.connect(os.environ["DATABASE_URL"])
    stat = {"dokumenata": 0, "stranica": 0, "znakova": 0, "chunkova": 0}
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, extracted_text FROM document_text WHERE "
            "extracted_text ~ %s", (f"[{OZNAKE}]",))
        for dt_id, tekst in cur.fetchall():
            novi, broj = popravi_mojibake(tekst)
            if not broj:
                continue
            stat["dokumenata"] += 1
            stat["znakova"] += broj
            if args.suhi:
                continue
            cur.execute(
                "UPDATE document_text SET extracted_text=%s, char_count=%s,"
                " text_hash_sha256=%s WHERE id=%s",
                (novi, len(novi),
                 hashlib.sha256(novi.encode()).hexdigest(), dt_id))
            stat["chunkova"] += _chunkovi(cur, novi, document_text_id=dt_id)
        cur.execute(
            "SELECT id, textcontent, title, meta_description FROM page "
            "WHERE textcontent ~ %s OR title ~ %s",
            (f"[{OZNAKE}]", f"[{OZNAKE}]"))
        for page_id, tekst, naslov, opis in cur.fetchall():
            novi, broj = popravi_mojibake(tekst or "")
            n_naslov, b2 = popravi_mojibake(naslov or "")
            n_opis, b3 = popravi_mojibake(opis or "")
            if not (broj or b2 or b3):
                continue
            stat["stranica"] += 1
            stat["znakova"] += broj + b2 + b3
            if args.suhi:
                continue
            cur.execute(
                "UPDATE page SET textcontent=%s, title=%s,"
                " meta_description=%s, text_hash_sha256=%s WHERE id=%s",
                (novi, n_naslov or None, n_opis or None,
                 hashlib.sha256(novi.encode()).hexdigest() if novi else None,
                 page_id))
            if broj:
                stat["chunkova"] += _chunkovi(cur, novi, page_id=page_id)

        # TXT/CSV nekad dekodirani kao utf-8 s gubitkom (znak �)
        cur.execute(
            "SELECT dt.id, pr.local_path, pr.resource_url FROM document_text dt "
            "JOIN page_resource pr ON pr.id=dt.page_resource_id "
            "WHERE dt.tool='stdlib-tekst' AND dt.extracted_text LIKE %s "
            "AND pr.local_path IS NOT NULL", ("%\ufffd%",))
        for dt_id, local_path, url in cur.fetchall():
            putanja = local_path if os.path.isabs(local_path) else os.path.join(
                os.environ.get("PRAPROD_DATA_DIR", "/opt/praprod/podaci"),
                local_path)
            if not os.path.exists(putanja):
                continue
            ext = (url or putanja).split("?")[0].rsplit(".", 1)[-1].lower()
            with open(putanja, "rb") as f:
                tekst, *_ = izvuci_tekst(f.read(), ext)
            if not tekst or "\ufffd" in tekst:
                continue
            stat["dokumenata"] += 1
            if args.suhi:
                continue
            cur.execute(
                "UPDATE document_text SET extracted_text=%s, char_count=%s,"
                " text_hash_sha256=%s WHERE id=%s",
                (tekst, len(tekst),
                 hashlib.sha256(tekst.encode()).hexdigest(), dt_id))
            stat["chunkova"] += _chunkovi(cur, tekst, document_text_id=dt_id)
    if args.suhi:
        conn.rollback()
    else:
        conn.commit()
    print(stat)


if __name__ == "__main__":
    main()
