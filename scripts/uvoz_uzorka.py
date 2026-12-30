"""Uvoz CSV popisa domena u val pobiranja (korak 3).

CSV: url,domena,kategorija (npr. uzorak/uzorak-100.csv). Svaki redak
postaje posao u redu (crawling_domain, status queued) s kategorijom iz
sifrarnika domain_category i pocetnim URL-om iz CSV-a. Idempotentno:
ponovni uvoz istog vala ne stvara duplikate.

Primjer (ffosai):
  set -a; . /etc/praprod/praprod.env; set +a
  /opt/praprod/venv/bin/python scripts/uvoz_uzorka.py \
      --csv uzorak/uzorak-100.csv --val "Uzorak 2026" --razine 2
"""
import argparse
import csv
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))

from config.settings import Settings  # noqa: E402
from core.engine import _spoji, stavi_u_red  # noqa: E402


def uvezi(conn, redovi, naziv_vala, razine, izvor="uzorak"):
    """Uvozi retke (url, domena, kategorija); vraca statistiku uvoza."""
    statistika = {"redaka": 0, "novi_poslovi": 0, "postojeci": 0,
                  "po_kategoriji": {}}
    crawling_id = None
    for red in redovi:
        domena = (red.get("domena") or "").strip().lower()
        if not domena:
            continue
        kategorija = (red.get("kategorija") or "nepoznata").strip()
        crawling_id, _cd_id, novi = stavi_u_red(
            conn, domena, naziv_vala, razine, kategorija, izvor,
            url=(red.get("url") or None))
        statistika["redaka"] += 1
        statistika["novi_poslovi" if novi else "postojeci"] += 1
        statistika["po_kategoriji"][kategorija] = \
            statistika["po_kategoriji"].get(kategorija, 0) + 1
    statistika["crawling_id"] = crawling_id
    statistika["val"] = naziv_vala
    statistika["razine"] = razine
    return statistika


def main(argv=None):
    p = argparse.ArgumentParser(description="Uvoz CSV domena u val")
    p.add_argument("--csv", required=True)
    p.add_argument("--val", default="Uzorak 2026")
    p.add_argument("--razine", type=int, default=2)
    p.add_argument("--izvor", default="uzorak")
    args = p.parse_args(argv)
    with open(args.csv, encoding="utf-8") as f:
        redovi = list(csv.DictReader(f))
    settings = Settings.from_env()
    with _spoji(settings) as conn:
        statistika = uvezi(conn, redovi, args.val, args.razine, args.izvor)
    print(json.dumps(statistika, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
