"""Mjerenje spremnosti servera domena za postkvantnu kriptografiju.

Za svaku domenu u valu (crawling_domain) mjeri:
- TLS podršku za postkvantne grupe: X25519MLKEM768 (0x11ec) i
  X25519Kyber768Draft00 (0x6399) — vlastita TLS 1.3 ClientHello proba
  (OpenSSL 3.0 na ffosaiju nema MLKEM, pa se proba šalje ručno; valjani
  ML-KEM-768 encapsulation-key format, server bira grupu u ServerHello),
- TLS verziju i cipher klasične veze, dogovorenu grupu ako je vidljiva,
- certifikat: subjekt, izdavatelj, valjanost, algoritam potpisa i
  javnog ključa, veličina ključa, SAN.
Rezultat se upisuje u domain_pq_tls (povijest po valovima/mjerenjima).
Bez vanjskih servisa; spaja se izravno na server domene (port 443).

Primjer:
  DATABASE_URL=... python scripts/postkvantna_provjera.py --crawling-domain-id 3
  DATABASE_URL=... python scripts/postkvantna_provjera.py --val 3
"""
import argparse
import json
import os
import random
import socket
import ssl
import struct
import subprocess
import sys
from urllib.parse import urlparse

PQ_GRUPE = {
    "X25519MLKEM768": 0x11EC,
    "X25519Kyber768Draft00": 0x6399,
}


def _ext(tip, podaci):
    return struct.pack("!HH", tip, len(podaci)) + podaci


def _mlkem_ek():
    """Valjani ML-KEM-768 encapsulation key format (768 koeficijenata
    < 3329 pakiranih u 12 bitova + rho); tajni ključ nam ne treba jer
    mjerimo samo hoće li server odabrati postkvantnu grupu."""
    koef = [random.randrange(3329) for _ in range(768)]
    pakirano = bytearray()
    for i in range(0, 768, 2):
        a, b = koef[i], koef[i + 1]
        pakirano += bytes([a & 0xFF, ((a >> 8) & 0x0F) | ((b & 0x0F) << 4),
                           (b >> 4) & 0xFF])
    return bytes(pakirano) + os.urandom(32)


def client_hello(host, grupa):
    sni = host.encode()
    exts = b""
    exts += _ext(0, struct.pack("!H", len(sni) + 3) + b"\x00"
                 + struct.pack("!H", len(sni)) + sni)
    exts += _ext(43, b"\x02\x03\x04")                       # TLS 1.3
    exts += _ext(10, struct.pack("!H", 2) + struct.pack("!H", grupa))
    share = _mlkem_ek() + os.urandom(32)                    # + X25519
    ks = struct.pack("!H", grupa) + struct.pack("!H", len(share)) + share
    exts += _ext(51, struct.pack("!H", len(ks)) + ks)       # key_share
    sig = bytes.fromhex("04030804040105030805050108060601")
    exts += _ext(13, struct.pack("!H", len(sig)) + sig)
    exts += _ext(45, b"\x01\x01")
    exts += _ext(16, struct.pack("!H", 9) + b"\x08http/1.1")
    tijelo = b"\x03\x03" + os.urandom(32) + bytes([32]) + os.urandom(32)
    ciphers = bytes.fromhex("130113021303")
    tijelo += struct.pack("!H", len(ciphers)) + ciphers + b"\x01\x00"
    tijelo += struct.pack("!H", len(exts)) + exts
    hs = b"\x01" + len(tijelo).to_bytes(3, "big") + tijelo
    return b"\x16\x03\x01" + struct.pack("!H", len(hs)) + hs


def parse_server_hello(data):
    """Vraća odabranu key_share grupu iz ServerHello/HRR ili None (alert)."""
    i = 0
    while i + 5 <= len(data):
        tip = data[i]
        duljina = struct.unpack("!H", data[i + 3:i + 5])[0]
        zapis = data[i + 5:i + 5 + duljina]
        if tip == 21:                       # TLS alert: grupa nije podržana
            return None
        if tip == 22 and zapis and zapis[0] == 2:   # ServerHello
            j = 4 + 2 + 32
            if j >= len(zapis):
                return None
            j += 1 + zapis[j] + 2 + 1
            if j + 2 > len(zapis):
                return None
            ext_len = struct.unpack("!H", zapis[j:j + 2])[0]
            j += 2
            kraj = min(j + ext_len, len(zapis))
            while j + 4 <= kraj:
                et, el = struct.unpack("!HH", zapis[j:j + 4])
                if et == 51 and el >= 2:
                    return struct.unpack("!H", zapis[j + 4:j + 6])[0]
                j += 4 + el
            return None
        i += 5 + duljina
    return None


