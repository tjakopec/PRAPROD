"""Statistika domene iz crawling_domain (ADR 0038).

Trajni worker puni HTTP telemetriju, DNS i WHOIS podatke domena
završenih poslova pobiranja (done/failed/blocked_robots/skipped).
Pauzirano i nacrt pobiranje se ne obrađuje, završeno smije dovršiti
(ADR 0022). Oznaka domain_stats_checked_at sprječava vrtenje; noviji
enddate domene traži novu provjeru. Samo standardna biblioteka:
urllib (HTTP), socket DNS upiti i WHOIS na portu 43.
Pokretanje: python scripts/statistika_domene.py --trajni [--limit N]
Okruženje: DATABASE_URL.
"""
import argparse, json, os, re, socket, ssl, struct, time
import urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone

DB = os.environ.get("DATABASE_URL", "dbname=praprod_db user=praprod host=127.0.0.1")
DNS_POSLUZITELJ = os.environ.get("PRAprod_DNS", "1.1.1.1")
# Geolokacija IP-a (ADR 0059/0067): lokalna IP2Location LITE DB11
# .mmdb baza (CC BY-SA 4.0, ops/preuzmi-geo-bazu.sh) kao primarni
# izvor; DB-IP City Lite ostaje pričuva kad DB11 nema zapis. DB-IP
# je cijeli CARNet prostor vezao uz Zagreb (ffos Osijek i unidu
# Dubrovnik prikazani kao Zagreb), DB11 daje točan grad. Jednom po
# IP-u u ip_geolocation — puno domena dijeli isti IP.
GEO_BAZA = os.environ.get(
    "PRAPROD_GEO_BAZA",
    "/opt/praprod/geo/IP2LOCATION-LITE-DB11.mmdb")
GEO_PRICUVA = os.environ.get("PRAPROD_GEO_PRICUVA",
                             "/opt/praprod/geo/dbip-city-lite.mmdb")
GEO_IZVOR = "IP2Location LITE DB11"
GEO_IZVOR_PRICUVA = "DB-IP City Lite (pričuva)"
_geo_citaci = {}
_geo_pokusano = set()


def skraceno(vrijednost, duljina):
    """Tekst skraćen na duljinu varchar stupca (ADR 0082).

    Vanjski podaci (HTTP razlog/zaglavlja, WHOIS, geolokacija) mogu
    biti dulji od stupca: npr. urllib razlog beskonačne petlje
    preusmjeravanja dulji je od status_reason VARCHAR(100), upis je
    padao, domena ostajala prva u redu i worker se restartirao u
    petlji. Puno zaglavlje ostaje u response_headers_jsonb."""
    if vrijednost is None:
        return None
    return str(vrijednost)[:duljina]


def geo_citac(putanja=None):
    putanja = putanja or GEO_BAZA
    if putanja not in _geo_pokusano:
        _geo_pokusano.add(putanja)
        try:
            import maxminddb
            _geo_citaci[putanja] = maxminddb.open_database(putanja)
        except Exception as greska:  # nema baze/paketa: geo se preskace
            print(f"geo baza nedostupna ({putanja}): {greska}", flush=True)
    return _geo_citaci.get(putanja)


def geo_iz_zapisa(zapis):
    """IP2Location/DB-IP MMDB zapis -> polja ip_geolocation (ili None)."""
    if not zapis:
        return None
    lokacija = zapis.get("location") or {}
    drzava = zapis.get("country") or {}
    grad = zapis.get("city") or {}
    if lokacija.get("latitude") is None and not drzava.get("iso_code"):
        return None
    return {
        "latitude": lokacija.get("latitude"),
        "longitude": lokacija.get("longitude"),
        "country_code": drzava.get("iso_code"),
        "country_name": (drzava.get("names") or {}).get("en"),
        "city_name": (grad.get("names") or {}).get("en"),
        "time_zone": lokacija.get("time_zone"),
    }


def _geo_lookup(ip):
    """(geo, izvor): IP2Location DB11 primarno, DB-IP pričuva."""
    for putanja, izvor in ((GEO_BAZA, GEO_IZVOR),
                           (GEO_PRICUVA, GEO_IZVOR_PRICUVA)):
        citac = geo_citac(putanja)
        if citac is None:
            continue
        try:
            geo = geo_iz_zapisa(citac.get(str(ip)))
        except Exception:
            geo = None
        if geo is not None:
            return geo, izvor
    return None, GEO_IZVOR


def upisi_geolokaciju(conn, ip, osvjezi=False):
    """Jednom po IP-u (dijele ga domene). osvjezi=True ponovno
    razrješava i postojeći zapis (zamjena izvora ADR 0067)."""
    if not ip:
        return False
    if not osvjezi:
        postoji = conn.execute(
            "SELECT 1 FROM ip_geolocation WHERE ip_address = %s::inet",
            (str(ip),)).fetchone()
        if postoji:
            return False
    if geo_citac() is None and geo_citac(GEO_PRICUVA) is None:
        return False
    geo, izvor = _geo_lookup(ip)
    if geo is None:
        # nepoznat IP: zabiljezi pokusaj da se ne vrti svaki ciklus
        geo = {"latitude": None, "longitude": None, "country_code": None,
               "country_name": None, "city_name": None, "time_zone": None}
    conn.execute(
        """INSERT INTO ip_geolocation
             (ip_address, latitude, longitude, country_code, country_name,
              city_name, time_zone, source, checked_at)
           VALUES (%s::inet, %s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
           ON CONFLICT (ip_address) DO UPDATE SET
             latitude = EXCLUDED.latitude,
             longitude = EXCLUDED.longitude,
             country_code = EXCLUDED.country_code,
             country_name = EXCLUDED.country_name,
             city_name = EXCLUDED.city_name,
             time_zone = EXCLUDED.time_zone,
             source = EXCLUDED.source,
             checked_at = EXCLUDED.checked_at""",
        (str(ip), geo["latitude"], geo["longitude"],
         skraceno(geo["country_code"], 2),
         skraceno(geo["country_name"], 100),
         skraceno(geo["city_name"], 150),
         skraceno(geo["time_zone"], 64), skraceno(izvor, 100)))
    return True


