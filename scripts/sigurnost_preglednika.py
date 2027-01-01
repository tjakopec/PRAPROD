"""Sigurnost preglednika kao vrsta posla pobiranja (ADR 0112).

Opcija na pobiranju, zadano isključena (job_browser_security),
opseg kao W3C (naslovnice / sve stranice) jer virus ne mora
biti na početnoj stranici. Stranica se otvara pravim
preglednikom (Google Chrome kad je instaliran, inače Chromium
iz Playwright instalacije) i prepoznaje se crvena Safe
Browsing obavijest o opasnoj stranici — isti mehanizam kojim
je vlasnik ručno nalazio domene s virusom. Uz to se stranica
provjerava lokalno nad URLhaus popisom zlonamjernih URL-ova
(abuse.ch, ADR 0115): popis se dohvaća u okviru pobiranja s
uključenom vrstom, najviše svakih 5 minuta, i čuva lokalno;
za dohvat treba besplatan Auth-Key u okruženju
(URLHAUS_AUTH_KEY). Kad je u okruženju SAFE_BROWSING_API_KEY,
provjerava se i Safe Browsing Lookup API. Nalaz se označava
na stranici, domena dobiva flag
browser_security_flag, snimka dokaza čuva se samo za stranice
s nalazom. Nalaz potvrđuje voditelj prije javnog
objavljivanja; javno samo naziv virusa i agregati.

Bez ponovnih provjera izvan pobiranja i bez ponovnih
pokušaja (ADR 0105): greška se zapisuje i ide se dalje.
Pauzirano/nacrt se ne obrađuje, završeno smije dovršiti,
FIFO po pobiranju. Sadržaj se ne preuzima izvan preglednika;
preuzimanja u pregledniku odbijaju se.

Pokretanje: python scripts/sigurnost_preglednika.py --trajni
Okruženje: DATABASE_URL, URLHAUS_AUTH_KEY (besplatan ključ s
auth.abuse.ch; bez njega URLhaus provjera se ne radi i to se
bilježi uz zapis), SAFE_BROWSING_API_KEY (opcionalno),
PRAPROD_CHROME (putanja do Chromea), SNIMKE_DIR,
URLHAUS_DIR (lokalni popis, zadano /opt/praprod/urlhaus).
"""
import argparse
import csv
import hashlib
import io
import json
import os
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "crawler"))
try:
    from utils.etika import USER_AGENT
except Exception:  # izvan repozitorija
    USER_AGENT = ("PRAPROD/1.0 (+https://praprod.ffos.hr; "
                  "istrazivacko pobiranje .hr domene)")

DB = os.environ.get("DATABASE_URL",
                    "dbname=praprod_db user=praprod host=127.0.0.1")
SNIMKE_DIR = os.environ.get("SNIMKE_DIR", "/opt/praprod/snimke")
DOKAZ_DIR = os.path.join(SNIMKE_DIR, "sigurnost-preglednika")
TIMEOUT_MS = int(os.environ.get(
    "PRAPROD_BROWSER_SECURITY_TIMEOUT_MS", "30000"))
RAZMAK_HOST_S = 2.0

# Tekstovi crvene Safe Browsing obavijesti (en/hr) i vrsta
# prijetnje koju označavaju. Redoslijed je važan: specifičnije
# prije općenitijeg.
OBAVIJESTI = (
    ("phishing", ("deceptive site ahead", "phishing",
                  "zavaravajuće mrežno mjesto",
                  "krađa podataka")),
    ("malware", ("the site ahead contains malware",
                 "contains malware", "malware ahead",
                 "sadrži zlonamjerni softver",
                 "zlonamjerni softver")),
    ("unwanted_software", ("the site ahead contains harmful "
                           "programs", "unwanted software",
                           "štetne programe",
                           "neželjeni softver")),
    ("social_engineering", ("social engineering",
                            "društveni inženjering")),
    ("harmful_download", ("this file is dangerous",
                          "dangerous download",
                          "ova je datoteka opasna")),
    ("deceptive", ("deceptive site", "zavaravajuća stranica")),
    ("unknown", ("site ahead is dangerous",
                 "dangerous site ahead",
                 "mrežno mjesto je opasno",
                 "opasno mrežno mjesto",
                 "back to safety", "natrag na sigurnost")),
)

# Safe Browsing Lookup API vrste prijetnji -> šifrarnik.
API_VRSTE = {
    "MALWARE": "malware",
    "SOCIAL_ENGINEERING": "phishing",
    "UNWANTED_SOFTWARE": "unwanted_software",
    "POTENTIALLY_HARMFUL_APPLICATION": "harmful_download",
}