def proba_pq(host, grupa, timeout=10):
    try:
        with socket.create_connection((host, 443), timeout=timeout) as s:
            s.sendall(client_hello(host, grupa))
            data = s.recv(65536)
        return parse_server_hello(data) == grupa
    except OSError:
        return False


def klasicna_veza(host, timeout=10):
    """TLS verzija/cipher + certifikat (openssl x509 raščlamba DER-a)."""
    rez = {}
    kontekst = ssl.create_default_context()
    kontekst.check_hostname = False
    kontekst.verify_mode = ssl.CERT_NONE
    with socket.create_connection((host, 443), timeout=timeout) as sirovi:
        with kontekst.wrap_socket(sirovi, server_hostname=host) as veza:
            rez["tls_version"] = veza.version()
            cipher = veza.cipher()
            rez["cipher"] = cipher[0] if cipher else None
            der = veza.getpeercert(binary_form=True)
    if der:
        izlaz = subprocess.run(
            ["openssl", "x509", "-inform", "DER", "-noout", "-subject",
             "-issuer", "-dates", "-text"],
            input=der, capture_output=True, timeout=15)
        tekst = izlaz.stdout.decode("utf-8", "ignore")
        for linija in tekst.splitlines():
            l = linija.strip()
            if l.startswith("subject="):
                rez["cert_subject"] = l[len("subject="):]
            elif l.startswith("issuer="):
                rez["cert_issuer"] = l[len("issuer="):]
            elif l.startswith("notBefore="):
                rez["cert_not_before"] = l[len("notBefore="):]
            elif l.startswith("notAfter="):
                rez["cert_not_after"] = l[len("notAfter="):]
            elif "Signature Algorithm:" in l and "cert_signature_algorithm" not in rez:
                rez["cert_signature_algorithm"] = l.split(":", 1)[1].strip()
            elif "Public Key Algorithm:" in l:
                rez["cert_public_key_algorithm"] = l.split(":", 1)[1].strip()
            elif "Public-Key:" in l:
                try:
                    rez["cert_key_size"] = int(
                        l.split("(", 1)[1].split()[0])
                except Exception:
                    pass
            elif l.startswith("DNS:"):
                rez["cert_san"] = [d.strip()[4:] for d in l.split(",")
                                   if d.strip().startswith("DNS:")]
    return rez


def izmjeri(host):
    pq = [ime for ime, grupa in PQ_GRUPE.items() if proba_pq(host, grupa)]
    rez = {"hostname": host, "pq_supported": bool(pq), "pq_groups": pq,
           "probed_groups": list(PQ_GRUPE), "error": None}
    try:
        rez.update(klasicna_veza(host))
    except Exception as e:
        rez["error"] = str(e)[:500]
    # datumi certifikata u ISO oblik za bazu
    from datetime import datetime, timezone
    for kljuc in ("cert_not_before", "cert_not_after"):
        if rez.get(kljuc):
            try:
                rez[kljuc] = datetime.strptime(
                    rez[kljuc], "%b %d %H:%M:%S %Y %Z").replace(
                    tzinfo=timezone.utc).isoformat()
            except ValueError:
                rez[kljuc] = None
    return rez


def _upisi(conn, cd_id, host, mjerenje):
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO domain_pq_tls (crawling_domain_id, hostname, "
            "tls_version, cipher, pq_supported, pq_groups, "
            "probed_groups, cert_subject, cert_issuer, "
            "cert_not_before, cert_not_after, "
            "cert_signature_algorithm, cert_public_key_algorithm, "
            "cert_key_size, cert_san, error, raw) VALUES "
            "(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (cd_id, host, mjerenje.get("tls_version"),
             mjerenje.get("cipher"), mjerenje["pq_supported"],
             mjerenje["pq_groups"], mjerenje["probed_groups"],
             mjerenje.get("cert_subject"), mjerenje.get("cert_issuer"),
             mjerenje.get("cert_not_before"),
             mjerenje.get("cert_not_after"),
             mjerenje.get("cert_signature_algorithm"),
             mjerenje.get("cert_public_key_algorithm"),
             mjerenje.get("cert_key_size"), mjerenje.get("cert_san"),
             mjerenje.get("error"),
             json.dumps(mjerenje, ensure_ascii=False)))
    conn.commit()