def dopuni_geolokacije(conn, limit=200):
    """IP-ovi domena (ne pauzirano/nacrt) bez geo zapisa, sa starim
    DB-IP izvorom (prije ADR 0067) ili zapisom starijim od 30 dana."""
    redovi = conn.execute(
        """SELECT DISTINCT ip FROM (
             SELECT cd.ipv4_address AS ip FROM crawling_domain cd
             JOIN crawling c ON c.id = cd.crawling_id
                  AND c.status NOT IN ('paused','draft')
             WHERE cd.ipv4_address IS NOT NULL
             UNION
             SELECT cd.ipv6_address FROM crawling_domain cd
             JOIN crawling c ON c.id = cd.crawling_id
                  AND c.status NOT IN ('paused','draft')
             WHERE cd.ipv6_address IS NOT NULL) s
           LEFT JOIN ip_geolocation g ON g.ip_address = s.ip
           WHERE g.ip_address IS NULL
              OR g.source = 'DB-IP City Lite'
              OR g.checked_at < CURRENT_TIMESTAMP - interval '30 days'
           LIMIT %s""", (int(limit),)).fetchall()
    return sum(1 for red in redovi
               if upisi_geolokaciju(conn, red["ip"], osvjezi=True))


def osvjezi_sve_geolokacije(conn, limit=100000):
    """Ponovno razriješi sve postojeće IP-ove (zamjena izvora)."""
    redovi = conn.execute(
        "SELECT ip_address AS ip FROM ip_geolocation LIMIT %s",
        (int(limit),)).fetchall()
    return sum(1 for red in redovi
               if upisi_geolokaciju(conn, red["ip"], osvjezi=True))

# ------------------------------------------------------- cloud sustavi
# Domena iza CDN/cloud sustava (ADR 0070): anycast IP rubnog
# poslužitelja, geolokacija tog IP-a nije lokacija ustanove
# (Cloudflare -> San Francisco). Detekcija: HTTP zaglavlja pri
# dohvaćanju domene (hvata i pružatelje bez objavljenih raspona)
# i službeni IP rasponi pružatelja iz lokalne datoteke
# (ops/preuzmi-cloud-raspone.sh, bez vanjskog API-ja po IP-u).
# Ugrađeni Cloudflare rasponi pričuva su dok datoteke nema.
CLOUD_RASPONI_DATOTEKA = os.environ.get(
    "PRAPROD_CLOUD_RASPONI", "/opt/praprod/geo/cloud-rasponi.json")
_CLOUD_RASPONI_UGRAĐENI = {
    "cloudflare": [
        "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22",
        "103.31.4.0/22", "141.101.64.0/18", "108.162.192.0/18",
        "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22",
        "198.41.128.0/17", "162.158.0.0/15", "104.16.0.0/13",
        "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22",
        "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32",
        "2405:b500::/32", "2405:8100::/32", "2a06:98c0::/29",
        "2c0f:f248::/32"],
    "wordpress": ["192.0.64.0/18"],
}
_cloud_rasponi = None


def cloud_rasponi():
    """{kod sustava: [ip_network, ...]} iz datoteke + ugrađeni."""
    global _cloud_rasponi
    if _cloud_rasponi is None:
        import ipaddress
        sirovi = {k: list(v) for k, v in _CLOUD_RASPONI_UGRAĐENI.items()}
        try:
            with open(CLOUD_RASPONI_DATOTEKA, encoding="utf-8") as f:
                iz_datoteke = json.load(f)
            for kod, rasponi in (iz_datoteke or {}).items():
                if isinstance(rasponi, list) and rasponi:
                    sirovi[kod] = rasponi
        except Exception:
            pass  # nema datoteke: ugrađeni rasponi
        _cloud_rasponi = {}
        for kod, rasponi in sirovi.items():
            mreze = []
            for raspon in rasponi:
                try:
                    mreze.append(ipaddress.ip_network(raspon))
                except ValueError:
                    continue
            if mreze:
                _cloud_rasponi[kod] = mreze
    return _cloud_rasponi


def cloud_iz_ipa(ip):
    """Kod cloud sustava kojem IP pripada po službenim rasponima."""
    if not ip:
        return None
    import ipaddress
    try:
        adresa = ipaddress.ip_address(str(ip))
    except ValueError:
        return None
    for kod, mreze in cloud_rasponi().items():
        if any(adresa.version == mreza.version and adresa in mreza
               for mreza in mreze):
            return kod
    return None


