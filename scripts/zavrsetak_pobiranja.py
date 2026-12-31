"""Automatski završetak pobiranja (ADR 0044).

Trajni worker svakih --poll-seconds provjerava aktivna pobiranja: kad
više nema preostalih poslova uključenih vrsta, pobiranje prelazi u
status završeno s datumom zadnjeg posla. Bez --trajni radi jednu
provjeru i izlazi. Okruženje: DATABASE_URL.
"""
import argparse
import os
import sys
import time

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
    parser.add_argument("--trajni", action="store_true",
                        help="trajni worker: provjerava u krug (ADR 0044)")
    parser.add_argument("--poll-seconds", type=int, default=60,
                        help="razmak provjera trajnog workera")
    args = parser.parse_args()
    import psycopg
    while True:
        try:
            with psycopg.connect(DB) as conn:
                provjeri(conn)
        except Exception as e:  # worker ne smije pasti zbog jedne provjere
            print(f"greška provjere završetka: {e}", flush=True)
            if not args.trajni:
                raise
        if not args.trajni:
            return
        time.sleep(max(5, args.poll_seconds))


if __name__ == "__main__":
    main()
