"""Dodatne analize kao vrste poslova pobiranja (ADR 0100).

Tri opcije na pobiranju, zadano isključene:
- semantika i licence (job_semantics): JSON-LD/microdata/RDFa
  tipovi, autor i datumi, licence, trajni identifikatori
  (DOI/Handle/URN/ORCID/ROR), jezične verzije, feedovi i API-ji;
- sigurnost i privatnost (job_security_privacy): pasivna analiza
  zaglavlja, kolačića (bez pohrane vrijednosti), trećih strana,
  miješanog sadržaja, SRI-ja, obrazaca i zastarjelih biblioteka;
  bez aktivnog traženja ranjivosti;
- graf poveznica (job_link_graph): čvor domena/poddomena, strelica
  poveznica iz external_link; nazivi samo u sustavu.

Analiza je lokalna nad već pobranim HTML-om naslovnice, zaglavljima,
resursima i poveznicama, bez novog dohvata i bez arhiviranja
sadržaja (bez WARC-a). Trajni worker kao tehnologije (ADR 0033):
završene domene pobiranja s uključenom vrstom, pauzirano/nacrt se
ne obrađuje, završeno smije dovršiti (ADR 0022), FIFO po pobiranju.
Pokretanje: python scripts/dodatne_analize.py --trajni [--limit N]
Okruženje: DATABASE_URL.
"""
import argparse
import json
import os
import re
import time
import urllib.parse

DB = os.environ.get("DATABASE_URL",
                    "dbname=praprod_db user=praprod host=127.0.0.1")

VRSTE = {
    "semantika": ("job_semantics", "semantics_checked_at",
                  "semantics_error"),
    "sigurnost": ("job_security_privacy", "security_checked_at",
                  "security_error"),
    "graf": ("job_link_graph", "link_graph_checked_at",
             "link_graph_error"),
}

# ---------------------------------------------------------- semantika
_LICENCE = (
    (r"creativecommons\.org/licenses/(by(?:-nc)?(?:-nd|-sa)?)/([\d.]+)",
     "cc-{0}-{1}"),
    (r"creativecommons\.org/publicdomain/zero/([\d.]+)", "cc0-{0}"),
    (r"gnu\.org/licenses/gpl-([\d.]+)", "gpl-{0}"),
    (r"gnu\.org/licenses/lgpl-([\d.]+)", "lgpl-{0}"),
    (r"apache\.org/licenses/LICENSE-([\d.]+)", "apache-{0}"),
    (r"opensource\.org/licenses/MIT", "mit"),
)
_IDENTIFIKATORI = (
    ("doi", re.compile(r"\b10\.\d{4,9}/[^\s\"'<>]+")),
    ("orcid", re.compile(r"orcid\.org/(\d{4}-\d{4}-\d{4}-\d{3}[\dX])")),
    ("ror", re.compile(r"ror\.org/(0[a-z0-9]{8})")),
    ("handle", re.compile(r"hdl\.handle\.net/([^\s\"'<>]+)")),
    ("urn", re.compile(r"\burn:nbn:[a-z]{2}:[^\s\"'<>]+", re.I)),
)


def _meta(html, ime):
    m = re.search(
        r'<meta[^>]+(?:name|property)=["\']' + re.escape(ime)
        + r'["\'][^>]+content=["\']([^"\']+)', html, re.I)
    if not m:
        m = re.search(
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:name|property)'
            r'=["\']' + re.escape(ime) + r'["\']', html, re.I)
    return m.group(1).strip() if m else None


