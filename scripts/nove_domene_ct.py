"""Nove .hr domene iz Certificate Transparency logova (PRAPROD korak 6).

Izvor: vlastiti CertStream poslužitelj na ffosaiju (certstream-server-rust
1.8.1, systemd praprod-certstream, samo 127.0.0.1:18080) koji prati sve
Chrome-trusted CT logove; ovaj sakupljač čita njegov SSE lite tok filtriran
na domenu "hr" (server-side filtar, pa preko mreže dolaze samo .hr
certifikati, oko 15 u minuti) i upisuje u PostgreSQL. Identificiramo se
User-Agentom projekta i prema CT logovima (CERTSTREAM_USER_AGENT) i prema
lokalnom toku. Položaji u logovima čuvaju se u
/opt/praprod/certstream/state.json, pa restart ne gubi mjesto; nakon
prekida poslužitelj nadoknađuje propuštene zapise.

Zašto ne crt.sh: upit za cijeli "%.hr" na crt.sh webu vraća 502, a u
javnoj PostgreSQL bazi (guest, statement timeout oko minute,
certificate_identity ukinuta u korist FTS indeksa, ct_log_entry se ne
puni od 2026-10-20) ni upiti podijeljeni po zadnjem znaku domene ni po
particiji isteka ne završavaju unutar timeouta (provjereno 2026-12-29).
Javni Calidog CertStream tok tada je bio nijem. Zato vlastiti poslužitelj.

Što znači "nova": domena (registrabilna, npr. primjer.hr ili
primjer.com.hr) čiji je certifikat viđen u CT logu, a u našoj bazi je
još nije bilo. To NIJE dokaz da je domena tek registrirana — certifikat
može biti obnova ili prvi certifikat stare domene. Što dulje pratimo,
to je oznaka pouzdanija. Domene iz uzorka od 100 (praprod_snapshot)
označuju se u_uzorku. Povijesni dohvat unatrag (7 dana) iz toka nije
moguć: praćenje kreće od pokretanja poslužitelja.

Pohrana (PostgreSQL praprod_db):
- praprod_nova_domena: domena (PK), prvi_put_videno / zadnji_put_videno
  (submission_timestamp CT zapisa), izvor, primjer_host, u_uzorku,
  prvi_dohvat (kad smo je mi prvi put upisali)
- praprod_ct_certifikat: (cert_kljuc=SHA-256 otisak, domena) PK, host,
  entry_timestamp, not_before, not_after, izdavatelj
- praprod_ct_dohvat: dnevni nadzorni zapis (cron 05:00, --dnevni-izvjestaj)

Pokretanje (ffosai; systemd praprod-ct-sakupljac, stalno):
  set -a && . /etc/praprod/praprod.env && set +a
  /opt/praprod/venv/bin/python scripts/nove_domene_ct.py
Opcije: --trajanje-s N (ograničeno sakupljanje, test), --suho (bez upisa),
--dnevni-izvjestaj (brojevi zadnja 24 h + zdravlje CertStreama, za cron).
Okruženje: DATABASE_URL, CERTSTREAM_URL.
"""
import argparse, json, os, re, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))
try:
    from utils.etika import USER_AGENT
except Exception:  # izvan repozitorija
    USER_AGENT = ("PRAPROD/1.0 (+https://praprod.ffos.hr; "
                  "istrazivacko pobiranje .hr domene)")

DB = os.environ.get("DATABASE_URL", "dbname=praprod_db user=praprod host=127.0.0.1")
IZVOR = "CertStream (CT logovi)"
CERTSTREAM_URL = os.environ.get(
    "CERTSTREAM_URL",
    "http://127.0.0.1:18080/sse?stream=lite&domain=hr")

# Drugorazinske .hr zone ispod kojih je registrabilna domena trećerazinska
# (npr. primjer.com.hr, mup.gov.hr). Popis prema CARNET praksi.
ZONE_3 = {"com", "org", "net", "gov", "edu", "ac", "info", "name", "from",
          "iz", "bug", "carnet"}