def cloud_iz_zaglavlja(zaglavlja):
    """Kod cloud sustava iz HTTP zaglavlja odgovora (ili None).
    Zaglavlja su dict kako ih je poslužitelj poslao (različita
    veličina slova), zato se ključevi spuštaju na mala slova."""
    if not zaglavlja:
        return None
    if isinstance(zaglavlja, str):
        try:
            zaglavlja = json.loads(zaglavlja)
        except ValueError:
            return None
    z = {str(k).lower(): str(v).lower() for k, v in zaglavlja.items()}
    server = z.get("server", "")
    if "cf-ray" in z or "cloudflare" in server:
        return "cloudflare"
    if "x-amz-cf-id" in z or "x-amz-cf-pop" in z:
        return "cloudfront"
    if "x-served-by" in z and z["x-served-by"].startswith("cache-"):
        return "fastly"
    if "x-akamai-transformed" in z or "akamaighost" in server \
            or "akamai" in server:
        return "akamai"
    if "x-azure-ref" in z or "x-fd-healthprobe" in z:
        return "azure_front_door"
    if "x-iinfo" in z or "imperva" in server:
        return "imperva"
    if "x-sucuri-id" in z or "x-sucuri-cache" in z:
        return "sucuri"
    if "cdn-pullzone" in z or "bunnycdn" in server:
        return "bunnycdn"
    if "x-ac" in z or "x-hacker" in z:
        return "wordpress"
    return None


def detektiraj_cloud(zaglavlja=None, *ipovi):
    """(kod, izvor detekcije): zaglavlja prvo (specifičnija),
    pa službeni IP rasponi. (None, None) = nije cloud sustav."""
    kod = cloud_iz_zaglavlja(zaglavlja)
    if kod:
        return kod, "zaglavlje"
    for ip in ipovi:
        kod = cloud_iz_ipa(ip)
        if kod:
            return kod, "ip-raspon"
    return None, None


def _cloud_id_sql():
    # Samo aktivan sustav iz šifrarnika dobiva oznaku; deaktiviran
    # sustav u šifrarniku znači da se nove oznake ne upisuju.
    return ("(SELECT id FROM cloud_system "
            "WHERE code = %s AND is_active)")


def upisi_cloud_ip(conn, ip, kod, izvor):
    """Oznaka cloud sustava jednom po IP-u uz geolokaciju."""
    if not ip:
        return
    conn.execute(
        # checked_at u prošlosti: geo zapis još nema koordinata pa
        # ga dopuni_geolokacije mora pokupiti odmah, ne za 30 dana.
        f"""INSERT INTO ip_geolocation
              (ip_address, source, checked_at, cloud_system_id,
               cloud_detection_source, cloud_checked_at)
            VALUES (%s::inet, %s, TIMESTAMP 'epoch', {_cloud_id_sql()},
                    %s, CURRENT_TIMESTAMP)
            ON CONFLICT (ip_address) DO UPDATE SET
              cloud_system_id = EXCLUDED.cloud_system_id,
              cloud_detection_source = EXCLUDED.cloud_detection_source,
              cloud_checked_at = EXCLUDED.cloud_checked_at""",
        (str(ip), GEO_IZVOR, kod, izvor))


def dopuni_cloud(conn, limit=500):
    """Naknadna provjera postojećih podataka (ADR 0070): domene
    sa statistikom bez cloud provjere detektiraju se iz spremljenih
    HTTP zaglavlja i IP raspona, IP-ovi bez provjere ili stariji
    od 30 dana iz raspona. Pauzirano/nacrt se ne obrađuje."""
    obradjeno = 0
    redovi = conn.execute(
        """SELECT cd.id, cd.ipv4_address, cd.ipv6_address,
                  cd.response_headers_jsonb
           FROM crawling_domain cd
           JOIN crawling c ON c.id = cd.crawling_id
                AND c.status NOT IN ('paused','draft')
           WHERE cd.cloud_checked_at IS NULL
             AND cd.domain_stats_checked_at IS NOT NULL
           ORDER BY cd.crawling_id, cd.id LIMIT %s""", (int(limit),)).fetchall()
    for red in redovi:
        kod, izvor = detektiraj_cloud(
            red["response_headers_jsonb"], red["ipv4_address"],
            red["ipv6_address"])
        conn.execute(
            f"""UPDATE crawling_domain SET
                  cloud_system_id = {_cloud_id_sql()},
                  cloud_detection_source = %s,
                  cloud_checked_at = CURRENT_TIMESTAMP
                WHERE id = %s""", (kod, izvor, red["id"]))
        if kod:
            upisi_cloud_ip(conn, red["ipv4_address"], kod, izvor)
            upisi_cloud_ip(conn, red["ipv6_address"], kod, izvor)
        obradjeno += 1
    ip_redovi = conn.execute(
        """SELECT ip_address AS ip FROM ip_geolocation
           WHERE cloud_checked_at IS NULL
              OR (cloud_checked_at
                  < CURRENT_TIMESTAMP - interval '30 days'
                  AND coalesce(cloud_detection_source, '') <> 'zaglavlje')
           LIMIT %s""", (int(limit),)).fetchall()
    for red in ip_redovi:
        kod = cloud_iz_ipa(red["ip"])
        upisi_cloud_ip(conn, red["ip"], kod,
                       "ip-raspon" if kod else None)
        obradjeno += 1
    return obradjeno


def host_domene(domainname, realurl, is_subdomain):
    if is_subdomain and realurl:
        host = urllib.parse.urlparse(realurl).hostname
        if host:
            return host.removeprefix("www.")
    return (domainname or "").strip().lower().removeprefix("www.")


