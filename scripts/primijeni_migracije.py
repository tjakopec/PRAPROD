"""Primjenjuje migracije iz mape migracije/ redom, idempotentno.

Konfiguracija iz okoline: DATABASE_URL (rola vlasnika baze, npr. postgres).
Svaka migracija se bilježi u schema_migracija s SHA-256 otiskom datoteke.
"""
import hashlib
import os
import pathlib
import sys

MAPA = pathlib.Path(__file__).resolve().parent.parent / "migracije"


def migracije(mapa=MAPA):
    return sorted(pathlib.Path(mapa).glob("[0-9]*.sql"))


def main():
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("Nedostaje DATABASE_URL u okolini.", file=sys.stderr)
        return 2
    import psycopg  # uvoz ovdje da testovi bez psycopg-a prolaze

    with psycopg.connect(url, autocommit=True) as conn:
        for putanja in migracije():
            sql = putanja.read_text(encoding="utf-8")
            otisak = hashlib.sha256(sql.encode("utf-8")).hexdigest()
            conn.execute(sql)
            conn.execute(
                "INSERT INTO schema_migracija (name, checksum_sha256) VALUES (%s, %s) "
                "ON CONFLICT (name) DO UPDATE SET checksum_sha256 = EXCLUDED.checksum_sha256, "
                "applied_at = CURRENT_TIMESTAMP",
                (putanja.name, otisak),
            )
            print(f"primijenjeno: {putanja.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