def prepoznaj_obavijest(tekst, url=""):
    """Tekst/URL stranice -> (vrsta, dokaz) ili (None, None).

    Crvena obavijest živi na chrome-error stranici; prepoznaje
    se po tekstu obavijesti, ne po sadržaju same stranice.
    """
    t = (tekst or "").lower()
    if "chrome-error" not in (url or "") and not any(
            znak in t for znak in ("back to safety",
                                   "natrag na sigurnost",
                                   "deceptive site ahead",
                                   "the site ahead")):
        # Obična stranica koja spominje malware nije nalaz.
        if "details" not in t or "safe browsing" not in t:
            return None, None
    for vrsta, znakovi in OBAVIJESTI:
        for znak in znakovi:
            if znak in t:
                return vrsta, znak
    if "chrome-error" in (url or ""):
        return "unknown", "chrome-error"
    return None, None


def chrome_putanja():
    """Google Chrome (Safe Browsing) ako je instaliran."""
    for kandidat in (os.environ.get("PRAPROD_CHROME"),
                     shutil.which("google-chrome"),
                     shutil.which("google-chrome-stable"),
                     "/usr/bin/google-chrome"):
        if kandidat and os.path.exists(kandidat):
            return kandidat
    return None


def safe_browsing_api(url, kljuc=None, otvori=None):
    """Safe Browsing Lookup API -> vrsta prijetnje ili None.

    Bez ključa u okruženju ne radi ništa (None)."""
    kljuc = kljuc or os.environ.get("SAFE_BROWSING_API_KEY")
    if not kljuc:
        return None
    tijelo = json.dumps({
        "client": {"clientId": "praprod", "clientVersion": "1.0"},
        "threatInfo": {
            "threatTypes": list(API_VRSTE),
            "platformTypes": ["ANY_PLATFORM"],
            "threatEntryTypes": ["URL"],
            "threatEntries": [{"url": url}],
        }}).encode()
    zahtjev = urllib.request.Request(
        "https://safebrowsing.googleapis.com/v4/threatMatches:find"
        f"?key={kljuc}", data=tijelo,
        headers={"Content-Type": "application/json"})
    otvori = otvori or urllib.request.urlopen
    with otvori(zahtjev, timeout=15) as odgovor:
        podaci = json.loads(odgovor.read().decode())
    for pogodak in podaci.get("matches") or []:
        vrsta = API_VRSTE.get(pogodak.get("threatType"))
        if vrsta:
            return vrsta
    return None


# URLhaus (abuse.ch) lokalni popis zlonamjernih URL-ova
# (ADR 0115, endpoint ADR 0117): otvorena alternativa Google
# usluzi, bez kvote po upitu jer se provjera radi lokalno.
# Popis se obnavlja najviše svakih 5 minuta i samo u okviru
# pobiranja s uključenom vrstom (bez samostalnih poslova,
# ADR 0105). Stari endpoint za csv_recent ukinut je
# (HTTP 410); novi export nosi Auth-Key u putanji URL-a, pa
# se URL s ključem nikad ne zapisuje u log ni bazu.
URLHAUS_URL = os.environ.get(
    "URLHAUS_CSV_URL",
    "https://urlhaus-api.abuse.ch/v2/files/exports/"
    "{kljuc}/recent.csv")
URLHAUS_DIR = os.environ.get("URLHAUS_DIR", "/opt/praprod/urlhaus")
URLHAUS_OSVJEZI_S = 300

# URLhaus vrste prijetnji -> šifrarnik; nepoznata vrsta
# upisuje se sama kao „čeka opis“.
URLHAUS_VRSTE = {
    "malware_download": "malware",
    "malware": "malware",
}


