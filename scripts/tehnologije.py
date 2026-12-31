"""Identifikacija tehnologija po pobiranju (ADR 0033).

Trajni worker: domene pobiranja s uključenom vrstom „Tehnologije“
(job_technologies) čije je pobiranje domene završeno, a tehnologije još
nisu provjerene nakon tog završetka. Pauzirano i nacrt se ne obrađuju,
završeno pobiranje smije dovršiti obradu (ADR 0022). Nalazi idu u
domain_technology; zastarjeli nalazi brišu se pri ponovnoj analizi.

Detekcija je lokalna (bez vanjskih pravila): meta generator, sirovi HTML
naslovnice (najniža razina), URL-ovi resursa i zaglavlja odgovora.
Pokretanje: python scripts/tehnologije.py --trajni [--limit N]
Okruženje: DATABASE_URL.
"""
import argparse, json, os, re, time

DB = os.environ.get("DATABASE_URL", "dbname=praprod_db user=praprod host=127.0.0.1")

# ime -> (kategorija, regex nad HTML-om i URL-ovima resursa)
UZORCI = {
    "WordPress": ("CMS", r"wp-content|wp-includes|wp-json"),
    "Drupal": ("CMS", r"sites/default/files|Drupal\.settings|/core/misc/drupal"),
    "Joomla": ("CMS", r"/media/jui/|Joomla!|/media/system/js/"),
    "TYPO3": ("CMS", r"typo3conf|typo3temp|TYPO3"),
    "Moodle": ("LMS", r"/theme/yui_combo|moodle|M\.cfg"),
    "DSpace": ("Repository", r"dspace|/server/api/core"),
    "EPrints": ("Repository", r"eprints|/cgi/export/"),
    "Open Journal Systems": ("Publishing", r"ojs|pkp_|/index\.php/[^/]+/article"),
    "React": ("JavaScript framework", r"data-reactroot|react(?:\.production)?(?:\.min)?\.js|_next/static"),
    "Next.js": ("JavaScript framework", r"__NEXT_DATA__|/_next/"),
    "Vue": ("JavaScript framework", r"data-v-[0-9a-f]{8}|vue(?:\.runtime)?(?:\.min)?\.js"),
    "Angular": ("JavaScript framework", r"ng-version|angular(?:\.min)?\.js"),
    "jQuery": ("JavaScript library", r"jquery[.-]"),
    "Bootstrap": ("UI framework", r"bootstrap(\.min)?\.(css|js)"),
    "Tailwind": ("UI framework", r"tailwind"),
    "Google Analytics": ("Analytics", r"googletagmanager|google-analytics|gtag/js"),
    "Matomo": ("Analytics", r"matomo|piwik"),
    "Cloudflare": ("CDN", r"cloudflare|cdn-cgi/"),
    "WebP": ("Image format", r"\.webp(\?|\"|')"),
    "AVIF": ("Image format", r"\.avif(\?|\"|')"),
}
GENERATORI = {
    "wordpress": "WordPress", "drupal": "Drupal", "joomla": "Joomla",
    "typo3": "TYPO3", "moodle": "Moodle", "dspace": "DSpace",
    "eprints": "EPrints", "open journal systems": "Open Journal Systems",
    "mediawiki": "MediaWiki", "wix": "Wix", "squarespace": "Squarespace",
}
KATEGORIJE_GENERATORA = {"MediaWiki": "Wiki", "Wix": "Website builder",
                         "Squarespace": "Website builder"}


def _generator(html):
    """(ime, verzija) iz <meta name="generator" content="WordPress 6.5">."""
    m = re.search(r'<meta[^>]+name=["\']generator["\'][^>]+content=["\']([^"\']+)',
                  html or "", re.I)
    if not m:
        m = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']generator',
                      html or "", re.I)
    if not m:
        return None, None
    sadrzaj = m.group(1).strip()
    verzija = None
    vm = re.search(r"(\d+(?:\.\d+){1,3})", sadrzaj)
    if vm:
        verzija = vm.group(1)
    nisko = sadrzaj.lower()
    for kljuc, ime in GENERATORI.items():
        if kljuc in nisko:
            return ime, verzija
    return None, verzija


def detektiraj(html="", resursi=(), zaglavlja=None, server=""):
    """Čista detekcija: vraća popis {name, category, version, confidence}."""
    html = html or ""
    tekst = html + "\n" + "\n".join(resursi or ())
    nalazi = {}
    ime, verzija = _generator(html)
    if ime:
        kategorija = KATEGORIJE_GENERATORA.get(
            ime, UZORCI.get(ime, ("CMS",))[0])
        nalazi[ime] = {"name": ime, "category": kategorija,
                       "version": verzija, "confidence": 100}
    for ime, (kategorija, uzorak) in UZORCI.items():
        if ime in nalazi:
            continue
        if re.search(uzorak, tekst, re.I):
            nalazi[ime] = {"name": ime, "category": kategorija,
                           "version": None, "confidence": 90}
    zaglavlja = zaglavlja or {}
    server_tekst = " ".join([server or ""] +
                            [str(v) for v in zaglavlja.values()])
    for ime, uzorak in (("Nginx", r"nginx"), ("Apache", r"apache"),
                        ("Microsoft IIS", r"microsoft-iis"),
                        ("LiteSpeed", r"litespeed"),
                        ("PHP", r"php/([\d.]+)")):
        m = re.search(uzorak, server_tekst, re.I)
        if m and ime not in nalazi:
            nalazi[ime] = {"name": ime, "category": "Web server",
                           "version": m.group(1) if m.groups() else None,
                           "confidence": 100}
    if any("cloudflare" in str(k).lower() or "cf-ray" == str(k).lower()
           for k in zaglavlja) and "Cloudflare" not in nalazi:
        nalazi["Cloudflare"] = {"name": "Cloudflare", "category": "CDN",
                                "version": None, "confidence": 100}
    return sorted(nalazi.values(), key=lambda n: (n["category"], n["name"]))


