"""W3C provjera valjanosti pobranih stranica lokalnim validatorom.

Nu Html Checker (vnu) instaliran na ffosaiju, bez vanjskog W3C servisa:
  /opt/praprod/validator/vnu-runtime-image/bin/vnu  (ili env VNU_BIN)
HTML se provjerava iz sirovog HTML-a na disku (page.html_local_path),
CSS iz preuzetih .css resursa stranice. Svaka greška/upozorenje upisuje
se u page_w3c_error (vrsta html/css, tip, poruka, redak/stupac), sažetak
u page_w3c_result i page_technical_metrics.w3c_*.

Primjer:
  DATABASE_URL=... python scripts/w3c_validacija.py --crawling-domain-id 3
  DATABASE_URL=... python scripts/w3c_validacija.py --limit 50 --ponovi
"""
import argparse
import json
import os
import subprocess
import sys
from collections import defaultdict

VNU = os.environ.get(
    "VNU_BIN", "/opt/praprod/validator/vnu-runtime-image/bin/vnu")


def pokreni_vnu(datoteke, css=False):
    """Vraća (verzija, poruke po putanji). vnu JSON piše na stderr."""
    if not datoteke:
        return "", {}
    naredba = [VNU, "--format", "json"]
    if css:
        naredba.append("--css")
    naredba += datoteke
    izlaz = subprocess.run(naredba, capture_output=True, text=True,
                           timeout=3600)
    tekst = izlaz.stderr.strip() or izlaz.stdout.strip()
    if not tekst:
        return "", {}
    podaci = json.loads(tekst)
    po_putanji = defaultdict(list)
    for poruka in podaci.get("messages", []):
        url = poruka.get("url", "")
        putanja = url[5:] if url.startswith("file:") else url
        po_putanji[putanja].append(poruka)
    return podaci.get("version", ""), po_putanji


def _tip(poruka):
    if poruka.get("type") == "error":
        return "error"
    if poruka.get("subType") == "warning":
        return "warning"
    return "info"


def main(argv=None):
    p = argparse.ArgumentParser(description="W3C validacija stranica (vnu)")
    p.add_argument("--crawling-domain-id", type=int, default=None)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--ponovi", action="store_true",
                   help="provjeri i već provjerene stranice")
    args = p.parse_args(argv)

    url = os.environ.get("DATABASE_URL")
    if not url:
        print("Nedostaje DATABASE_URL.", file=sys.stderr)
        return 2
    import psycopg

    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            uvjeti = ["p.html_local_path IS NOT NULL", "p.status_code = 200"]
            parametri = []
            if args.crawling_domain_id:
                uvjeti.append("p.crawling_domain_id = %s")
                parametri.append(args.crawling_domain_id)
            if not args.ponovi:
                uvjeti.append(
                    "NOT EXISTS (SELECT 1 FROM page_w3c_result r "
                    "WHERE r.page_id = p.id)")
            sql = (f"SELECT p.id, p.html_local_path FROM page p "
                   f"WHERE {' AND '.join(uvjeti)} ORDER BY p.id")
            if args.limit:
                sql += " LIMIT %s"
                parametri.append(args.limit)
            cur.execute(sql, parametri)
            stranice = [(r[0], r[1]) for r in cur.fetchall()
                        if r[1] and os.path.isfile(r[1])]
            # CSS resursi po stranici (deduplicirani URL-ovi u valu)
            css_po_stranici = defaultdict(list)
            if stranice:
                cur.execute(
                    "SELECT page_id, resource_url, local_path FROM page_resource "
                    "WHERE page_id = ANY(%s) AND file_type = 'css' "
                    "AND local_path IS NOT NULL",
                    ([s[0] for s in stranice],))
                for page_id, resource_url, local_path in cur.fetchall():
                    if os.path.isfile(local_path):
                        css_po_stranici[page_id].append((resource_url, local_path))
        if not stranice:
            print(json.dumps({"stranice": 0, "poruka": "nema stranica za provjeru"}))
            return 0

        verzija, html_poruke = pokreni_vnu([s[1] for s in stranice])
        css_datoteke = sorted({lp for popis in css_po_stranici.values()
                               for _, lp in popis})
        _, css_poruke = pokreni_vnu(css_datoteke, css=True)

        ukupno_gresaka = 0
        with conn.cursor() as cur:
            for page_id, html_putanja in stranice:
                poruke = [("html", m, None)
                          for m in html_poruke.get(html_putanja, [])]
                css_popis = css_po_stranici.get(page_id, [])
                for resource_url, local_path in css_popis:
                    poruke += [("css", m, resource_url)
                               for m in css_poruke.get(local_path, [])]
                broj = {(k, t): 0 for k in ("html", "css")
                        for t in ("error", "warning", "info")}
                for vrsta, poruka, _ in poruke:
                    broj[(vrsta, _tip(poruka))] += 1
                cur.execute(
                    "INSERT INTO page_w3c_result (page_id, tool, tool_version, "
                    "html_valid, html_errors, html_warnings, css_valid, "
                    "css_errors, css_warnings, css_files, checked_at) VALUES "
                    "(%s,'vnu',%s,%s,%s,%s,%s,%s,%s,%s,CURRENT_TIMESTAMP) "
                    "ON CONFLICT (page_id, tool, tool_version) DO UPDATE SET "
                    "html_valid=EXCLUDED.html_valid, html_errors=EXCLUDED.html_errors, "
                    "html_warnings=EXCLUDED.html_warnings, css_valid=EXCLUDED.css_valid, "
                    "css_errors=EXCLUDED.css_errors, css_warnings=EXCLUDED.css_warnings, "
                    "css_files=EXCLUDED.css_files, checked_at=CURRENT_TIMESTAMP "
                    "RETURNING id",
                    (page_id, verzija,
                     broj[("html", "error")] == 0, broj[("html", "error")],
                     broj[("html", "warning")],
                     (broj[("css", "error")] == 0) if css_popis else None,
                     broj[("css", "error")], broj[("css", "warning")],
                     len(css_popis)))
                result_id = cur.fetchone()[0]
                cur.execute("DELETE FROM page_w3c_error "
                            "WHERE page_w3c_result_id = %s", (result_id,))
                for vrsta, poruka, resource_url in poruke:
                    cur.execute(
                        "INSERT INTO page_w3c_error (page_w3c_result_id, page_id, "
                        "kind, type, subtype, message, line_no, column_no, "
                        "extract, resource_url) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        (result_id, page_id, vrsta, _tip(poruka),
                         poruka.get("subType"), poruka.get("message", ""),
                         poruka.get("lastLine"), poruka.get("lastColumn"),
                         (poruka.get("extract") or "")[:500], resource_url))
                    ukupno_gresaka += 1
                cur.execute(
                    "INSERT INTO page_technical_metrics (page_id, w3c_html_valid, "
                    "w3c_html_errors, w3c_css_errors) VALUES (%s,%s,%s,%s) "
                    "ON CONFLICT (page_id) DO UPDATE SET "
                    "w3c_html_valid=EXCLUDED.w3c_html_valid, "
                    "w3c_html_errors=EXCLUDED.w3c_html_errors, "
                    "w3c_css_errors=EXCLUDED.w3c_css_errors",
                    (page_id, broj[("html", "error")] == 0,
                     broj[("html", "error")], broj[("css", "error")]))
        conn.commit()
    print(json.dumps({"stranice": len(stranice), "css_datoteke": len(css_datoteke),
                      "poruke_ukupno": ukupno_gresaka, "vnu": verzija},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