def _normaliziraj_url(url):
    """URL bez sheme/www/završne kose crte, host malim slovima."""
    dijelovi = urllib.parse.urlsplit(
        url if "//" in (url or "") else "//" + (url or ""))
    host = (dijelovi.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    put = dijelovi.path.rstrip("/")
    upit = f"?{dijelovi.query}" if dijelovi.query else ""
    return host, f"{host}{put}{upit}"


def parsiraj_urlhaus_csv(tekst):
    """CSV popis -> (po_urlu, po_hostu) rječnici nalaza.

    Stupci: id,dateadded,url,url_status,last_online,threat,
    tags,urlhaus_link,reporter. Samo aktivni (online) zapisi;
    tags zna nositi naziv obitelji zlonamjernog softvera."""
    po_urlu, po_hostu = {}, {}
    redovi = [r for r in (tekst or "").splitlines()
              if r.strip() and not r.startswith("#")]
    for red in csv.reader(io.StringIO("\n".join(redovi))):
        if len(red) < 7:
            continue
        url, status, threat, tags = \
            red[2].strip(), red[3].strip(), red[5].strip(), \
            red[6].strip()
        if status and status != "online":
            continue
        host, norm = _normaliziraj_url(url)
        if not host:
            continue
        nalaz = {"vrsta": URLHAUS_VRSTE.get(threat, threat
                                            or "malware"),
                 "naziv": tags.split(",")[0].strip() or None,
                 "url": url}
        po_urlu.setdefault(norm, nalaz)
        po_hostu.setdefault(host, nalaz)
    return po_urlu, po_hostu


def _bez_kljuca(tekst, kljuc):
    """Poruka bez ključa i bez URL-a koji ga nosi (ADR 0117):
    greška dohvata zapisuje se u bazu i log, ključ ne smije
    završiti ni u jednom od njih."""
    poruka = re.sub(r"https?://\S+", "***", str(tekst))
    for tajna in (kljuc, urllib.parse.quote(kljuc or "",
                                             safe="")):
        if tajna:
            poruka = poruka.replace(tajna, "***")
    return poruka


def dohvati_urlhaus(kljuc=None, otvori=None):
    """Dohvati CSV popis s novog export endpointa (ADR 0117);
    bez ključa vraća None (popis se od listopada 2026. ne
    daje bez besplatnog Auth-Keya). Ključ ide u putanju
    URL-a; greška se diže sanitizirana, bez ključa i URL-a."""
    kljuc = kljuc or os.environ.get("URLHAUS_AUTH_KEY")
    if not kljuc:
        return None
    url = URLHAUS_URL.replace(
        "{kljuc}", urllib.parse.quote(kljuc, safe=""))
    zahtjev = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT})
    otvori = otvori or urllib.request.urlopen
    try:
        with otvori(zahtjev, timeout=180) as odgovor:
            return odgovor.read().decode("utf-8", "replace")
    except Exception as e:
        raise RuntimeError(
            "URLhaus dohvat nije uspio: "
            + _bez_kljuca(f"{type(e).__name__}: {e}", kljuc)
        ) from None


def urlhaus_popis(sada=None, dohvati=None, direktorij=None):
    """Lokalni popis, osvježen najviše svakih 5 minuta.

    Vraća (po_urlu, po_hostu, napomena). Bez ključa i bez
    lokalnog popisa napomena kaže da provjera nije rađena;
    greška dohvata uz postojeći lokalni popis koristi stari
    popis, bez popisa diže iznimku (završna greška posla,
    ADR 0105)."""
    sada = time.time() if sada is None else sada
    direktorij = direktorij or URLHAUS_DIR
    putanja = os.path.join(direktorij, "recent.csv")
    starost = None
    if os.path.exists(putanja):
        starost = sada - os.path.getmtime(putanja)
    if starost is None or starost >= URLHAUS_OSVJEZI_S:
        try:
            tekst = (dohvati or dohvati_urlhaus)()
        except Exception:
            if starost is None:
                raise
            tekst = None  # stari lokalni popis i dalje vrijedi
        if tekst:
            os.makedirs(direktorij, exist_ok=True)
            privremena = putanja + ".tmp"
            with open(privremena, "w", encoding="utf-8") as f:
                f.write(tekst)
            os.replace(privremena, putanja)
            starost = 0
        elif starost is None:
            return {}, {}, "URLhaus: ključ nije postavljen, " \
                           "provjera nije rađena"
    with open(putanja, encoding="utf-8", errors="replace") as f:
        po_urlu, po_hostu = parsiraj_urlhaus_csv(f.read())
    return po_urlu, po_hostu, None


def urlhaus_provjera(url, popis):
    """Stranica u popisu -> (vrsta, dokaz, naziv) ili None.

    Točan URL jači je dokaz od samog hosta; host na popisu
    označava domenu za voditeljevu potvrdu."""
    po_urlu, po_hostu, _ = popis
    host, norm = _normaliziraj_url(url)
    if norm in po_urlu:
        n = po_urlu[norm]
        return n["vrsta"], f"URLhaus: točan URL {n['url']}", \
            n["naziv"]
    if host in po_hostu:
        n = po_hostu[host]
        return n["vrsta"], \
            f"URLhaus: host na popisu ({n['url']})", n["naziv"]
    return None


