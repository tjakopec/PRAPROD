"""Mrežna i DNS infrastruktura kao vrsta posla pobiranja (ADR 0125).

Opcija na pobiranju, zadano isključena (job_network_dns): vlasnik
je uključuje u postavkama pobiranja. Objedinjuje dosadašnju DNS
sigurnost pošte (ADR 0099: DNSSEC, SPF, DKIM selektori, DMARC,
MTA-STS, TLS-RPT, BIMI, CAA — isti kod kao statistika domene,
već izmjereno se ponovno koristi) s novim mjerenjima:

- IPv6 spremnost: AAAA zapis i stvarna dostupnost preko IPv6
  (TLS rukovanje na 443). Ako stroj nema IPv6 izlaz, dostupnost
  je nepoznata (NULL), ne lažno „ne radi“.
- ASN i pružatelj: Team Cymru DNS TXT (origin.asn.cymru.com),
  bez vanjskog API ključa; priručna memorija po IP-u i ASN-u u
  batchu jer na 150.000 domena mnoge dijele IP/pružatelja.
  Cloud sustav iz postojeće detekcije (ADR 0070) kad je poznat.
- HTTP/2: ALPN pregovaranje (h2) na 443; HTTP/3: najava preko
  Alt-Svc zaglavlja i/ili HTTPS (SVCB) DNS zapisa (alpn=h3) —
  dokaz je najava, ne puni QUIC dohvat.

Bez ponovnih pokušaja (ADR 0105): greška se zapiše kao završan
ishod i ide se dalje; pauzirano/nacrt se ne obrađuje, završeno
smije dovršiti, FIFO po pobiranju. Javno samo agregati.

Pokretanje: python scripts/mrezna_dns.py --trajni
Okruženje: DATABASE_URL.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import errno
import ipaddress
import os
import socket
import ssl
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import statistika_domene as sd  # noqa: E402

DB = os.environ.get("DATABASE_URL",
                    "dbname=praprod_db user=praprod host=127.0.0.1")
TIMEOUT_S = float(os.environ.get("PRAPROD_MREZNA_TIMEOUT_S", "5"))

# Priručna memorija batcha: IP -> ASN podaci, ASN -> naziv.
_asn_cache = {}
_asn_naziv_cache = {}


def _sigurno(ime, tip):
    try:
        return sd.dns_upit(ime, tip)
    except Exception:
        return []


def parsiraj_cymru_origin(txt):
    """'13335 | 104.16.0.0/12 | US | arin | 2014-03-28' -> dict."""
    dijelovi = [d.strip() for d in (txt or "").split("|")]
    if len(dijelovi) < 3 or not dijelovi[0].isdigit():
        return None
    return {"asn": int(dijelovi[0]), "ip_prefix": dijelovi[1] or None,
            "asn_country": (dijelovi[2] or None)}


def parsiraj_cymru_naziv(txt):
    """'13335 | US | arin | 2014-03-28 | CLOUDFLARENET, US' -> naziv."""
    dijelovi = [d.strip() for d in (txt or "").split("|")]
    return dijelovi[4] if len(dijelovi) > 4 and dijelovi[4] else None


def asn_za_ip(ip, upit=None):
    """ASN podaci za IP preko Team Cymru DNS-a (s memorijom)."""
    if ip in _asn_cache:
        return _asn_cache[ip]
    upit = upit or _sigurno
    adresa = ipaddress.ip_address(ip)
    if adresa.version == 4:
        ime = ".".join(reversed(ip.split("."))) + \
            ".origin.asn.cymru.com"
    else:
        nibble = adresa.exploded.replace(":", "")
        ime = ".".join(reversed(nibble)) + ".origin6.asn.cymru.com"
    rezultat = None
    for txt in upit(ime, "TXT"):
        rezultat = parsiraj_cymru_origin(txt)
        if rezultat:
            break
    if rezultat:
        asn = rezultat["asn"]
        if asn not in _asn_naziv_cache:
            naziv = None
            for txt in upit(f"AS{asn}.asn.cymru.com", "TXT"):
                naziv = parsiraj_cymru_naziv(txt)
                if naziv:
                    break
            _asn_naziv_cache[asn] = naziv
        rezultat["asn_name"] = _asn_naziv_cache[asn]
    _asn_cache[ip] = rezultat
    return rezultat


def ipv6_dostupnost(ipv6, host, spajanje=None):
    """(dostupno|None, napomena): TLS rukovanje na IPv6:443.

    None = ne može se provjeriti s ovog stroja (nema IPv6 izlaza),
    False = adresa postoji, ali se ne odaziva.
    """
    spajanje = spajanje or socket.create_connection
    try:
        with spajanje((ipv6, 443), timeout=TIMEOUT_S) as sirova:
            kontekst = ssl.create_default_context()
            with kontekst.wrap_socket(sirova, server_hostname=host):
                return True, None
    except OSError as e:
        if e.errno in (errno.ENETUNREACH, errno.EAFNOSUPPORT,
                       errno.EADDRNOTAVAIL):
            return None, "stroj nema IPv6 izlaz; dostupnost " \
                         "se ne može provjeriti"
        return False, f"IPv6:443 se ne odaziva ({e})"
    except Exception as e:  # TLS greška znači da se odazvao
        return True, f"IPv6 odaziv uz TLS napomenu: {e}"


def http_protokoli(host, ipv4=None):
    """(http2, alpn, alt_svc): ALPN na 443 + Alt-Svc zaglavlje."""
    alpn = alt_svc = None
    try:
        kontekst = ssl.create_default_context()
        kontekst.set_alpn_protocols(["h2", "http/1.1"])
        meta = ipv4 or host
        with socket.create_connection((meta, 443),
                                      timeout=TIMEOUT_S) as sirova:
            with kontekst.wrap_socket(
                    sirova, server_hostname=host) as tls:
                alpn = tls.selected_alpn_protocol()
                zahtjev = (f"HEAD / HTTP/1.1\r\nHost: {host}\r\n"
                           "User-Agent: PRAPROD/1.0\r\n"
                           "Connection: close\r\n\r\n")
                tls.sendall(zahtjev.encode())
                odgovor = b""
                while b"\r\n\r\n" not in odgovor and \
                        len(odgovor) < 65536:
                    blok = tls.recv(8192)
                    if not blok:
                        break
                    odgovor += blok
        for redak in odgovor.decode("iso-8859-1", "replace") \
                .splitlines():
            if redak.lower().startswith("alt-svc:"):
                alt_svc = redak.split(":", 1)[1].strip()[:500]
    except Exception:
        pass
    return (alpn == "h2" if alpn else None), alpn, alt_svc


def http3_najava(host, alt_svc, upit=None):
    """(http3, metoda): Alt-Svc h3 i/ili HTTPS zapis alpn=h3."""
    upit = upit or _sigurno
    metode = []
    if alt_svc and "h3" in alt_svc:
        metode.append("alt-svc")
    for zapis in upit(host, "HTTPS"):
        try:
            sirovo = bytes.fromhex(zapis)
        except ValueError:
            continue
        if b"h3" in sirovo:
            metode.append("https-zapis")
            break
    return bool(metode), ("+".join(metode) or None)


def izmjeri(meta, dns=None, asn_fn=None, ipv6_fn=None,
            http_fn=None, http3_fn=None):
    """Mjerenje jedne domene -> dict za domain_network_dns."""
    host = sd.host_domene(meta["domainname"], meta.get("realurl"),
                          meta.get("is_subdomain"))
    # Objedinjavanje: već izmjereni DNS iz statistike domene
    # (ADR 0099) ponovno se koristi; inače se mjeri istim kodom.
    if meta.get("mail_security_checked_at"):
        dns = {
            "ns_records": meta.get("ns_records") or [],
            "mx_records": meta.get("mx_records") or [],
            "spf_record": meta.get("spf_record"),
            "dmarc_record": meta.get("dmarc_record"),
            "dnssec_enabled": meta.get("dnssec_enabled"),
            "dkim_selectors": meta.get("dkim_selectors") or [],
            "mta_sts_record": meta.get("mta_sts_record"),
            "tls_rpt_record": meta.get("tls_rpt_record"),
            "bimi_record": meta.get("bimi_record"),
            "caa_records": meta.get("caa_records") or [],
            "resolved_ips": meta.get("resolved_ips") or [],
        }
        izvor_dns = "statistika domene"
    else:
        dns = dns if dns is not None else sd.dns_podaci(host)
        izvor_dns = "mjerenje vrste posla"
    # resolved_ips je inet[]: psycopg vraća IPv4Address/IPv6Address
    # objekte, ne stringove (uzrok restart-petlje 2027-01-01).
    ips = [str(ip) for ip in (dns.get("resolved_ips") or [])]
    if not ips:  # host može biti www; A/AAAA s njega
        ips = _sigurno(host, "A") + _sigurno(host, "AAAA")
    ipv4 = sorted({ip for ip in ips if ":" not in ip})
    ipv6 = sorted({ip for ip in ips if ":" in ip})
    rezultat = {
        "status": "ok" if (ipv4 or ipv6) else "bez-ip",
        "host": host, "ipv4_addresses": ipv4,
        "ipv6_addresses": ipv6, "ipv6_reachable": None,
        "ipv6_note": None, "asn": None, "asn_name": None,
        "asn_country": None, "ip_prefix": None,
        "dnssec_enabled": dns.get("dnssec_enabled"),
        "spf_record": dns.get("spf_record"),
        "dkim_selectors": dns.get("dkim_selectors") or [],
        "dmarc_record": dns.get("dmarc_record"),
        "mta_sts_record": dns.get("mta_sts_record"),
        "tls_rpt_record": dns.get("tls_rpt_record"),
        "bimi_record": dns.get("bimi_record"),
        "caa_records": dns.get("caa_records") or [],
        "ns_records": dns.get("ns_records") or [],
        "mx_records": dns.get("mx_records") or [],
        "http2": None, "http3": None, "http3_method": None,
        "alpn_protocol": None, "alt_svc": None,
        "note": f"DNS izvor: {izvor_dns}", "error": None,
    }
    if ipv6:
        dostupno, napomena = (ipv6_fn or ipv6_dostupnost)(
            ipv6[0], host)
        rezultat["ipv6_reachable"] = dostupno
        rezultat["ipv6_note"] = napomena
    meta_ip = ipv4[0] if ipv4 else (ipv6[0] if ipv6 else None)
    if meta_ip:
        try:
            asn = (asn_fn or asn_za_ip)(meta_ip)
        except Exception:
            asn = None
        if asn:
            rezultat.update({k: asn.get(k) for k in
                             ("asn", "asn_name", "asn_country",
                              "ip_prefix")})
        http2, alpn, alt_svc = (http_fn or http_protokoli)(
            host, ipv4[0] if ipv4 else None)
        rezultat["http2"] = http2
        rezultat["alpn_protocol"] = alpn
        rezultat["alt_svc"] = alt_svc
        http3, metoda = (http3_fn or http3_najava)(host, alt_svc)
        rezultat["http3"] = http3
        rezultat["http3_method"] = metoda
    return rezultat


def mete(conn, limit=0):
    """Domene pobiranja s uključenom vrstom, još neprovjerene;
    FIFO po pobiranju (ADR 0072), pauzirano/nacrt se preskače."""
    sql = """SELECT cd.id AS crawling_domain_id, cd.crawling_id,
                    d.domainname, cd.realurl, cd.is_subdomain,
                    cd.resolved_ips, cd.ns_records, cd.mx_records,
                    cd.spf_record, cd.dmarc_record,
                    cd.dnssec_enabled, cd.dkim_selectors,
                    cd.mta_sts_record, cd.tls_rpt_record,
                    cd.bimi_record, cd.caa_records,
                    cd.mail_security_checked_at, cd.cloud_system_id
             FROM crawling_domain cd
             JOIN crawling c ON c.id = cd.crawling_id
                  AND c.job_network_dns
                  AND c.status NOT IN ('paused','draft')
             JOIN domain_history dh ON dh.id = cd.domain_history_id
             JOIN domains d ON d.id = dh.domain_id
             WHERE cd.alias_of_id IS NULL
               AND cd.status IN ('done','failed','skipped')
               AND cd.network_dns_checked_at IS NULL
             ORDER BY cd.crawling_id, cd.id"""
    if limit:
        sql += f" LIMIT {int(limit)}"
    return conn.execute(sql).fetchall()


STUPCI = ("status", "host", "ipv4_addresses", "ipv6_addresses",
          "ipv6_reachable", "ipv6_note", "asn", "asn_name",
          "asn_country", "ip_prefix", "dnssec_enabled",
          "spf_record", "dkim_selectors", "dmarc_record",
          "mta_sts_record", "tls_rpt_record", "bimi_record",
          "caa_records", "ns_records", "mx_records", "http2",
          "http3", "http3_method", "alpn_protocol", "alt_svc",
          "note", "error")


POLJA_POPISA = ("ipv4_addresses", "ipv6_addresses", "dkim_selectors",
                "caa_records", "ns_records", "mx_records")


def zapisi(conn, meta, rezultat):
    # Zapis greške smije imati samo status/error; NOT NULL stupci
    # popisa dobivaju prazan popis, inače zapis greške ruši worker.
    vrijednosti = [rezultat.get(s) if rezultat.get(s) is not None
                   else ([] if s in POLJA_POPISA else None)
                   for s in STUPCI]
    conn.execute(
        "INSERT INTO domain_network_dns (crawling_domain_id, "
        "cloud_system_id, " + ", ".join(STUPCI) + ") VALUES (%s, %s, "
        + ", ".join(["%s"] * len(STUPCI)) + ") "
        "ON CONFLICT (crawling_domain_id) DO UPDATE SET "
        "cloud_system_id = EXCLUDED.cloud_system_id, "
        + ", ".join(f"{s} = EXCLUDED.{s}" for s in STUPCI)
        + ", checked_at = CURRENT_TIMESTAMP",
        (meta["crawling_domain_id"], meta.get("cloud_system_id"),
         *vrijednosti))
    conn.execute(
        "UPDATE crawling_domain SET network_dns_checked_at = "
        "CURRENT_TIMESTAMP, network_dns_error = %s WHERE id = %s",
        (rezultat.get("error"), meta["crawling_domain_id"]))


def obradi_domenu(meta, mjeri=None):
    import psycopg
    from psycopg.rows import dict_row
    try:
        rezultat = (mjeri or izmjeri)(meta)
    except Exception as e:  # završna greška, bez ponavljanja
        rezultat = {"status": "greska", "error": str(e)[:500]}
    try:
        with psycopg.connect(DB, row_factory=dict_row) as conn:
            zapisi(conn, meta, rezultat)
            conn.commit()
    except Exception as e:
        # Ni zapis ne smije srušiti batch/worker: domena se označi
        # završnom greškom (ADR 0105) i obrada ide dalje.
        print(f"mrezna-dns domena {meta['crawling_domain_id']}: "
              f"zapis nije uspio: {e}", flush=True)
        try:
            with psycopg.connect(DB) as conn:
                conn.execute(
                    "UPDATE crawling_domain SET "
                    "network_dns_checked_at = CURRENT_TIMESTAMP, "
                    "network_dns_error = %s WHERE id = %s",
                    (str(e)[:500], meta["crawling_domain_id"]))
                conn.commit()
        except Exception:
            pass
    return 1


def obradi_batch(limit=64, paralelno=16, mjeri=None):
    import psycopg
    from psycopg.rows import dict_row
    with psycopg.connect(DB, row_factory=dict_row) as conn:
        popis = mete(conn, limit)
    if paralelno <= 1 or len(popis) <= 1:
        return sum(obradi_domenu(m, mjeri) for m in popis)
    def sigurno(m):
        try:
            return obradi_domenu(m, mjeri)
        except Exception as e:  # jedna domena ne ruši batch
            print(f"mrezna-dns domena {m['crawling_domain_id']}: {e}",
                  flush=True)
            return 0
    with ThreadPoolExecutor(max_workers=paralelno) as pool:
        return sum(pool.map(sigurno, popis))


def run_trajan(limit=64, poll_s=30, max_ciklusa=None,
               spavaj=time.sleep, obradi=None, paralelno=16):
    obradi = obradi or (lambda: obradi_batch(limit,
                                             paralelno=paralelno))
    ukupno = ciklusi = 0
    while max_ciklusa is None or ciklusi < max_ciklusa:
        ciklusi += 1
        try:
            obradjeno = obradi() or 0
        except Exception as e:  # ciklus ne ruši trajni worker
            print(f"mrezna-dns ciklus: {e}", flush=True)
            obradjeno = 0
        ukupno += obradjeno
        if limit and obradjeno >= limit:
            continue
        if max_ciklusa is None or ciklusi < max_ciklusa:
            spavaj(poll_s)
    return ukupno


def main():
    ap = argparse.ArgumentParser(
        description="Mrežna i DNS infrastruktura")
    ap.add_argument("--limit", type=int, default=64)
    ap.add_argument("--paralelno", type=int, default=16)
    ap.add_argument("--trajni", action="store_true")
    ap.add_argument("--poll-seconds", type=int, default=30)
    args = ap.parse_args()
    if args.trajni:
        run_trajan(limit=args.limit, poll_s=args.poll_seconds,
                   paralelno=args.paralelno)
    else:
        print(f"obrađeno domena: "
              f"{obradi_batch(args.limit, paralelno=args.paralelno)}")


if __name__ == "__main__":
    main()