def analiziraj_semantiku(html=""):
    """Čista analiza: [{code, category, value, evidence}]."""
    html = html or ""
    nalazi, vidjeni = [], set()

    def dodaj(code, category, value="", evidence=None):
        code = str(code).strip().lower()[:160]
        value = str(value or "").strip()[:500]
        if not code or (code, value) in vidjeni:
            return
        vidjeni.add((code, value))
        nalazi.append({"code": code, "category": category,
                       "value": value,
                       "evidence": (evidence or "")[:500] or None})

    # JSON-LD tipovi
    for blok in re.findall(
            r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>'
            r"(.*?)</script>", html, re.I | re.S):
        try:
            podaci = json.loads(blok)
        except ValueError:
            continue
        stavke = podaci if isinstance(podaci, list) else [podaci]
        for stavka in stavke:
            if not isinstance(stavka, dict):
                continue
            for pod in [stavka] + (stavka.get("@graph") or []):
                if not isinstance(pod, dict):
                    continue
                tipovi = pod.get("@type") or []
                if isinstance(tipovi, str):
                    tipovi = [tipovi]
                for tip in tipovi:
                    dodaj(f"schema:{tip}", "tip", tip, "JSON-LD @type")
                licenca = pod.get("license")
                if isinstance(licenca, str):
                    dodaj("licenca", "licenca", licenca, "JSON-LD license")
    # microdata i RDFa
    for tip in re.findall(r'itemtype=["\']https?://schema\.org/([\w]+)',
                          html, re.I):
        dodaj(f"schema:{tip}", "tip", tip, "microdata itemtype")
    for tip in re.findall(r'typeof=["\'](?:schema:)?([\w]+)["\']',
                          html, re.I):
        dodaj(f"schema:{tip}", "tip", tip, "RDFa typeof")
    # autor i datumi
    for ime, code in (("author", "autor"), ("article:author", "autor"),
                      ("article:published_time", "datum-objave"),
                      ("article:modified_time", "datum-izmjene"),
                      ("dc.creator", "autor"), ("dc.date", "datum-objave")):
        vrijednost = _meta(html, ime)
        if vrijednost:
            dodaj(code, "ostalo", vrijednost, f"meta {ime}")
    # licence
    for uzorak, oblik in _LICENCE:
        for m in re.finditer(uzorak, html, re.I):
            dodaj(oblik.format(*[g.lower() for g in m.groups()]),
                  "licenca", m.group(0), "poveznica na licencu")
    for href in re.findall(
            r'<a[^>]+rel=["\'][^"\']*license[^"\']*["\'][^>]+'
            r'href=["\']([^"\']+)', html, re.I):
        dodaj("licenca", "licenca", href, "rel=license")
    # trajni identifikatori
    for code, uzorak in _IDENTIFIKATORI:
        for m in uzorak.finditer(html):
            dodaj(code, "identifikator",
                  m.group(1) if m.groups() else m.group(0),
                  "trajni identifikator u HTML-u")
    # jezične verzije
    for lang in re.findall(
            r'<link[^>]+hreflang=["\']([\w-]+)["\']', html, re.I):
        dodaj(f"hreflang:{lang.lower()}", "jezik", lang.lower(),
              "link hreflang")
    jezik = re.search(r'<html[^>]+lang=["\']([\w-]+)', html, re.I)
    if jezik:
        dodaj(f"jezik:{jezik.group(1).lower()}", "jezik",
              jezik.group(1).lower(), "html lang")
    # feedovi i API-ji
    for tip, href in re.findall(
            r'<link[^>]+type=["\']application/(rss|atom)\+xml["\'][^>]+'
            r'href=["\']([^"\']+)', html, re.I):
        dodaj(f"feed:{tip.lower()}", "feed", href, "link alternate")
    for code, uzorak in (
            ("api:openapi", r"openapi\.json|swagger|/api-docs"),
            ("api:oai-pmh", r"oai-pmh|verb=Identify"),
            ("api:dcat", r"dcat:|catalog\.jsonld"),
            ("api:sparql", r"/sparql\b")):
        if re.search(uzorak, html, re.I):
            dodaj(code, "api", "", "oznaka API-ja u HTML-u")
    return nalazi


