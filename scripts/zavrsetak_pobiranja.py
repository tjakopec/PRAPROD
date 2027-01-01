"""Ručna provjera završetka pobiranja (ADR 0044, 0105).

ADR 0105 ukida samostalni zakazani posao: ova skripta radi jednu
provjeru kad je čovjek pokrene. Aktivno pobiranje bez preostalih
poslova uključenih vrsta prelazi u završeno s datumom zadnjeg posla.
Okruženje: DATABASE_URL.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from api import upravljanje as api  # noqa: E402

DB = os.environ.get("DATABASE_URL",
                    "dbname=praprod_db user=praprod host=127.0.0.1")


def provjeri(conn):
    zavrsena = api.zavrsi_gotova_pobiranja(conn)
    for p in zavrsena:
        print(f"završeno pobiranje {p['id']} {p['name']!r} "
              f"zadnji posao {p['zadnji_posao']}", flush=True)
    return zavrsena


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--jednom", action="store_true",
                        help="jedna ručna provjera (zadano)")
    parser.parse_args()
    import psycopg
    with psycopg.connect(DB) as conn:
        provjeri(conn)


if __name__ == "__main__":
    main()