def mete(conn, limit=0):
    """Završene domene pobiranja s uključenim tehnologijama, neprovjerene
    nakon završetka domene. Pauzirano/nacrt se ne obrađuje."""
    sql = """SELECT cd.id AS crawling_domain_id, cd.crawling_id,
                    cd.server_header, cd.response_headers_jsonb
             FROM crawling_domain cd
             JOIN crawling c ON c.id = cd.crawling_id
                  AND c.job_technologies
                  AND c.status NOT IN ('paused','draft')
             WHERE cd.status = 'done'
               AND (cd.technologies_checked_at IS NULL
                    OR cd.technologies_checked_at < cd.enddate)
             ORDER BY cd.crawling_id, cd.id"""
    if limit:
        sql += f" LIMIT {int(limit)}"
    return conn.execute(sql).fetchall()


def pobiranje_obradivo(conn, crawling_id):
    red = conn.execute(
        "SELECT status, job_technologies FROM crawling WHERE id = %s",
        (crawling_id,)).fetchone()
    return bool(red and red["job_technologies"]
                and red["status"] not in ("paused", "draft"))


def analiziraj_domena(conn, meta):
    cd_id = meta["crawling_domain_id"]
    stranica = conn.execute(
        """SELECT html_local_path FROM page
           WHERE crawling_domain_id = %s AND status_code = 200
             AND html_local_path IS NOT NULL
           ORDER BY level, id LIMIT 1""", (cd_id,)).fetchone()
    html = ""
    if stranica and stranica["html_local_path"]:
        try:
            with open(stranica["html_local_path"], encoding="utf-8",
                      errors="ignore") as f:
                html = f.read(2_000_000)
        except OSError:
            html = ""
    resursi = [r["resource_url"] for r in conn.execute(
        "SELECT DISTINCT resource_url FROM page_resource "
        "WHERE crawling_domain_id = %s", (cd_id,)).fetchall()]
    zaglavlja = meta.get("response_headers_jsonb") or {}
    if isinstance(zaglavlja, str):
        try:
            zaglavlja = json.loads(zaglavlja)
        except ValueError:
            zaglavlja = {}
    nalazi = detektiraj(html, resursi, zaglavlja,
                        meta.get("server_header") or "")
    conn.execute("DELETE FROM domain_technology "
                 "WHERE crawling_domain_id = %s", (cd_id,))
    for n in nalazi:
        conn.execute(
            """INSERT INTO domain_technology
               (crawling_domain_id, technology_name, category_name,
                version, confidence_score)
               VALUES (%s,%s,%s,%s,%s)
               ON CONFLICT (crawling_domain_id, technology_name)
               DO UPDATE SET category_name = EXCLUDED.category_name,
                   version = EXCLUDED.version,
                   confidence_score = EXCLUDED.confidence_score,
                   detected_at = CURRENT_TIMESTAMP""",
            (cd_id, n["name"], n["category"], n["version"],
             n["confidence"]))
    conn.execute("UPDATE crawling_domain SET "
                 "technologies_checked_at = CURRENT_TIMESTAMP "
                 "WHERE id = %s", (cd_id,))
    return nalazi


def obradi_batch(limit=50):
    import psycopg
    from psycopg.rows import dict_row
    obradjeno = 0
    with psycopg.connect(DB, row_factory=dict_row) as conn:
        for meta in mete(conn, limit):
            if not pobiranje_obradivo(conn, meta["crawling_id"]):
                continue
            nalazi = analiziraj_domena(conn, meta)
            conn.commit()
            obradjeno += 1
            print(f"domena {meta['crawling_domain_id']}: "
                  f"{[n['name'] for n in nalazi]}", flush=True)
    return obradjeno


def run_trajan(limit=50, poll_s=30, max_ciklusa=None, spavaj=time.sleep,
               obradi=None):
    """Trajni worker (ADR 0033): pun batch odmah nastavlja, inače spava."""
    obradi = obradi or (lambda: obradi_batch(limit))
    ukupno = ciklusi = 0
    while max_ciklusa is None or ciklusi < max_ciklusa:
        ciklusi += 1
        obradjeno = obradi() or 0
        ukupno += obradjeno
        if limit and obradjeno >= limit:
            continue
        if max_ciklusa is None or ciklusi < max_ciklusa:
            spavaj(poll_s)
    return ukupno


def main():
    ap = argparse.ArgumentParser(description="Tehnologije po pobiranju")
    ap.add_argument("--limit", type=int, default=50)
    ap.add_argument("--trajni", action="store_true")
    ap.add_argument("--poll-seconds", type=int, default=30)
    args = ap.parse_args()
    if args.trajni:
        run_trajan(limit=args.limit, poll_s=args.poll_seconds)
    else:
        print(f"obrađeno domena: {obradi_batch(args.limit)}")


if __name__ == "__main__":
    main()