# ------------------------------------------------- sigurnost/privatnost
TRECE_STRANE = (
    ("google-analytics", "analitika", r"google-analytics|googletagmanager"),
    ("google-ads", "oglasi", r"googlesyndication|doubleclick"),
    ("google-fonts", "fontovi", r"fonts\.googleapis|fonts\.gstatic"),
    ("google-maps", "karte", r"maps\.googleapis|maps\.google\."),
    ("youtube", "video", r"youtube\.com/embed|youtube-nocookie"),
    ("vimeo", "video", r"player\.vimeo\.com"),
    ("facebook", "drustvena-mreza", r"connect\.facebook\.net|facebook\.com/plugins"),
    ("instagram", "drustvena-mreza", r"instagram\.com/embed"),
    ("x-twitter", "drustvena-mreza", r"platform\.twitter\.com|widgets\.twimg"),
    ("matomo", "analitika", r"matomo|piwik"),
    ("hotjar", "analitika", r"static\.hotjar\.com"),
    ("cloudflare", "cdn", r"cloudflare|cdn-cgi/"),
    ("recaptcha", "zastita", r"google\.com/recaptcha|gstatic\.com/recaptcha"),
    ("turnstile", "zastita", r"challenges\.cloudflare\.com"),
)
_ZASTARJELE = (
    ("jquery", re.compile(r"jquery[-.](1\.\d+|2\.\d+)", re.I)),
    ("angularjs", re.compile(r"angular(?:\.min)?\.js.*1\.[0-7]\.", re.I)),
    ("bootstrap", re.compile(r"bootstrap[-.](3\.\d+)", re.I)),
)


def _host(url):
    return (urllib.parse.urlparse(url).hostname or "").lower()


def analiziraj_sigurnost(html="", zaglavlja=None, resursi=(),
                         realurl=""):
    """Čista pasivna analiza: (nalazi, trece_strane).

    nalazi: [{code, value, evidence}]; trece_strane:
    [{code, category, host, count}]. Vrijednosti kolačića nikad se
    ne vraćaju ni pohranjuju, samo naziv kolačića.
    """
    html = html or ""
    zag = {str(k).lower(): str(v) for k, v in (zaglavlja or {}).items()}
    nalazi, vidjeni = [], set()

    def dodaj(code, value="", evidence=None):
        value = str(value or "").strip()[:500]
        if (code, value) in vidjeni:
            return
        vidjeni.add((code, value))
        nalazi.append({"code": code, "value": value,
                       "evidence": (evidence or "")[:500] or None})

    if "strict-transport-security" not in zag:
        dodaj("bez-hsts", evidence="zaglavlje Strict-Transport-Security")
    if "content-security-policy" not in zag:
        dodaj("bez-csp", evidence="zaglavlje Content-Security-Policy")
    if "x-content-type-options" not in zag:
        dodaj("bez-x-content-type-options",
              evidence="zaglavlje X-Content-Type-Options")
    if "referrer-policy" not in zag:
        dodaj("bez-referrer-policy", evidence="zaglavlje Referrer-Policy")
    if "permissions-policy" not in zag:
        dodaj("bez-permissions-policy",
              evidence="zaglavlje Permissions-Policy")
    csp = zag.get("content-security-policy", "")
    if "x-frame-options" not in zag and "frame-ancestors" not in csp:
        dodaj("bez-zastite-okvira",
              evidence="X-Frame-Options / frame-ancestors")
    # kolačići: samo naziv i oznake iz Set-Cookie, nikad vrijednost
    set_cookie = zag.get("set-cookie", "")
    for dio in re.split(r", (?=[\w!#$%&'*+\-.^`|~]+=)", set_cookie):
        m = re.match(r"\s*([\w!#$%&'*+\-.^`|~]+)=", dio)
        if not m:
            continue
        naziv, nisko = m.group(1), dio.lower()
        if "secure" not in nisko:
            dodaj("kolacic-bez-secure", naziv, "Set-Cookie bez Secure")
        if "httponly" not in nisko:
            dodaj("kolacic-bez-httponly", naziv, "Set-Cookie bez HttpOnly")
        if "samesite" not in nisko:
            dodaj("kolacic-bez-samesite", naziv, "Set-Cookie bez SameSite")
    vlastiti = _host(realurl)
    je_https = (realurl or "").lower().startswith("https://")
    trece = {}
    for url in resursi or ():
        host = _host(url)
        if je_https and url.lower().startswith("http://"):
            dodaj("mijesani-sadrzaj", url, "HTTP resurs na HTTPS stranici")
        if host and vlastiti and host != vlastiti \
                and not host.endswith("." + vlastiti):
            for code, kategorija, uzorak in TRECE_STRANE:
                if re.search(uzorak, url, re.I):
                    kljuc = (code, host)
                    stavka = trece.setdefault(
                        kljuc, {"code": code, "category": kategorija,
                                "host": host, "count": 0})
                    stavka["count"] += 1
    for oznaka in re.findall(
            r"<(?:script|link)\b[^>]*>", html, re.I):
        src = re.search(r'(?:src|href)=["\']([^"\']+)', oznaka, re.I)
        if not src:
            continue
        url, host = src.group(1), _host(src.group(1))
        if host and vlastiti and host != vlastiti \
                and not host.endswith("." + vlastiti) \
                and "integrity=" not in oznaka.lower():
            dodaj("bez-sri", url, "vanjski resurs bez integrity atributa")
    for obrazac in re.findall(r"<form\b[^>]*>.*?</form>", html,
                              re.I | re.S):
        if 'type="password"' in obrazac.lower() \
                or "type='password'" in obrazac.lower():
            akcija = re.search(r'action=["\']([^"\']+)', obrazac, re.I)
            if akcija and akcija.group(1).lower().startswith("http://"):
                dodaj("obrazac-prijava-http", akcija.group(1),
                      "obrazac s lozinkom na HTTP adresu")
    for ime, uzorak in _ZASTARJELE:
        m = uzorak.search(html) or next(
            (uzorak.search(u) for u in resursi or () if uzorak.search(u)),
            None)
        if m:
            dodaj("zastarjela-biblioteka", f"{ime} {m.group(1)}",
                  "stara verzija u HTML-u/resursima")
    if not re.search(r"kolač|cookie|privatnost|privacy", html, re.I):
        dodaj("bez-obavijesti-kolacica",
              evidence="nema oznake obavijesti na naslovnici")
    return nalazi, sorted(trece.values(),
                          key=lambda t: (t["code"], t["host"]))