def mete(conn, limit=0):
    """Stranice pobiranja s uključenom Sigurnošću preglednika
    koje još nisu provjerene; FIFO po pobiranju (ADR 0072).
    Opseg: naslovnice (level=1) ili sve stranice. Samo
    pobrane stranice (200, robots dopušteno)."""
    sql = """SELECT p.id AS page_id, p.url, p.level,
                    cd.id AS crawling_domain_id, cd.crawling_id
             FROM page p
             JOIN crawling_domain cd
                  ON cd.id = p.crawling_domain_id
             JOIN crawling c ON c.id = cd.crawling_id
                  AND c.job_browser_security
                  AND c.status NOT IN ('paused','draft')
             WHERE cd.alias_of_id IS NULL
               AND p.status_code = 200
               AND p.robots_allowed
               AND (c.browser_security_scope = 'sve'
                    OR p.level = 1)
               AND NOT EXISTS (
                   SELECT 1 FROM page_browser_security s
                   WHERE s.page_id = p.id)
             ORDER BY cd.crawling_id, p.id"""
    if limit:
        sql += f" LIMIT {int(limit)}"
    return conn.execute(sql).fetchall()


def _tip_id(conn, code):
    """Šifrarnik: poznati ostaje, nepoznat „čeka opis“."""
    red = conn.execute(
        "INSERT INTO browser_security_finding_type "
        "(code, category, name_hr, name_en) VALUES (%s,'virus',%s,%s) "
        "ON CONFLICT (code) DO UPDATE SET "
        "last_seen_at = CURRENT_TIMESTAMP RETURNING id",
        (code, code, code)).fetchone()
    return red["id"]


def zapisi(conn, meta, status, vrsta=None, metoda=None,
           dokaz=None, snimka=None, snimka_hash=None,
           greska=None, naziv=None):
    tip_id = _tip_id(conn, vrsta) if vrsta else None
    conn.execute(
        """INSERT INTO page_browser_security
           (page_id, crawling_domain_id, status, finding_type_id,
            threat_name, method, evidence, screenshot_path,
            screenshot_hash, error)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
           ON CONFLICT (page_id) DO UPDATE SET
            status = EXCLUDED.status,
            finding_type_id = EXCLUDED.finding_type_id,
            threat_name = EXCLUDED.threat_name,
            method = EXCLUDED.method,
            evidence = EXCLUDED.evidence,
            screenshot_path = EXCLUDED.screenshot_path,
            screenshot_hash = EXCLUDED.screenshot_hash,
            error = EXCLUDED.error,
            checked_at = CURRENT_TIMESTAMP""",
        (meta["page_id"], meta["crawling_domain_id"], status,
         tip_id, naziv or vrsta, metoda, dokaz, snimka,
         snimka_hash, greska))
    if status == "nalaz":
        # Flag na domeni za brzu statistiku (odluka vlasnika).
        conn.execute(
            "UPDATE crawling_domain "
            "SET browser_security_flag = TRUE WHERE id = %s",
            (meta["crawling_domain_id"],))


def provjeri_stranicu(stranica, url, snimka_uvijek=False):
    """Otvori stranicu preglednikom -> (vrsta, dokaz, snimka).

    Snimka (bytes) radi se samo kad je nalaz prepoznat ili
    kad je stranica već na URLhaus popisu (dokaz nalaza)."""
    try:
        stranica.goto(url, timeout=TIMEOUT_MS,
                      wait_until="domcontentloaded")
    except Exception:
        # Interstitial zna prekinuti navigaciju; tekst se i
        # dalje može pročitati s chrome-error stranice.
        pass
    stranica.wait_for_timeout(1500)
    try:
        tekst = stranica.inner_text("body", timeout=5000)
    except Exception:
        tekst = ""
    vrsta, dokaz = prepoznaj_obavijest(tekst, stranica.url)
    snimka = None
    if vrsta or snimka_uvijek:
        try:
            snimka = stranica.screenshot(type="jpeg", quality=80)
        except Exception:
            snimka = None
    return vrsta, dokaz, snimka