SHEMA = """
CREATE TABLE IF NOT EXISTS praprod_nova_domena(
    domena text PRIMARY KEY,
    prvi_put_videno timestamptz NOT NULL,
    zadnji_put_videno timestamptz NOT NULL,
    izvor text NOT NULL,
    primjer_host text,
    u_uzorku boolean NOT NULL DEFAULT false,
    prvi_dohvat timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS praprod_ct_certifikat(
    cert_kljuc text NOT NULL,
    domena text NOT NULL REFERENCES praprod_nova_domena(domena),
    host text,
    entry_timestamp timestamptz,
    not_before timestamptz,
    not_after timestamptz,
    izdavatelj text,
    PRIMARY KEY(cert_kljuc, domena));
CREATE INDEX IF NOT EXISTS praprod_ct_certifikat_domena_idx
    ON praprod_ct_certifikat(domena);
CREATE TABLE IF NOT EXISTS praprod_ct_dohvat(
    id bigserial PRIMARY KEY,
    ts timestamptz NOT NULL DEFAULT now(),
    izvor text, od timestamptz, do_ts timestamptz,
    zapisa int, domena int, novih int, u_uzorku int, greska text);
"""

_OZNAKA = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?$")


def registrabilna_domena(host):
    """Host iz certifikata -> registrabilna .hr domena ili ''.

    '*.www.primjer.hr' -> 'primjer.hr'; 'mup.gov.hr' ostaje (zona gov.hr);
    'a.b.primjer.com.hr' -> 'primjer.com.hr'. Nevažeće i ne-.hr -> ''.
    """
    h = (host or "").strip().lower().rstrip(".")
    if h.startswith("*."):
        h = h[2:]
    if h.startswith("www."):
        h = h[4:]
    if not h.endswith(".hr") or len(h) > 253:
        return ""
    oznake = h.split(".")
    if len(oznake) < 2 or any(not _OZNAKA.match(o) or len(o) > 63
                              for o in oznake):
        return ""
    if len(oznake) >= 3 and oznake[-2] in ZONE_3:
        return ".".join(oznake[-3:])
    return ".".join(oznake[-2:])


def sazmi_zapise(redovi, domene_uzorka=()):
    """Deduplikacija CT zapisa po domeni.

    redovi: dictovi host/cert_kljuc/not_before/not_after/izdavatelj/
    entry_timestamp. Vraća {domena: {..., certifikati: {cert_kljuc: zapis}}}.
    Vrijeme viđenja = entry_timestamp, inače not_before.
    """
    uzorak = {registrabilna_domena(d) or d for d in domene_uzorka}
    rez = {}
    for r in redovi:
        domena = registrabilna_domena(r.get("host"))
        if not domena:
            continue
        host = (r.get("host") or "").strip().lower().lstrip("*.")
        ts = r.get("entry_timestamp") or r.get("not_before")
        if ts is None:
            continue
        if getattr(ts, "tzinfo", None) is None:  # x509_notbefore: UTC
            ts = ts.replace(tzinfo=timezone.utc)
        zapis = rez.setdefault(domena, {
            "domena": domena, "prvi_put_videno": ts,
            "zadnji_put_videno": ts, "primjer_host": host,
            "u_uzorku": domena in uzorak, "certifikati": {}})
        zapis["prvi_put_videno"] = min(zapis["prvi_put_videno"], ts)
        zapis["zadnji_put_videno"] = max(zapis["zadnji_put_videno"], ts)
        if len(host) < len(zapis["primjer_host"]):
            zapis["primjer_host"] = host
        cid = r.get("cert_kljuc")
        if cid is not None and cid not in zapis["certifikati"]:
            zapis["certifikati"][cid] = {
                "cert_kljuc": cid, "host": host,
                "entry_timestamp": r.get("entry_timestamp"),
                "not_before": r.get("not_before"),
                "not_after": r.get("not_after"),
                "izdavatelj": r.get("izdavatelj")}
    return rez


def _epoch(vrijednost):
    try:
        return datetime.fromtimestamp(float(vrijednost), tz=timezone.utc)
    except (TypeError, ValueError, OSError):
        return None


def zapisi_iz_poruke(poruka):
    """CertStream lite poruka -> redovi (host, cert_kljuc, vremena, izdavatelj).

    Samo .hr hostovi; ostale poruke (heartbeat, gap) daju prazan popis.
    Vrijeme viđenja je submission_timestamp (CT zapis), inače seen.
    """
    if not isinstance(poruka, dict) \
            or poruka.get("message_type") != "certificate_update":
        return []
    podaci = poruka.get("data") or {}
    list_cert = podaci.get("leaf_cert") or {}
    kljuc = (list_cert.get("sha256") or "").replace(":", "").lower()
    if not kljuc:
        return []
    izdavatelj = (list_cert.get("issuer") or {}).get("O") \
        or (list_cert.get("issuer") or {}).get("CN") or ""
    videno = _epoch(podaci.get("submission_timestamp")) \
        or _epoch(podaci.get("seen"))
    redovi = []
    for host in list_cert.get("all_domains") or []:
        if registrabilna_domena(host):
            redovi.append({
                "host": host, "cert_kljuc": kljuc,
                "entry_timestamp": videno,
                "not_before": _epoch(list_cert.get("not_before")),
                "not_after": _epoch(list_cert.get("not_after")),
                "izdavatelj": izdavatelj})
    return redovi