# ------------------------------------------------------- graf poveznica
_DRUSTVENE = ("facebook.com", "instagram.com", "x.com", "twitter.com",
              "linkedin.com", "youtube.com", "tiktok.com")
_REPOZITORIJI = ("github.com", "gitlab.com", "bitbucket.org",
                 "zenodo.org", "figshare.com")
_OTVORENI = ("data.gov.hr", "data.europa.eu", "opendata")


def klasificiraj_poveznicu(target_host, source_host=""):
    """Relacija poveznice iz šifrarnika link_relation."""
    host = (target_host or "").lower().removeprefix("www.")
    if any(host == d or host.endswith("." + d) for d in _DRUSTVENE):
        return "drustvena-mreza"
    if any(host == d or host.endswith("." + d) for d in _REPOZITORIJI):
        return "repozitorij"
    if any(d in host for d in _OTVORENI):
        return "otvoreni-podaci"
    izvor = (source_host or "").lower().removeprefix("www.")
    korijen = ".".join(izvor.split(".")[-2:]) if izvor else ""
    if korijen and host.endswith("." + korijen):
        return "poddomena"
    return "vanjska"


def agregiraj_bridove(poveznice, source_host=""):
    """[(external_domain, broj)] -> bridovi grafa s relacijom."""
    bridovi = {}
    for host, broj in poveznice or ():
        host = (host or "").lower().removeprefix("www.")
        if not host:
            continue
        relacija = klasificiraj_poveznicu(host, source_host)
        kljuc = (host, relacija)
        bridovi[kljuc] = bridovi.get(kljuc, 0) + int(broj or 0)
    return [{"target_host": h, "relation": r, "link_count": n,
             "is_external": r != "poddomena"}
            for (h, r), n in sorted(bridovi.items())]


# ------------------------------------------------------------- worker
def mete(conn, vrsta, limit=0):
    stupac, provjereno, _greska = VRSTE[vrsta]
    sql = f"""SELECT cd.id AS crawling_domain_id, cd.crawling_id,
                    cd.realurl, cd.response_headers_jsonb
             FROM crawling_domain cd
             JOIN crawling c ON c.id = cd.crawling_id
                  AND c.{stupac}
                  AND c.status NOT IN ('paused','draft')
             WHERE cd.status = 'done'
               AND (cd.{provjereno} IS NULL
                    OR cd.{provjereno} < cd.enddate)
             ORDER BY cd.crawling_id, cd.id"""
    if limit:
        sql += f" LIMIT {int(limit)}"
    return conn.execute(sql).fetchall()