def host_kandidati(domainname, realurl, is_subdomain):
    """Hostovi za HTTP telemetriju redom: host iz realurl-a (stvarni
    host, npr. www), pa www.<domena>, pa gola domena. Gola domena
    često nema A zapis pa telemetrija ostaje prazna (unidu.hr)."""
    registrirani = host_domene(domainname, realurl, is_subdomain)
    kandidati = []
    if realurl:
        host = urllib.parse.urlparse(realurl).hostname
        if host:
            kandidati.append(host.lower())
    if not is_subdomain and registrirani:
        kandidati.append(f"www.{registrirani}")
    if registrirani:
        kandidati.append(registrirani)
    jedinstveni = []
    for host in kandidati:
        if host not in jedinstveni:
            jedinstveni.append(host)
    return jedinstveni


def tld_i_tip(host):
    if host.endswith(".com.hr"):
        return "com.hr", "com_hr"
    if host.endswith(".from.hr"):
        return "from.hr", "from_hr"
    if host.endswith(".hr"):
        return "hr", "free_hr"
    dijelovi = host.rsplit(".", 1)
    return (dijelovi[1] if len(dijelovi) == 2 else "unknown"), "unknown"


# --------------------------------------------------------------- DNS
TIPOVI = {"A": 1, "NS": 2, "MX": 15, "TXT": 16, "AAAA": 28, "DS": 43,
          "RRSIG": 46, "DNSKEY": 48, "CAA": 257}

# Uobičajeni DKIM selektori (ADR 0099): selektor se izvana ne može
# otkriti pa se ispituju nazivi koje koriste veliki pružatelji pošte.
# Nepostojanje među njima ne dokazuje da DKIM ne postoji.
DKIM_SELEKTORI = ("default", "google", "selector1", "selector2",
                  "s1", "s2", "dkim", "mail", "k1", "k2", "mandrill",
                  "sendgrid", "mailjet", "pm", "protonmail", "zoho",
                  "everlytickey1", "everlytickey2", "sig1", "smtp")


def _ime_u_paket(ime):
    return b"".join(bytes([len(d)]) + d.encode() for d in ime.split(".") if d) + b"\x00"


def _procitaj_ime(paket, poz):
    dijelovi, skok, vidjeno = [], None, 0
    while poz < len(paket):
        duljina = paket[poz]
        if duljina == 0:
            poz += 1
            break
        if duljina & 0xC0 == 0xC0:
            if skok is None:
                skok = poz + 2
            poz = struct.unpack(">H", paket[poz:poz + 2])[0] & 0x3FFF
            vidjeno += 1
            if vidjeno > 20:
                break
            continue
        dijelovi.append(paket[poz + 1:poz + 1 + duljina].decode("utf-8", "replace"))
        poz += 1 + duljina
    return ".".join(dijelovi), (skok if skok is not None else poz)


def dns_upit(ime, tip, posuzitelj=None, timeout=3.0):
    """Minimalni DNS upit (UDP); vraća popis tekstualnih vrijednosti."""
    posuzitelj = posuzitelj or DNS_POSLUZITELJ
    upit = struct.pack(">HHHHHH", 0x5052, 0x0100, 1, 0, 0, 0)
    upit += _ime_u_paket(ime) + struct.pack(">HH", TIPOVI[tip], 1)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(timeout)
        s.sendto(upit, (posuzitelj, 53))
        paket, _ = s.recvfrom(65535)
    if len(paket) < 12:
        return []
    _, _, qd, an, _, _ = struct.unpack(">HHHHHH", paket[:12])
    poz = 12
    for _ in range(qd):
        _, poz = _procitaj_ime(paket, poz)
        poz += 4
    rez = []
    for _ in range(an):
        _, poz = _procitaj_ime(paket, poz)
        if poz + 10 > len(paket):
            break
        rtip, _, _, rdlen = struct.unpack(">HHIH", paket[poz:poz + 10])
        poz += 10
        rdata = paket[poz:poz + rdlen]
        if rtip == TIPOVI[tip]:
            if tip == "A" and rdlen == 4:
                rez.append(socket.inet_ntoa(rdata))
            elif tip == "AAAA" and rdlen == 16:
                rez.append(socket.inet_ntop(socket.AF_INET6, rdata))
            elif tip in ("NS",):
                rez.append(_procitaj_ime(paket, poz)[0])
            elif tip == "MX" and rdlen > 2:
                pref = struct.unpack(">H", rdata[:2])[0]
                rez.append(f"{pref} {_procitaj_ime(paket, poz + 2)[0]}")
            elif tip == "TXT":
                dijelovi, i = [], 0
                while i < rdlen:
                    n = rdata[i]
                    dijelovi.append(rdata[i + 1:i + 1 + n].decode("utf-8", "replace"))
                    i += 1 + n
                rez.append("".join(dijelovi))
            elif tip == "CAA" and rdlen > 2:
                # flags(1) + tag duljina(1) + tag + vrijednost
                tag_len = rdata[1]
                tag = rdata[2:2 + tag_len].decode("utf-8", "replace")
                vrijednost = rdata[2 + tag_len:].decode("utf-8", "replace")
                rez.append(f'{rdata[0]} {tag} "{vrijednost}"')
            else:
                rez.append(rdata.hex())
        poz += rdlen
    return rez


def nadredena_domena(host):
    """Registrirana domena za nasljeđivanje DMARC-a: zadnje dvije
    oznake, tri za com.hr/from.hr/iz.hr i slične javne sufikse."""
    dijelovi = (host or "").split(".")
    if len(dijelovi) > 2 and ".".join(dijelovi[-2:]) in (
            "com.hr", "from.hr", "iz.hr", "name.hr"):
        return ".".join(dijelovi[-3:])
    return ".".join(dijelovi[-2:]) if len(dijelovi) > 2 else host


