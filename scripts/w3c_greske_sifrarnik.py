#!/usr/bin/env python3
"""Popunjavanje šifrarnika vrsta W3C grešaka iz postojećih zapisa
(ADR 0095). Idempotentno: vrste se upisuju po normaliziranom
predlošku poruke, postojeće greške bez vrste vežu se na vrstu.
Ručno dopunjeni opisi u šifrarniku ne prepisuju se.

Vezivanje je jedan UPDATE preko privremene tablice mapiranja
(kind, type, message) -> vrsta, a ne UPDATE po poruci: na
velikoj tablici grešaka (cilj kompletna .hr domena) svaki
pojedinačni UPDATE skenira cijelu tablicu.

Primjer:
  DATABASE_URL=... python scripts/w3c_greske_sifrarnik.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from api import w3c_greske  # noqa: E402


def main():
    import psycopg
    url = os.environ["DATABASE_URL"]
    with psycopg.connect(url) as conn:
        poruke = conn.execute(
            "SELECT DISTINCT kind, type, message FROM page_w3c_error "
            "WHERE error_type_id IS NULL").fetchall()
        vrste = {}
        mapiranje = []
        for kind, tip, poruka in poruke:
            predlozak = w3c_greske.normaliziraj_poruku(poruka)
            kljuc = (kind, tip, predlozak)
            if kljuc not in vrste:
                vrste[kljuc] = w3c_greske.osiguraj_vrstu(
                    conn, kind, tip, poruka)
            mapiranje.append((kind, tip, poruka, vrste[kljuc]))
        if mapiranje:
            conn.execute(
                "CREATE TEMP TABLE w3c_mapiranje ("
                "kind TEXT, type TEXT, message TEXT, "
                "error_type_id BIGINT) ON COMMIT DROP")
            with conn.cursor().copy(
                    "COPY w3c_mapiranje FROM STDIN") as kopija:
                for red in mapiranje:
                    kopija.write_row(red)
            conn.execute(
                "UPDATE page_w3c_error e "
                "SET error_type_id = m.error_type_id "
                "FROM w3c_mapiranje m "
                "WHERE e.error_type_id IS NULL AND e.kind = m.kind "
                "AND e.type = m.type AND e.message = m.message")
        conn.commit()
        ukupno = conn.execute(
            "SELECT count(*) FROM w3c_error_type").fetchone()[0]
        bez_vrste = conn.execute(
            "SELECT count(*) FROM page_w3c_error "
            "WHERE error_type_id IS NULL").fetchone()[0]
        ceka = conn.execute(
            "SELECT count(*) FROM w3c_error_type "
            "WHERE description_status = 'ceka-opis'").fetchone()[0]
    print(f"vrsta u sifrarniku: {ukupno}, ceka opis: {ceka}, "
          f"gresaka bez vrste: {bez_vrste}")


if __name__ == "__main__":
    main()