def sakupljaj(url=CERTSTREAM_URL, trajanje_s=None, suho=False,
              cekanje=time.sleep):
    """Čita SSE tok, upisuje .hr domene; ponovno spajanje s čekanjem.

    Vraća (poruka, zapisa, novih_domena). Bez trajanje_s radi stalno
    (systemd servis); s trajanjem završava i ispisuje sažetak (test).
    """
    uzorak = domene_uzorka()
    pocetak = time.monotonic()
    poruka = zapisa = novih = 0
    cekaj = 5
    while True:
        try:
            zahtjev = urllib.request.Request(
                url, headers={"User-Agent": USER_AGENT,
                              "Accept": "text/event-stream"})
            with urllib.request.urlopen(zahtjev, timeout=120) as tok:
                cekaj = 5
                print(f"spojen na CertStream tok: {url}", flush=True)
                for sirova in tok:
                    if trajanje_s and time.monotonic() - pocetak >= trajanje_s:
                        print(f"sažetak: poruka={poruka} zapisa={zapisa} "
                              f"novih_domena={novih}", flush=True)
                        return poruka, zapisa, novih
                    linija = sirova.decode("utf-8", "ignore").strip()
                    if not linija.startswith("data:"):
                        continue
                    try:
                        poruka_json = json.loads(linija[5:].strip())
                    except ValueError:
                        continue
                    if poruka_json.get("message_type") == "gap":
                        print(f"gap u toku: {poruka_json}", flush=True)
                        continue
                    redovi = zapisi_iz_poruke(poruka_json)
                    if not redovi:
                        continue
                    poruka += 1
                    zapisa += len(redovi)
                    sazetak = sazmi_zapise(redovi, uzorak)
                    if suho:
                        for domena in sorted(sazetak):
                            print(" ", domena,
                                  sazetak[domena]["prvi_put_videno"],
                                  flush=True)
                    else:
                        n, _ = upisi(sazetak, None, None, len(redovi))
                        novih += n
                    if poruka % 100 == 0:
                        print(f"poruka={poruka} zapisa={zapisa} "
                              f"novih_domena={novih}", flush=True)
        except Exception as ex:  # noqa: BLE001 - tok se ponovno spaja
            if trajanje_s and time.monotonic() - pocetak >= trajanje_s:
                print(f"sažetak: poruka={poruka} zapisa={zapisa} "
                      f"novih_domena={novih}", flush=True)
                return poruka, zapisa, novih
            print(f"tok prekinut ({str(ex)[:160]}); ponovno spajanje "
                  f"za {cekaj} s", flush=True)
            cekanje(cekaj)
            cekaj = min(cekaj * 2, 300)