def kandidati(conn, limit=50):
    """Domene aktivnih/završenih pobiranja s uključenom vrstom posla
    postkvantne spremnosti (job_post_quantum, ADR 0049) bez mjerenja.
    Pauzirano i nacrt se ne obrađuju (ADR 0022), završeno smije
    dovršiti obradu."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT cd.id, cd.realurl, d.domainname FROM crawling_domain cd "
            "JOIN domain_history dh ON dh.id = cd.domain_history_id "
            "JOIN domains d ON d.id = dh.domain_id "
            "JOIN crawling c ON c.id = cd.crawling_id "
            "AND c.job_post_quantum AND c.status IN ('active','done') "
            "WHERE NOT EXISTS (SELECT 1 FROM domain_pq_tls q "
            "WHERE q.crawling_domain_id = cd.id) "
            "ORDER BY cd.crawling_id, cd.id LIMIT %s", (limit,))
        redovi = cur.fetchall()
    # Prazan batch ne smije ostaviti otvorenu transakciju: idle-in-
    # transaction držala je lock i blokirala migracije (ADR 0127).
    conn.rollback()
    return redovi


def obradi_jednom(conn, limit=50):
    """Jedan prolaz workera; vraća broj izmjerenih domena."""
    broj = 0
    for cd_id, realurl, domena in kandidati(conn, limit):
        host = urlparse(realurl).hostname if realurl else f"www.{domena}"
        try:
            _upisi(conn, cd_id, host, izmjeri(host))
        except Exception as e:
            # Završna greška ovog pobiranja (ADR 0105): zapis s
            # razlogom i dalje, bez ponovnog pokušaja.
            conn.rollback()
            try:
                _upisi(conn, cd_id, host, {
                    "tls_version": None, "cipher": None,
                    "pq_supported": False, "pq_groups": [],
                    "probed_groups": list(PQ_GRUPE),
                    "error": str(e)[:500]})
            except Exception:
                conn.rollback()
                continue
        broj += 1
    return broj


def main(argv=None):
    p = argparse.ArgumentParser(description="Postkvantna spremnost domena")
    p.add_argument("--crawling-domain-id", type=int, default=None)
    p.add_argument("--val", type=int, default=None, help="crawling id vala")
    p.add_argument("--host", default=None, help="samo izmjeri host, bez baze")
    p.add_argument("--trajni", action="store_true",
                   help="trajni worker vrste posla postkvantne spremnosti")
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--poll-seconds", type=int, default=30)
    args = p.parse_args(argv)

    if args.host:
        print(json.dumps(izmjeri(args.host), ensure_ascii=False))
        return 0
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("Nedostaje DATABASE_URL.", file=sys.stderr)
        return 2
    import psycopg

    with psycopg.connect(url) as conn:
        if args.trajni:
            import time
            while True:
                try:
                    obradi_jednom(conn, args.limit)
                except Exception as e:  # greška ciklusa ne ruši worker
                    conn.rollback()
                    print(f"postkvantna: {e}", flush=True)
                time.sleep(args.poll_seconds)
        with conn.cursor() as cur:
            uvjeti, parametri = ["TRUE"], []
            if args.crawling_domain_id:
                uvjeti.append("cd.id = %s")
                parametri.append(args.crawling_domain_id)
            if args.val:
                uvjeti.append("cd.crawling_id = %s")
                parametri.append(args.val)
            cur.execute(
                "SELECT cd.id, cd.realurl, d.domainname FROM crawling_domain cd "
                "JOIN domain_history dh ON dh.id = cd.domain_history_id "
                "JOIN domains d ON d.id = dh.domain_id "
                "JOIN crawling c ON c.id = cd.crawling_id "
                "AND c.status NOT IN ('paused','draft') "
                f"WHERE {' AND '.join(uvjeti)} "
                "ORDER BY cd.crawling_id, cd.id", parametri)
            poslovi = cur.fetchall()
        rezultati = []
        for cd_id, realurl, domena in poslovi:
            host = urlparse(realurl).hostname if realurl else f"www.{domena}"
            mjerenje = izmjeri(host)
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO domain_pq_tls (crawling_domain_id, hostname, "
                    "tls_version, cipher, pq_supported, pq_groups, "
                    "probed_groups, cert_subject, cert_issuer, "
                    "cert_not_before, cert_not_after, "
                    "cert_signature_algorithm, cert_public_key_algorithm, "
                    "cert_key_size, cert_san, error, raw) VALUES "
                    "(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (cd_id, host, mjerenje.get("tls_version"),
                     mjerenje.get("cipher"), mjerenje["pq_supported"],
                     mjerenje["pq_groups"], mjerenje["probed_groups"],
                     mjerenje.get("cert_subject"), mjerenje.get("cert_issuer"),
                     mjerenje.get("cert_not_before"),
                     mjerenje.get("cert_not_after"),
                     mjerenje.get("cert_signature_algorithm"),
                     mjerenje.get("cert_public_key_algorithm"),
                     mjerenje.get("cert_key_size"), mjerenje.get("cert_san"),
                     mjerenje.get("error"),
                     json.dumps(mjerenje, ensure_ascii=False)))
            conn.commit()
            rezultati.append({"crawling_domain_id": cd_id, "host": host,
                              "pq_supported": mjerenje["pq_supported"],
                              "pq_groups": mjerenje["pq_groups"],
                              "tls_version": mjerenje.get("tls_version")})
    print(json.dumps(rezultati, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