def _naslovnica(conn, cd_id):
    stranica = conn.execute(
        """SELECT id, html_local_path FROM page
           WHERE crawling_domain_id = %s AND status_code = 200
             AND html_local_path IS NOT NULL
           ORDER BY level, id LIMIT 1""", (cd_id,)).fetchone()
    html, resursi = "", []
    if stranica:
        try:
            with open(stranica["html_local_path"], encoding="utf-8",
                      errors="ignore") as f:
                html = f.read(2_000_000)
        except OSError:
            html = ""
        resursi = [r["resource_url"] for r in conn.execute(
            "SELECT DISTINCT resource_url FROM page_resource "
            "WHERE page_id = %s", (stranica["id"],)).fetchall()]
    return html, resursi


def _sifrarnik_id(conn, tablica, code, stupci, vrijednosti):
    """Upsert u šifrarnik; ručno dopunjeni opis se ne prepisuje."""
    postavljanja = ", ".join(
        f"{s} = COALESCE({tablica}.{s}, EXCLUDED.{s})" for s in stupci)
    red = conn.execute(
        f"INSERT INTO {tablica} (code, {', '.join(stupci)}) "
        f"VALUES (%s, {', '.join(['%s'] * len(stupci))}) "
        f"ON CONFLICT (code) DO UPDATE SET {postavljanja}, "
        "last_seen_at = CURRENT_TIMESTAMP RETURNING id",
        (code, *vrijednosti)).fetchone()
    return red["id"]


def _obradi_semantiku(conn, meta):
    cd_id = meta["crawling_domain_id"]
    html, _resursi = _naslovnica(conn, cd_id)
    conn.execute("DELETE FROM domain_semantic_finding "
                 "WHERE crawling_domain_id = %s", (cd_id,))
    for n in analiziraj_semantiku(html):
        tip_id = _sifrarnik_id(
            conn, "semantic_type", n["code"],
            ("category", "name_hr", "name_en"),
            (n["category"], n["code"], n["code"]))
        conn.execute(
            """INSERT INTO domain_semantic_finding
               (crawling_domain_id, semantic_type_id, value, evidence)
               VALUES (%s,%s,%s,%s)
               ON CONFLICT (crawling_domain_id, semantic_type_id, value)
               DO UPDATE SET evidence = EXCLUDED.evidence,
                   detected_at = CURRENT_TIMESTAMP""",
            (cd_id, tip_id, n["value"], n["evidence"]))


def _obradi_sigurnost(conn, meta):
    cd_id = meta["crawling_domain_id"]
    html, resursi = _naslovnica(conn, cd_id)
    zaglavlja = meta.get("response_headers_jsonb") or {}
    if isinstance(zaglavlja, str):
        try:
            zaglavlja = json.loads(zaglavlja)
        except ValueError:
            zaglavlja = {}
    nalazi, trece = analiziraj_sigurnost(
        html, zaglavlja, resursi, meta.get("realurl") or "")
    conn.execute("DELETE FROM domain_security_finding "
                 "WHERE crawling_domain_id = %s", (cd_id,))
    conn.execute("DELETE FROM domain_third_party "
                 "WHERE crawling_domain_id = %s", (cd_id,))
    for n in nalazi:
        tip_id = _sifrarnik_id(
            conn, "security_finding_type", n["code"],
            ("name_hr", "name_en"), (n["code"], n["code"]))
        conn.execute(
            """INSERT INTO domain_security_finding
               (crawling_domain_id, finding_type_id, value, evidence)
               VALUES (%s,%s,%s,%s)
               ON CONFLICT (crawling_domain_id, finding_type_id, value)
               DO UPDATE SET evidence = EXCLUDED.evidence,
                   detected_at = CURRENT_TIMESTAMP""",
            (cd_id, tip_id, n["value"], n["evidence"]))
    for t in trece:
        servis_id = _sifrarnik_id(
            conn, "third_party_service", t["code"],
            ("name_hr", "name_en", "category"),
            (t["code"], t["code"], t["category"]))
        conn.execute(
            """INSERT INTO domain_third_party
               (crawling_domain_id, service_id, host, resource_count)
               VALUES (%s,%s,%s,%s)
               ON CONFLICT (crawling_domain_id, service_id, host)
               DO UPDATE SET resource_count = EXCLUDED.resource_count,
                   detected_at = CURRENT_TIMESTAMP""",
            (cd_id, servis_id, t["host"], t["count"]))