def obradi_batch(limit=20, provjeri=None, api_provjera=None,
                 popis=None):
    import psycopg
    from psycopg.rows import dict_row
    obradjeno = 0
    with psycopg.connect(DB, row_factory=dict_row) as conn:
        redovi = mete(conn, limit)
        if not redovi:
            return 0
        # URLhaus popis dohvaća se jednom po batchu, u okviru
        # pobiranja (ADR 0115); greška dohvata bez lokalnog
        # popisa završna je greška ovih stranica (ADR 0105).
        if popis is None:
            try:
                popis = urlhaus_popis()
            except Exception as e:
                for meta in redovi:
                    zapisi(conn, meta, "greska",
                           greska=f"URLhaus popis nedostupan: "
                                  f"{e}"[:500])
                    obradjeno += 1
                conn.commit()
                return obradjeno
        preglednik = kontekst = pw = None
        if provjeri is None:
            if os.path.isdir("/opt/praprod/ms-playwright"):
                os.environ.setdefault(
                    "PLAYWRIGHT_BROWSERS_PATH",
                    "/opt/praprod/ms-playwright")
            from playwright.sync_api import sync_playwright
            pw = sync_playwright().start()
            chrome = chrome_putanja()
            argumenti = {"headless": True,
                         "args": ["--no-sandbox"]}
            if chrome:
                argumenti["executable_path"] = chrome
            preglednik = pw.chromium.launch(**argumenti)
            kontekst = preglednik.new_context(
                viewport={"width": 1280, "height": 800},
                user_agent=USER_AGENT, locale="hr-HR",
                accept_downloads=False)
            metoda_preglednika = ("chrome" if chrome
                                  else "chromium")
        zadnji_host = {}
        try:
            for meta in redovi:
                # Pauza usred batcha: stranica ostaje neprovjerena.
                stanje = conn.execute(
                    "SELECT c.status, c.job_browser_security "
                    "FROM crawling c WHERE c.id = %s",
                    (meta["crawling_id"],)).fetchone()
                if (not stanje or stanje["status"] in
                        ("paused", "draft")
                        or not stanje["job_browser_security"]):
                    continue
                host = meta["url"].split("/")[2] \
                    if "//" in meta["url"] else ""
                cekanje = RAZMAK_HOST_S - (
                    time.time() - zadnji_host.get(host, 0))
                if cekanje > 0:
                    time.sleep(cekanje)
                zadnji_host[host] = time.time()
                try:
                    pogodak = urlhaus_provjera(meta["url"],
                                               popis)
                    if provjeri is not None:
                        vrsta, dokaz, snimka = provjeri(meta)
                        metoda = "test"
                    else:
                        stranica = kontekst.new_page()
                        try:
                            vrsta, dokaz, snimka = \
                                provjeri_stranicu(
                                    stranica, meta["url"],
                                    snimka_uvijek=bool(pogodak))
                        finally:
                            stranica.close()
                        metoda = metoda_preglednika
                    naziv = None
                    if not vrsta and pogodak:
                        vrsta, dokaz, naziv = pogodak
                        metoda = "urlhaus"
                    if not vrsta:
                        api_vrsta = (api_provjera
                                     or safe_browsing_api)(
                                         meta["url"])
                        if api_vrsta:
                            vrsta, dokaz = api_vrsta, \
                                "Safe Browsing Lookup API"
                            metoda = "safe-browsing-api"
                    if vrsta:
                        rel = hash_ = None
                        if snimka:
                            os.makedirs(DOKAZ_DIR, exist_ok=True)
                            rel = os.path.join(
                                "sigurnost-preglednika",
                                f"stranica-{meta['page_id']}.jpg")
                            with open(os.path.join(
                                    SNIMKE_DIR, rel), "wb") as f:
                                f.write(snimka)
                            hash_ = hashlib.sha256(
                                snimka).hexdigest()
                        zapisi(conn, meta, "nalaz", vrsta,
                               metoda, dokaz, rel, hash_,
                               naziv=naziv)
                        print(f"NALAZ {vrsta} {meta['url']}",
                              flush=True)
                    else:
                        zapisi(conn, meta, "ok", metoda=metoda,
                               dokaz=popis[2])
                    obradjeno += 1
                except Exception as e:
                    # Završna greška ovog pobiranja (ADR 0105).
                    conn.rollback()
                    try:
                        zapisi(conn, meta, "greska",
                               greska=str(e)[:500])
                        conn.commit()
                        obradjeno += 1
                    except Exception:
                        conn.rollback()
                    print(f"sigurnost preglednika stranica "
                          f"{meta['page_id']}: greška zapisana: "
                          f"{e}", flush=True)
                    continue
                conn.commit()
        finally:
            if preglednik:
                preglednik.close()
            if pw:
                pw.stop()
    return obradjeno


def run_trajan(limit=20, poll_s=30, max_ciklusa=None,
               spavaj=time.sleep, obradi=None):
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
    ap = argparse.ArgumentParser(
        description="Sigurnost preglednika")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--trajni", action="store_true")
    ap.add_argument("--poll-seconds", type=int, default=30)
    args = ap.parse_args()
    if args.trajni:
        run_trajan(limit=args.limit, poll_s=args.poll_seconds)
    else:
        print(f"obrađeno stranica: {obradi_batch(args.limit)}")


if __name__ == "__main__":
    main()