def _txt_zapis(sigurno, ime, pocetak):
    return next((t for t in sigurno(ime, "TXT")
                 if t.lower().startswith(pocetak)), None)


def _mta_sts_policy(host, dohvat=None):
    """Policy datoteka https://mta-sts.<host>/.well-known/mta-sts.txt
    (RFC 8461): najviše 4 kB teksta, greška = None (nalaz, ne pad)."""
    dohvat = dohvat or urllib.request.urlopen
    try:
        zahtjev = urllib.request.Request(
            f"https://mta-sts.{host}/.well-known/mta-sts.txt",
            headers={"User-Agent": "PRAPROD/1.0"})
        with dohvat(zahtjev, timeout=5) as odgovor:
            tijelo = odgovor.read(4096)
        tekst = tijelo.decode("utf-8", "replace").strip()
        return tekst if "version:" in tekst.lower() else None
    except Exception:
        return None


def dns_posta_podaci(host, sigurno, dohvat_policy=None):
    """DNS sigurnost pošte (ADR 0099): DKIM selektori, MTA-STS,
    TLS-RPT, BIMI i CAA. DMARC se nasljeđuje s registrirane domene
    kad poddomena nema vlastiti zapis (RFC 7489)."""
    dmarc = _txt_zapis(sigurno, f"_dmarc.{host}", "v=dmarc1")
    nadredena = nadredena_domena(host)
    if not dmarc and nadredena != host:
        dmarc = _txt_zapis(sigurno, f"_dmarc.{nadredena}", "v=dmarc1")
    dkim = [s for s in DKIM_SELEKTORI
            if any("v=dkim1" in t.lower() or "p=" in t.lower()
                   for t in sigurno(f"{s}._domainkey.{host}", "TXT"))]
    mta_sts = _txt_zapis(sigurno, f"_mta-sts.{host}", "v=stsv1")
    return {
        "dmarc_record": dmarc,
        "dkim_selectors": dkim,
        "mta_sts_record": mta_sts,
        "mta_sts_policy": (_mta_sts_policy(host, dohvat_policy)
                           if mta_sts else None),
        "tls_rpt_record": _txt_zapis(sigurno, f"_smtp._tls.{host}", "v=tlsrptv1"),
        "bimi_record": _txt_zapis(sigurno, f"default._bimi.{host}", "v=bimi1"),
        "caa_records": sorted(sigurno(host, "CAA")),
    }


def dns_podaci(host, dohvat_policy=None):
    def sigurno(ime, tip):
        try:
            return dns_upit(ime, tip)
        except Exception:
            return []
    txt = sigurno(host, "TXT")
    ips = sigurno(host, "A") + sigurno(host, "AAAA")
    posta = dns_posta_podaci(host, sigurno, dohvat_policy)
    return {
        "ns_records": sigurno(host, "NS"),
        "mx_records": sorted(sigurno(host, "MX")),
        "txt_records": txt,
        "spf_record": next((t for t in txt if t.lower().startswith("v=spf1")), None),
        "dnssec_enabled": bool(sigurno(host, "DS") or sigurno(host, "DNSKEY")),
        "resolved_ips": ips,
        **posta,
    }


# --------------------------------------------------------------- WHOIS
def whois_tekst(host, timeout=10.0):
    if host.endswith(".hr"):
        posuzitelj = "whois.dns.hr"
    else:
        posuzitelj = "whois.iana.org"
    with socket.create_connection((posuzitelj, 43), timeout=timeout) as s:
        s.sendall((host + "\r\n").encode())
        dijelovi = []
        while True:
            blok = s.recv(8192)
            if not blok:
                break
            dijelovi.append(blok)
    return b"".join(dijelovi).decode("utf-8", "replace"), posuzitelj


def _datum(tekst):
    if not tekst:
        return None
    tekst = tekst.strip().replace("Z", "+00:00")
    for oblik in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d %H:%M:%S%z", "%Y-%m-%d"):
        try:
            d = datetime.strptime(tekst, oblik)
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def parsiraj_whois(tekst, posuzitelj):
    polja, ns = {}, []
    for redak in tekst.splitlines():
        if ":" not in redak or redak.startswith("%"):
            continue
        kljuc, vrijednost = redak.split(":", 1)
        kljuc, vrijednost = kljuc.strip().lower(), vrijednost.strip()
        if kljuc in ("name server", "nserver"):
            ns.append(vrijednost.split()[0].rstrip("."))
        elif vrijednost and kljuc not in polja:
            polja[kljuc] = vrijednost
    ime = polja.get("registrant name") or polja.get("registrant")
    adresa = ", ".join(x for x in (polja.get("registrant street"),
                                   polja.get("registrant postal code"),
                                   polja.get("registrant city"),
                                   polja.get("registrant country")) if x) or None
    nisko = (ime or "").lower()
    if any(x in nisko for x in ("d.o.o", "j.d.o.o", "obrt", "d.d.", "fakultet",
                                "sveučilište", "škola", "skola", "grad ",
                                "općina", "ministarstvo", "institut")):
        tip = "pravna osoba"
    elif any(x in nisko for x in ("udruga", "savez", "klub")):
        tip = "udruga"
    elif ime:
        tip = "fizička osoba"
    else:
        tip = None
    stvaranje = _datum(polja.get("creation date") or polja.get("created"))
    return {
        "registered_at_carnet": stvaranje.date() if stvaranje else None,
        "registrant_type": tip,
        "whois_server": polja.get("registrar whois server") or posuzitelj,
        "registrar_url": polja.get("registrar url"),
        "whois_updated_at": _datum(polja.get("updated date")),
        "whois_expiration_at": _datum(
            polja.get("registrar registration expiration date")
            or polja.get("registry expiry date") or polja.get("expires")),
        "registrant_name": ime,
        "registrant_address": adresa,
        "name_servers": ns,
        "whois_full_dump_jsonb": json.dumps(
            {"polja": polja, "name_servers": ns, "tekst": tekst},
            ensure_ascii=False),
    }