def _obradi_graf(conn, meta):
    cd_id = meta["crawling_domain_id"]
    poveznice = [(r["external_domain"], r["broj"]) for r in conn.execute(
        """SELECT el.external_domain, count(*) AS broj
           FROM external_link el JOIN page p ON p.id = el.page_id
           WHERE p.crawling_domain_id = %s
           GROUP BY el.external_domain""", (cd_id,)).fetchall()]
    # ciljna domena istog pobiranja po hostu (bez www)
    ciljevi = {}
    for r in conn.execute(
            """SELECT cd.id, d.domainname, cd.realurl
               FROM crawling_domain cd
               JOIN domain_history dh ON dh.id = cd.domain_history_id
               JOIN domains d ON d.id = dh.domain_id
               WHERE cd.crawling_id = %s""",
            (meta["crawling_id"],)).fetchall():
        for host in (r["domainname"], _host(r["realurl"] or "")):
            if host:
                ciljevi[host.lower().removeprefix("www.")] = r["id"]
    conn.execute("DELETE FROM domain_link_edge "
                 "WHERE source_domain_id = %s", (cd_id,))
    for b in agregiraj_bridove(poveznice, _host(meta.get("realurl") or "")):
        relacija_id = _sifrarnik_id(
            conn, "link_relation", b["relation"],
            ("name_hr", "name_en"), (b["relation"], b["relation"]))
        conn.execute(
            """INSERT INTO domain_link_edge
               (crawling_id, source_domain_id, target_host,
                target_domain_id, relation_id, link_count, is_external)
               VALUES (%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (source_domain_id, target_host, relation_id)
               DO UPDATE SET link_count = EXCLUDED.link_count,
                   target_domain_id = EXCLUDED.target_domain_id,
                   detected_at = CURRENT_TIMESTAMP""",
            (meta["crawling_id"], cd_id, b["target_host"],
             ciljevi.get(b["target_host"]), relacija_id,
             b["link_count"], b["is_external"]))


_OBRADJIVACI = {"semantika": _obradi_semantiku,
                "sigurnost": _obradi_sigurnost,
                "graf": _obradi_graf}


def obradi_batch(limit=50):
    import psycopg
    from psycopg.rows import dict_row
    obradjeno = 0
    with psycopg.connect(DB, row_factory=dict_row) as conn:
        for vrsta, (_stupac, provjereno, stupac_greske) in VRSTE.items():
            for meta in mete(conn, vrsta, limit):
                try:
                    _OBRADJIVACI[vrsta](conn, meta)
                    conn.execute(
                        f"UPDATE crawling_domain SET {provjereno} = "
                        f"CURRENT_TIMESTAMP, {stupac_greske} = NULL "
                        "WHERE id = %s",
                        (meta["crawling_domain_id"],))
                    conn.commit()
                    obradjeno += 1
                except Exception as e:
                    # Završna greška ovog pobiranja (ADR 0105).
                    conn.rollback()
                    try:
                        conn.execute(
                            f"UPDATE crawling_domain SET {provjereno} = "
                            f"CURRENT_TIMESTAMP, {stupac_greske} = %s "
                            "WHERE id = %s",
                            (str(e)[:500],
                             meta["crawling_domain_id"]))
                        conn.commit()
                    except Exception:
                        conn.rollback()
                    print(f"{vrsta} domena "
                          f"{meta['crawling_domain_id']}: "
                          f"greška zapisana: {e}", flush=True)
    return obradjeno


def run_trajan(limit=50, poll_s=30, max_ciklusa=None, spavaj=time.sleep,
               obradi=None):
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
    ap = argparse.ArgumentParser(description="Dodatne analize pobiranja")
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