def dnevni_izvjestaj():
    """Cron nadzor: zdravlje CertStreama + brojevi zadnja 24 h u dohvat zapis."""
    import psycopg
    zdravlje = ""
    try:
        zahtjev = urllib.request.Request(
            "http://127.0.0.1:18080/health",
            headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(zahtjev, timeout=10) as odgovor:
            zdravlje = odgovor.read().decode("utf-8", "ignore").strip()
    except Exception as ex:  # noqa: BLE001
        zdravlje = f"GREŠKA: {ex}"
    do_ts = datetime.now(timezone.utc)
    od = do_ts - timedelta(days=1)
    with psycopg.connect(DB) as conn:
        conn.execute(SHEMA)
        zapisa, domena, u_uzorku = conn.execute(
            """SELECT count(*), count(DISTINCT domena),
                      count(DISTINCT domena) FILTER (WHERE domena IN
                        (SELECT domena FROM praprod_nova_domena
                          WHERE u_uzorku))
               FROM praprod_ct_certifikat
               WHERE entry_timestamp >= %s""", (od,)).fetchone()
        novih = conn.execute(
            "SELECT count(*) FROM praprod_nova_domena "
            "WHERE prvi_dohvat >= %s", (od,)).fetchone()[0]
        conn.execute(
            """INSERT INTO praprod_ct_dohvat
               (izvor, od, do_ts, zapisa, domena, novih, u_uzorku, greska)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
            (IZVOR, od, do_ts, zapisa, domena, novih, u_uzorku,
             "" if zdravlje == "OK" else zdravlje[:500]))
    print(f"dnevni izvještaj: CertStream zdravlje={zdravlje}, "
          f"certifikata 24h={zapisa}, domena 24h={domena}, "
          f"novih domena 24h={novih}, u uzorku={u_uzorku}", flush=True)
    return 0 if zdravlje == "OK" else 1


def upisi(sazetak, od, do_ts, zapisa):
    """Upis u praprod_db; vraća (novih_domena, u_uzorku_domena)."""
    import psycopg
    novih = 0
    with psycopg.connect(DB) as conn:
        conn.execute(SHEMA)
        for zapis in sazetak.values():
            red = conn.execute(
                """INSERT INTO praprod_nova_domena
                   (domena, prvi_put_videno, zadnji_put_videno, izvor,
                    primjer_host, u_uzorku)
                   VALUES (%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (domena) DO UPDATE SET
                     prvi_put_videno = LEAST(
                       praprod_nova_domena.prvi_put_videno,
                       EXCLUDED.prvi_put_videno),
                     zadnji_put_videno = GREATEST(
                       praprod_nova_domena.zadnji_put_videno,
                       EXCLUDED.zadnji_put_videno),
                     u_uzorku = praprod_nova_domena.u_uzorku
                                OR EXCLUDED.u_uzorku
                   RETURNING (xmax = 0) AS je_nova""",
                (zapis["domena"], zapis["prvi_put_videno"],
                 zapis["zadnji_put_videno"], IZVOR, zapis["primjer_host"],
                 zapis["u_uzorku"])).fetchone()
            novih += 1 if red[0] else 0
            # CT domena ulazi i u katalog domena s izvorom 'ct' (korak 5)
            conn.execute(
                "INSERT INTO domains (domainname, source) VALUES (%s,'ct') "
                "ON CONFLICT (domainname) DO UPDATE SET "
                "source = COALESCE(domains.source, 'ct')",
                (zapis["domena"],))
            for cert in zapis["certifikati"].values():
                conn.execute(
                    """INSERT INTO praprod_ct_certifikat
                       (cert_kljuc, domena, host, entry_timestamp,
                        not_before, not_after, izdavatelj)
                       VALUES (%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (cert_kljuc, domena) DO NOTHING""",
                    (cert["cert_kljuc"], zapis["domena"], cert["host"],
                     cert["entry_timestamp"], cert["not_before"],
                     cert["not_after"], cert["izdavatelj"]))
        u_uzorku = sum(1 for z in sazetak.values() if z["u_uzorku"])
        if od is not None:
            conn.execute(
            """INSERT INTO praprod_ct_dohvat
               (izvor, od, do_ts, zapisa, domena, novih, u_uzorku)
               VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                (IZVOR, od, do_ts, zapisa, len(sazetak), novih, u_uzorku))
    return novih, u_uzorku


def domene_uzorka():
    """Domene iz uzorka (praprod_snapshot) za oznaku u_uzorku."""
    import psycopg
    try:
        with psycopg.connect(DB) as conn:
            if not conn.execute(
                    "SELECT to_regclass('praprod_snapshot')").fetchone()[0]:
                return []
            return [r[0] for r in conn.execute(
                "SELECT DISTINCT domena FROM praprod_snapshot "
                "WHERE domena IS NOT NULL")]
    except Exception:
        return []


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--trajanje-s", type=int, default=None,
                        help="ograničeno sakupljanje u sekundama (test)")
    parser.add_argument("--suho", action="store_true",
                        help="bez upisa u bazu")
    parser.add_argument("--dnevni-izvjestaj", action="store_true",
                        help="cron nadzor: zdravlje + brojevi zadnja 24 h")
    parser.add_argument("--url", default=CERTSTREAM_URL)
    args = parser.parse_args()
    if args.dnevni_izvjestaj:
        return dnevni_izvjestaj()
    sakupljaj(url=args.url, trajanje_s=args.trajanje_s, suho=args.suho)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