def whois_podaci(host):
    try:
        tekst, posuzitelj = whois_tekst(host)
        return parsiraj_whois(tekst, posuzitelj)
    except Exception:
        return None


# --------------------------------------------------------------- HTTP
class _Preusmjeravanje(urllib.request.HTTPRedirectHandler):
    def __init__(self):
        self.lanac = []

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.lanac.append(f"{code} -> {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _detektirano_kodiranje(tip, tijelo):
    """Kodiranje odgovora: charset iz Content-Type zaglavlja, BOM,
    meta oznaka u HTML-u, pa provjera je li tekst valjan UTF-8.
    Bez toga detected_encoding ostaje prazan za poslužitelje koji
    charset ne šalju u zaglavlju (npr. samo text/html)."""
    m = re.search(r"charset=[\"']?([\w-]+)", tip or "", re.I)
    if m:
        return m.group(1)
    if tijelo.startswith(b"\xef\xbb\xbf"):
        return "UTF-8"
    if tijelo.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "UTF-16"
    m = re.search(rb"charset\s*=\s*[\"']?([\w-]+)", tijelo[:4096], re.I)
    if m:
        return m.group(1).decode("ascii", "ignore") or None
    if tijelo and (not tip or tip.lower().startswith(("text/", "application/xhtml"))):
        try:
            tijelo.decode("utf-8")
            return "UTF-8"
        except UnicodeDecodeError:
            return None
    return None


def _popuni_http(rez, odgovor, status, razlog, pocetak, lanac):
    """Ista telemetrija za uspješan odgovor i HTTP grešku (403/503):
    status_reason, response_time_ms, detected_encoding i
    content_length_bytes ne smiju ostati prazni kad odgovor postoji."""
    try:
        tijelo = odgovor.read(2_000_000)
    except Exception:
        tijelo = b""
    zaglavlja = dict(odgovor.headers.items()) if odgovor.headers else {}
    kolacici = [{"name": v.split("=", 1)[0].strip(),
                 "value": v.split("=", 1)[1].split(";")[0]
                 if "=" in v else ""}
                for k, v in (odgovor.headers.items() if odgovor.headers else [])
                if k.lower() == "set-cookie"]
    tip = zaglavlja.get("Content-Type", "")
    duljina = zaglavlja.get("Content-Length", "")
    rez.update({
        "realurl": odgovor.geturl(), "status_code": status,
        "status_reason": razlog,
        "response_time_ms": round((time.monotonic() - pocetak) * 1000, 2),
        "detected_encoding": _detektirano_kodiranje(tip, tijelo),
        "content_length_bytes": int(duljina) if duljina.isdigit()
        else len(tijelo),
        "redirect_chain": lanac,
        "server_header": zaglavlja.get("Server"),
        "content_type_header": tip or None,
        "response_headers_jsonb": json.dumps(zaglavlja, ensure_ascii=False),
        "cookies_jsonb": json.dumps(kolacici, ensure_ascii=False),
        "remarks": _napomena_statusa(status, zaglavlja, tijelo)})
    return rez


def _napomena_statusa(status, zaglavlja, tijelo):
    """403 s JS provjerom je bot zaštita, ne pravo pristupa
    (ADR 0090): preglednik prolazi, crawler ima fallback pravim
    preglednikom, a vlasnik mrežnog mjesta može dopustiti
    PRAPROD crawler u pravilima zaštite."""
    napomena = f"Status Code: {status}"
    if status in (403, 429, 503):
        mitigated = any(
            k.lower() == "cf-mitigated"
            and "challenge" in str(v).lower()
            for k, v in (zaglavlja or {}).items())
        tekst = (tijelo or b"")[:65536].decode(
            "utf-8", "ignore").lower()
        if mitigated or "just a moment" in tekst or \
                "challenge-platform" in tekst:
            napomena += ("; bot zaštita (JS provjera, npr. Cloudflare "
                         "challenge) — nije pravo pristupa; pobiranje "
                         "ima fallback pravim preglednikom, vlasnik "
                         "može dopustiti PRAPROD crawler")
    return napomena


def http_podaci(host, user_agent="PRAPROD", provjeri_certifikat=True):
    rez = {"realurl": None, "status_code": None, "status_reason": None,
           "response_time_ms": None, "detected_encoding": None,
           "content_length_bytes": None, "redirect_chain": [],
           "server_header": None, "content_type_header": None,
           "response_headers_jsonb": "{}", "cookies_jsonb": "[]",
           "remarks": None, "ssl_greska": None, "host": host}
    rukovatelj = _Preusmjeravanje()
    kontekst = None if provjeri_certifikat else ssl._create_unverified_context()
    otvarac = urllib.request.build_opener(
        rukovatelj, urllib.request.HTTPSHandler(context=kontekst))
    zahtjev = urllib.request.Request(
        f"https://{host}/", headers={"User-Agent": user_agent or "PRAPROD"})
    pocetak = time.monotonic()
    try:
        with otvarac.open(zahtjev, timeout=15) as odgovor:
            _popuni_http(rez, odgovor, odgovor.status, odgovor.reason,
                         pocetak, rukovatelj.lanac)
    except urllib.error.HTTPError as greska:
        _popuni_http(rez, greska, greska.code, greska.reason,
                     pocetak, rukovatelj.lanac)
    except Exception as greska:
        rez["remarks"] = f"Greška: {str(greska)[:200]}"
        razlog = getattr(greska, "reason", greska)
        if isinstance(razlog, ssl.SSLError) or "SSL" in str(greska) \
                or "CERTIFICATE" in str(greska).upper():
            rez["ssl_greska"] = str(greska)[:200]
    return rez


def http_telemetrija(kandidati, user_agent="PRAPROD", dohvat=None):
    """Prvi kandidat s HTTP statusom pobjeđuje. Kod SSL greške drugi
    pokušaj bez provjere certifikata samo radi telemetrije, uz
    napomenu u remarks (nepotpun certifikatni lanac, npr. unizd.hr)."""
    dohvat = dohvat or http_podaci
    zadnji = None
    for host in kandidati:
        rez = dohvat(host, user_agent)
        rez.setdefault("host", host)
        if rez.get("status_code") is not None:
            return rez
        if rez.get("ssl_greska"):
            pricuvni = dohvat(host, user_agent, False)
            pricuvni.setdefault("host", host)
            if pricuvni.get("status_code") is not None:
                pricuvni["remarks"] = (
                    f"Status Code: {pricuvni['status_code']}; "
                    f"SSL greška: {rez['ssl_greska']} "
                    "(telemetrija dohvaćena bez provjere certifikata)")
                return pricuvni
            zadnji = pricuvni
        else:
            zadnji = rez
    return zadnji


# --------------------------------------------------------------- worker
def mete(conn, limit=0):
    sql = """SELECT cd.id, cd.crawling_id, d.domainname, cd.realurl,
                    cd.is_subdomain, c.user_agent
             FROM crawling_domain cd
             JOIN crawling c ON c.id = cd.crawling_id
                  AND c.status NOT IN ('paused','draft')
             JOIN domain_history dh ON dh.id = cd.domain_history_id
             JOIN domains d ON d.id = dh.domain_id
             WHERE cd.status IN ('done','failed','blocked_robots','skipped')
               AND (cd.domain_stats_checked_at IS NULL
                    OR cd.mail_security_checked_at IS NULL
                    OR cd.domain_stats_checked_at < cd.enddate
                    OR (cd.domain_stats_checked_at
                        < CURRENT_TIMESTAMP - interval '24 hours'
                        AND (cd.status_code IS NULL
                             OR cd.status_reason IS NULL
                             OR cd.response_time_ms IS NULL
                             OR cd.detected_encoding IS NULL
                             OR cd.content_length_bytes IS NULL)))
             ORDER BY cd.crawling_id, cd.id"""
    if limit:
        sql += f" LIMIT {int(limit)}"
    return conn.execute(sql).fetchall()


def pobiranje_obradivo(conn, crawling_id):
    red = conn.execute("SELECT status FROM crawling WHERE id = %s",
                       (crawling_id,)).fetchone()
    return bool(red and red["status"] not in ("paused", "draft"))


def obradi_domenu(conn, meta):
    host = host_domene(meta["domainname"], meta["realurl"], meta["is_subdomain"])
    tld, tip = tld_i_tip(host)
    http = http_telemetrija(
        host_kandidati(meta["domainname"], meta["realurl"],
                       meta["is_subdomain"]),
        meta.get("user_agent")) or {}
    dns = dns_podaci(host)
    whois = whois_podaci(host) or {}
    # IP adrese s hosta koji se stvarno dohvaća (npr. www), DNS/WHOIS
    # ostaju na registriranoj domeni.
    ips = dns["resolved_ips"]
    if http.get("host") and http["host"] != host:
        def sigurno(tip):
            try:
                return dns_upit(http["host"], tip)
            except Exception:
                return []
        ips = sigurno("A") + sigurno("AAAA") or ips
    ipv4 = next((ip for ip in ips if ":" not in ip), None)
    ipv6 = next((ip for ip in ips if ":" in ip), None)
    # Cloud sustav (ADR 0070): oznaka na domeni iz zaglavlja
    # odgovora ili službenih IP raspona pružatelja.
    cloud_kod, cloud_izvor = detektiraj_cloud(
        http.get("response_headers_jsonb"), ipv4, ipv6)
    conn.execute(
        f"""UPDATE crawling_domain SET
             cloud_system_id = {_cloud_id_sql()},
             cloud_detection_source = %s,
             cloud_checked_at = CURRENT_TIMESTAMP,
             realurl = COALESCE(realurl, %s),
             remarks = %s,
             domain_type = %s, tld = %s,
             status_code = %s, status_reason = %s, response_time_ms = %s,
             detected_encoding = %s, content_length_bytes = %s,
             redirect_chain = %s, server_header = %s,
             content_type_header = %s, response_headers_jsonb = %s::jsonb,
             cookies_jsonb = %s::jsonb, ipv4_address = %s, ipv6_address = %s,
             registered_at_carnet = %s, registrant_type = %s,
             whois_server = %s, registrar_url = %s, whois_updated_at = %s,
             whois_expiration_at = %s, registrant_name = %s,
             registrant_address = %s, name_servers = %s,
             whois_full_dump_jsonb = %s::jsonb,
             ns_records = %s, mx_records = %s, txt_records = %s,
             spf_record = %s, dmarc_record = %s, dnssec_enabled = %s,
             dkim_selectors = %s, mta_sts_record = %s,
             mta_sts_policy = %s, tls_rpt_record = %s,
             bimi_record = %s, caa_records = %s,
             mail_security_checked_at = CURRENT_TIMESTAMP,
             resolved_ips = %s, domain_stats_checked_at = CURRENT_TIMESTAMP
           WHERE id = %s""",
        (cloud_kod, skraceno(cloud_izvor, 30),
         http.get("realurl"), http.get("remarks"),
         skraceno(tip, 50), skraceno(tld, 20),
         http.get("status_code"), skraceno(http.get("status_reason"), 100),
         http.get("response_time_ms"),
         skraceno(http.get("detected_encoding"), 50),
         http.get("content_length_bytes"),
         http.get("redirect_chain") or [],
         skraceno(http.get("server_header"), 255),
         skraceno(http.get("content_type_header"), 255),
         http.get("response_headers_jsonb") or "{}",
         http.get("cookies_jsonb") or "[]", ipv4, ipv6,
         whois.get("registered_at_carnet"),
         skraceno(whois.get("registrant_type"), 50),
         skraceno(whois.get("whois_server"), 255),
         skraceno(whois.get("registrar_url"), 255),
         whois.get("whois_updated_at"), whois.get("whois_expiration_at"),
         whois.get("registrant_name"), whois.get("registrant_address"),
         whois.get("name_servers") or [],
         whois.get("whois_full_dump_jsonb") or "{}",
         dns["ns_records"], dns["mx_records"], dns["txt_records"],
         dns["spf_record"], dns["dmarc_record"], dns["dnssec_enabled"],
         dns.get("dkim_selectors") or [], dns.get("mta_sts_record"),
         dns.get("mta_sts_policy"), dns.get("tls_rpt_record"),
         dns.get("bimi_record"), dns.get("caa_records") or [],
         ips, meta["id"]))
    upisi_geolokaciju(conn, ipv4)
    upisi_geolokaciju(conn, ipv6)
    if cloud_kod:
        upisi_cloud_ip(conn, ipv4, cloud_kod, cloud_izvor)
        upisi_cloud_ip(conn, ipv6, cloud_kod, cloud_izvor)
    return host


def obradi_batch(limit=20):
    import psycopg
    from psycopg.rows import dict_row
    obradjeno = 0
    with psycopg.connect(DB, row_factory=dict_row) as conn:
        for meta in mete(conn, limit):
            if not pobiranje_obradivo(conn, meta["crawling_id"]):
                continue
            try:
                host = obradi_domenu(conn, meta)
                conn.commit()
            except Exception as greska:
                # Jedna domena ne smije srušiti worker ni blokirati
                # ostale u batchu (ADR 0082): bilježi i preskoči,
                # domena se ponovno pokuša u sljedećem ciklusu.
                conn.rollback()
                print(f"domena {meta['id']} {meta.get('domainname')}: "
                      f"greška statistike, preskačem: {greska}",
                      flush=True)
                continue
            obradjeno += 1
            print(f"domena {meta['id']} {host}: statistika upisana", flush=True)
        try:
            novih_geo = dopuni_geolokacije(conn)
            if novih_geo:
                conn.commit()
                print(f"geolokacija: {novih_geo} novih IP-ova", flush=True)
        except Exception as greska:
            conn.rollback()
            print(f"geolokacija: greška, preskačem: {greska}", flush=True)
        try:
            cloud_provjera = dopuni_cloud(conn)
            if cloud_provjera:
                conn.commit()
                print(f"cloud sustavi: provjereno {cloud_provjera}",
                      flush=True)
        except Exception as greska:
            conn.rollback()
            print(f"cloud sustavi: greška, preskačem: {greska}",
                  flush=True)
    return obradjeno


def run_trajan(limit=20, poll_s=30, max_ciklusa=None, spavaj=time.sleep,
               obradi=None):
    obradi = obradi or (lambda: obradi_batch(limit))
    ukupno = ciklusi = 0
    while max_ciklusa is None or ciklusi < max_ciklusa:
        ciklusi += 1
        try:
            obradjeno = obradi() or 0
        except Exception as greska:
            # Worker ne pada zbog prolazne greške (baza/mreža):
            # čeka poll i pokuša ponovno umjesto restart petlje.
            print(f"statistika domene: greška ciklusa: {greska}",
                  flush=True)
            obradjeno = 0
        ukupno += obradjeno
        if limit and obradjeno >= limit:
            continue
        if max_ciklusa is None or ciklusi < max_ciklusa:
            spavaj(poll_s)
    return ukupno


def main():
    ap = argparse.ArgumentParser(description="Statistika domene po pobiranju")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--trajni", action="store_true")
    ap.add_argument("--poll-seconds", type=int, default=30)
    args = ap.parse_args()
    if args.trajni:
        run_trajan(limit=args.limit, poll_s=args.poll_seconds)
    else:
        print(f"obrađeno domena: {obradi_batch(args.limit)}")


if __name__ == "__main__":
    main()
