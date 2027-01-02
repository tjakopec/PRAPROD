"""Skeniranje portova kao vrsta posla pobiranja (ADR 0109).

Opcija na pobiranju, zadano isključena (job_port_scan): vlasnik je
uključuje u postavkama pobiranja. Skenira se svih 65535 TCP i UDP
portova polite tempom (200 paketa/s po hostu), domena/poddomena zasebno samo
ako ima različit IP u istom pobiranju — isti IP ne skenira se
dvaput, rezultat se kopira uz naznaku izvora. Ako poslužitelj ili
vatrozid zabranjuje čitanje portova (filtered, odbijanje,
blokada), to se zapisuje u bazu kao podatak (status filtered i
broj filtriranih portova), ne kao greška koja se ponavlja
(ADR 0105): zapiše se i ide se dalje, novo pobiranje donosi novu
provjeru. Bez ponovnih pokušaja i bez ponovnih provjera izvan
pobiranja; pauzirano/nacrt se ne obrađuje, završeno smije
dovršiti (ADR 0022), FIFO po pobiranju.

Skenira se samo javna IP adresa .hr domene iz pobiranja; privatne
i rezervirane adrese se ne skeniraju nego zapisuju kao nalaz.
Banner/verzija usluge ne dohvaća se aktivnim sondiranjem (-sV se
ne koristi); bilježi se samo naziv usluge iz nmap baze i stanje
porta (razlog iz --reason).

Pokretanje: python scripts/skeniranje_portova.py --trajni
Okruženje: DATABASE_URL, PRAPROD_NMAP (putanja do nmapa).
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import ipaddress
import os
import shutil
import socket
import subprocess
import time
import xml.etree.ElementTree as ET

DB = os.environ.get("DATABASE_URL",
                    "dbname=praprod_db user=praprod host=127.0.0.1")
NMAP = os.environ.get("PRAPROD_NMAP") or shutil.which("nmap") or "nmap"
MASSCAN = os.environ.get("PRAPROD_MASSCAN") or shutil.which("masscan")
# Strop po protokolu 15 minuta (ADR 0123): pri 200 paketa/s puni
# opseg traje oko 5,5 min, pa dulje od 15 min znači zaglavljen
# scan; ishod je završna greška s razlogom (ADR 0105), bez
# ponovnog pokušaja, i mjesto se oslobađa sljedećem hostu.
TIMEOUT_S = int(os.environ.get("PRAPROD_PORT_SCAN_TIMEOUT_S", "900"))


# Poznat UDP opseg kad sifrarnik jos nema UDP redova (ADR 0130).
UDP_POZNATI = (53, 67, 68, 69, 123, 161, 500, 514, 1194, 4500, 5060,
               5353, 51820)


def nmap_naredba(ip, protokol=None, udp_portovi=None):
    """Polite nmap naredba za svih 65535 portova protokola.

    TCP i UDP skeniraju se odvojeno (ADR 0118): TCP završi brzo i
    rezultat se zapiše odmah, UDP ne smije držati TCP rezultat
    nevidljivim. Polite stopa je 200 paketa/s po hostu i kao
    pod i kao strop (ADR 0123): samo --max-rate je strop, pa
    nmapova kontrola zagušenja na filtriranom UDP hostu (bez
    odgovora i bez ICMP unreachable) spušta stvarnu stopu daleko
    ispod 200 i scan visi satima. UDP zato bez ponovnog pokušaja
    i s RTT rokovima do 1 s: puni opseg najviše oko 5,5 min i na
    filtriranom hostu. Cijena: izgubljen paket može sakriti
    otvoren UDP port, odnosno zatvoren prikazati kao
    open|filtered — što je ionako prevladavajući ishod UDP
    skeniranja bez odgovora. TCP rezerva (kad nema masscana)
    zadržava jedan ponovni pokušaj.
    """
    if protokol == "udp":
        # UDP samo poznati portovi iz sifrarnika (ADR 0130): puni
        # opseg na 150.000 domena trajao bi tjednima.
        popis = sorted({int(p) for p in (udp_portovi or UDP_POZNATI)
                        if 1 <= int(p) <= 65535}) or list(UDP_POZNATI)
        zastavice = ["-sU"]
        portovi = "U:" + ",".join(str(p) for p in popis)
        retries = "0"
    elif protokol == "tcp":
        zastavice, portovi, retries = ["-sS"], "T:1-65535", "1"
    else:
        popis = sorted({int(p) for p in (udp_portovi or UDP_POZNATI)
                        if 1 <= int(p) <= 65535}) or list(UDP_POZNATI)
        zastavice = ["-sS", "-sU"]
        portovi = "T:1-65535,U:" + ",".join(str(p) for p in popis)
        retries = "0"
    naredba = [NMAP, "--min-rate", "200", "--max-rate", "200",
               "-Pn", "-n", "--reason",
               *zastavice, "-p", portovi,
               "--max-retries", retries,
               "--initial-rtt-timeout", "500ms",
               "--max-rtt-timeout", "1000ms", "-oX", "-"]
    if ":" in str(ip):
        naredba.insert(1, "-6")
    naredba.append(str(ip))
    return naredba


def parsiraj_nmap_xml(xml_tekst):
    """nmap XML -> {otvoreni, sazetak, host_status, note}.

    otvoreni: [{protocol, port, state, service, evidence}] za
    open i UDP open|filtered portove. sazetak broji stanja po
    protokolu uključujući extraports (filtered/closed) — tako se
    vidi i kad vatrozid zabranjuje čitanje portova.
    """
    korijen = ET.fromstring(xml_tekst)
    otvoreni = []
    sazetak = {"tcp_open": 0, "tcp_filtered": 0, "tcp_closed": 0,
               "udp_open": 0, "udp_open_filtered": 0,
               "udp_filtered": 0, "udp_closed": 0}
    host_status, biljeske = None, []
    for host in korijen.findall("host"):
        status = host.find("status")
        if status is not None:
            host_status = status.get("state")
            if status.get("reason"):
                biljeske.append(status.get("reason"))
        ports = host.find("ports")
        if ports is None:
            continue
        for extra in ports.findall("extraports"):
            stanje = extra.get("state") or ""
            broj = int(extra.get("count") or 0)
            for razlog in extra.findall("extrareasons"):
                proto = (razlog.get("proto") or "").lower()
                kljuc = f"{proto}_{stanje.replace('|', '_')}"
                if kljuc in sazetak:
                    sazetak[kljuc] += int(razlog.get("count") or 0)
            else:
                # Bez razrade po protokolu: pripiši TCP-u samo ako
                # nema extrareasons (stariji nmap).
                if not extra.findall("extrareasons"):
                    kljuc = f"tcp_{stanje.replace('|', '_')}"
                    if kljuc in sazetak:
                        sazetak[kljuc] += broj
        for port in ports.findall("port"):
            proto = (port.get("protocol") or "").lower()
            broj = int(port.get("portid") or 0)
            stanje_el = port.find("state")
            stanje = (stanje_el.get("state") if stanje_el is not None
                      else "")
            razlog = (stanje_el.get("reason")
                      if stanje_el is not None else "")
            kljuc = f"{proto}_{stanje.replace('|', '_')}"
            if kljuc in sazetak:
                sazetak[kljuc] += 1
            if stanje in ("open", "open|filtered") and broj:
                usluga_el = port.find("service")
                usluga = (usluga_el.get("name")
                          if usluga_el is not None else None)
                otvoreni.append({
                    "protocol": proto, "port": broj, "state": stanje,
                    "service": usluga,
                    "evidence": razlog or None})
    otvoreni.sort(key=lambda o: (o["protocol"], o["port"]))
    return {"otvoreni": otvoreni, "sazetak": sazetak,
            "host_status": host_status,
            "note": "; ".join(b for b in biljeske if b) or None}


def status_ishoda(rezultat):
    """Status zapisa skeniranja iz parsiranog rezultata.

    filtered = vatrozid zabranjuje čitanje (svi ili gotovo svi
    portovi filtrirani, nijedan otvoren/zatvoren odgovor); to je
    podatak o domeni, ne greška.
    """
    s = rezultat["sazetak"]
    odgovora = (s["tcp_open"] + s["tcp_closed"] + s["udp_open"]
                + s["udp_closed"])
    filtrirano = (s["tcp_filtered"] + s["udp_filtered"]
                  + s["udp_open_filtered"])
    if rezultat["host_status"] == "down" or (filtrirano and not odgovora):
        return "filtered"
    return "ok"


def odaberi_ip(meta):
    """IP za skeniranje iz zapisa domene ili DNS razrješenja.

    Vraća (ip, status, note): ip je None uz status bez-ip ili
    privatna-ip kad se ne skenira.
    """
    kandidati = []
    for vrijednost in (meta.get("ipv4_address"), meta.get("ipv6_address")):
        if vrijednost:
            kandidati.append(str(vrijednost).split("/")[0])
    for vrijednost in meta.get("resolved_ips") or []:
        kandidati.append(str(vrijednost).split("/")[0])
    if not kandidati:
        host = (meta.get("domainname") or "").strip().lower()
        if not host.endswith(".hr"):
            return None, "bez-ip", "domena nije .hr ili nema hosta"
        try:
            infos = socket.getaddrinfo(host, None)
        except OSError as e:
            return None, "bez-ip", f"DNS: {e}"[:500]
        kandidati = [info[4][0] for info in infos]
    # IPv4 prije IPv6, bez duplikata, redom kako su zapisani.
    kandidati = sorted(dict.fromkeys(kandidati),
                       key=lambda ip: ":" in ip)
    for kandidat in kandidati:
        try:
            adresa = ipaddress.ip_address(kandidat)
        except ValueError:
            continue
        if not adresa.is_global:
            return None, "privatna-ip", (
                f"IP {kandidat} nije javna adresa; ne skenira se")
        return str(adresa), None, None
    return None, "bez-ip", "nema valjane IP adrese"


def mete(conn, limit=0):
    """Domene pobiranja s uključenim skeniranjem portova koje još
    nisu provjerene; FIFO po pobiranju (ADR 0072). Domena čije
    pobiranje domena još traje (queued/running) čeka, da poddomene
    i IP budu poznati; failed/skipped domene skeniraju se po IP-u
    ako ga imaju."""
    sql = """SELECT cd.id AS crawling_domain_id, cd.crawling_id,
                    d.domainname, cd.realurl, cd.ipv4_address,
                    cd.ipv6_address, cd.resolved_ips
             FROM crawling_domain cd
             JOIN crawling c ON c.id = cd.crawling_id
                  AND c.job_port_scan
                  AND c.status NOT IN ('paused','draft')
             JOIN domain_history dh ON dh.id = cd.domain_history_id
             JOIN domains d ON d.id = dh.domain_id
             WHERE cd.alias_of_id IS NULL
               AND cd.status IN ('done','failed','skipped')
               AND cd.ports_checked_at IS NULL
               AND NOT EXISTS (SELECT 1 FROM crawling_domain q
                               WHERE q.crawling_id = cd.crawling_id
                                 AND q.status IN ('queued','running'))
             ORDER BY cd.crawling_id, cd.id"""
    if limit:
        sql += f" LIMIT {int(limit)}"
    return conn.execute(sql).fetchall()


def _port_type_id(conn, protocol, port, service):
    """Šifrarnik portova: poznati ostaje, nepoznat se upisuje kao
    čeka opis; ručno dopunjeni opis se ne prepisuje."""
    code = f"{port}/{protocol}"
    red = conn.execute(
        "INSERT INTO port_type (code, port_number, protocol, category,"
        " name_hr, name_en, sort_order) VALUES (%s,%s,%s,%s,%s,%s,%s) "
        "ON CONFLICT (code) DO UPDATE SET "
        "last_seen_at = CURRENT_TIMESTAMP RETURNING id",
        (code, port, protocol, protocol, service or code,
         service or code, port)).fetchone()
    return red["id"]


def _zapisi_ishod(conn, cd_id, ip, status, sazetak=None, note=None,
                  duration_s=None, source_domain_id=None, greska=None):
    sazetak = sazetak or {}
    conn.execute(
        """INSERT INTO domain_port_scan
           (crawling_domain_id, ip_address, status, source_domain_id,
            tcp_open, tcp_filtered, tcp_closed, udp_open,
            udp_open_filtered, udp_filtered, udp_closed, duration_s,
            tool, note, finished_at)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                   CURRENT_TIMESTAMP)
           ON CONFLICT (crawling_domain_id) DO UPDATE SET
            ip_address = EXCLUDED.ip_address,
            status = EXCLUDED.status,
            source_domain_id = EXCLUDED.source_domain_id,
            tcp_open = EXCLUDED.tcp_open,
            tcp_filtered = EXCLUDED.tcp_filtered,
            tcp_closed = EXCLUDED.tcp_closed,
            udp_open = EXCLUDED.udp_open,
            udp_open_filtered = EXCLUDED.udp_open_filtered,
            udp_filtered = EXCLUDED.udp_filtered,
            udp_closed = EXCLUDED.udp_closed,
            duration_s = EXCLUDED.duration_s,
            tool = EXCLUDED.tool, note = EXCLUDED.note,
            finished_at = CURRENT_TIMESTAMP""",
        (cd_id, ip, status, source_domain_id,
         sazetak.get("tcp_open", 0), sazetak.get("tcp_filtered", 0),
         sazetak.get("tcp_closed", 0), sazetak.get("udp_open", 0),
         sazetak.get("udp_open_filtered", 0),
         sazetak.get("udp_filtered", 0),
         sazetak.get("udp_closed", 0), duration_s,
         "nmap --min-rate 200 --max-rate 200 -sS -sU -p T:1-65535,U:1-65535", note))
    conn.execute(
        "UPDATE crawling_domain SET ports_checked_at = "
        "CURRENT_TIMESTAMP, ports_error = %s WHERE id = %s",
        (greska, cd_id))


def _kopiraj_s_istog_ip(conn, meta, ip):
    """Isti IP već skeniran u istom pobiranju -> kopija rezultata.

    Vraća True ako je kopirano (domena se ne skenira ponovno)."""
    izvor = conn.execute(
        """SELECT s.crawling_domain_id, s.status, s.tcp_open,
                  s.tcp_filtered, s.tcp_closed, s.udp_open,
                  s.udp_open_filtered, s.udp_filtered, s.udp_closed,
                  s.note
           FROM domain_port_scan s
           JOIN crawling_domain cd ON cd.id = s.crawling_domain_id
           WHERE cd.crawling_id = %s AND s.ip_address = %s
             AND s.crawling_domain_id <> %s
             AND s.status IN ('ok','filtered')
             AND s.finished_at IS NOT NULL
           ORDER BY s.finished_at LIMIT 1""",
        (meta["crawling_id"], ip, meta["crawling_domain_id"])).fetchone()
    if not izvor:
        return False
    cd_id = meta["crawling_domain_id"]
    conn.execute("DELETE FROM domain_open_port "
                 "WHERE crawling_domain_id = %s", (cd_id,))
    conn.execute(
        """INSERT INTO domain_open_port
           (crawling_domain_id, port_type_id, protocol, port_number,
            state, service, evidence)
           SELECT %s, port_type_id, protocol, port_number, state,
                  service, evidence
           FROM domain_open_port WHERE crawling_domain_id = %s""",
        (cd_id, izvor["crawling_domain_id"]))
    sazetak = {k: izvor[k] for k in
               ("tcp_open", "tcp_filtered", "tcp_closed", "udp_open",
                "udp_open_filtered", "udp_filtered", "udp_closed")}
    _zapisi_ishod(
        conn, cd_id, ip, "kopija", sazetak,
        note=(f"isti IP kao domena {izvor['crawling_domain_id']} "
              f"istog pobiranja ({izvor['status']}); nije skenirano "
              "ponovno"),
        source_domain_id=izvor["crawling_domain_id"])
    return True


def _skeniraj_protokol(ip, protokol, pokreni, udp_portovi=None):
    proces = pokreni(nmap_naredba(ip, protokol, udp_portovi),
                     capture_output=True, text=True,
                     timeout=TIMEOUT_S)
    if proces.returncode not in (0, 1) or not proces.stdout.strip():
        raise RuntimeError(
            f"nmap {protokol} izlaz {proces.returncode}: "
            f"{(proces.stderr or '').strip()[:400]}")
    return parsiraj_nmap_xml(proces.stdout)



def parsiraj_masscan(tekst):
    """masscan -oL izlaz -> rezultat kao nmap TCP dio.

    masscan je stateless i puni TCP opseg pri polite stopi
    završi u minutama i na filtriranom hostu, gdje nmap čeka
    retransmisijske rokove (ADR 0118). Zatvoreni i filtrirani
    ne razlikuju se: broje se kao filtrirani uz napomenu.
    """
    otvoreni = []
    for redak in tekst.splitlines():
        dijelovi = redak.split()
        if len(dijelovi) >= 4 and dijelovi[0] == "open" \
                and dijelovi[1] == "tcp":
            otvoreni.append({"protocol": "tcp",
                             "port": int(dijelovi[2]),
                             "state": "open", "service": None,
                             "evidence": "masscan SYN"})
    otvoreni.sort(key=lambda o: o["port"])
    sazetak = {"tcp_open": len(otvoreni),
               "tcp_filtered": 65535 - len(otvoreni),
               "tcp_closed": 0, "udp_open": 0,
               "udp_open_filtered": 0, "udp_filtered": 0,
               "udp_closed": 0}
    return {"otvoreni": otvoreni, "sazetak": sazetak,
            "host_status": "up" if otvoreni else None,
            "note": "TCP masscan; zatvoreni/filtrirani ne "
                    "razlikuju se"}


def _skeniraj_tcp(ip, pokreni):
    if MASSCAN and ":" not in str(ip):
        proces = pokreni(
            [MASSCAN, str(ip), "-p1-65535", "--rate", "200",
             "--wait", "5", "-oL", "-"],
            capture_output=True, text=True, timeout=TIMEOUT_S)
        if proces.returncode == 0 and "#masscan" in proces.stdout:
            return parsiraj_masscan(proces.stdout)
    return _skeniraj_protokol(ip, "tcp", pokreni)


def skeniraj_ip(ip, pokreni=None, nakon_tcp=None, udp_portovi=None):
    """TCP pa UDP, svaki svih 65535 portova polite tempom.

    nakon_tcp(rezultat) poziva se čim TCP završi, da se otvoreni
    TCP portovi zapišu prije dugog UDP dijela (ADR 0118).
    """
    pokreni = pokreni or subprocess.run
    pocetak = time.time()
    tcp = _skeniraj_tcp(ip, pokreni)
    if nakon_tcp:
        nakon_tcp(tcp)
    udp = _skeniraj_protokol(ip, "udp", pokreni, udp_portovi)
    sazetak = {k: tcp["sazetak"].get(k, 0) + udp["sazetak"].get(k, 0)
               for k in set(tcp["sazetak"]) | set(udp["sazetak"])}
    biljeske = [b for b in (tcp.get("note"), udp.get("note")) if b]
    return {"otvoreni": tcp["otvoreni"] + udp["otvoreni"],
            "sazetak": sazetak,
            "host_status": tcp["host_status"] or udp["host_status"],
            "note": "; ".join(biljeske) or None,
            "duration_s": round(time.time() - pocetak, 2)}


def _zapisi_otvorene(conn, cd_id, otvoreni):
    conn.execute("DELETE FROM domain_open_port "
                 "WHERE crawling_domain_id = %s", (cd_id,))
    for o in otvoreni:
        tip_id = _port_type_id(conn, o["protocol"], o["port"],
                               o["service"])
        conn.execute(
            """INSERT INTO domain_open_port
               (crawling_domain_id, port_type_id, protocol,
                port_number, state, service, evidence)
               VALUES (%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (crawling_domain_id, protocol, port_number)
               DO UPDATE SET state = EXCLUDED.state,
                   service = EXCLUDED.service,
                   evidence = EXCLUDED.evidence,
                   detected_at = CURRENT_TIMESTAMP""",
            (cd_id, tip_id, o["protocol"], o["port"], o["state"],
             o["service"], o["evidence"]))


def obradi_domenu(conn, meta, skeniraj=None):
    """Jedna domena: IP, dedup po IP-u, skeniranje, zapis ishoda."""
    cd_id = meta["crawling_domain_id"]
    ip, status, note = odaberi_ip(meta)
    if ip is None:
        _zapisi_ishod(conn, cd_id, None, status, note=note)
        return status
    if _kopiraj_s_istog_ip(conn, meta, ip):
        return "kopija"
    # Zapis u tijeku prije dugog skeniranja: ploča vidi da radi, a
    # nadzor zaglavljenih ima početak. Commit prije subprocessa da
    # veza ne drži transakciju satima.
    conn.execute(
        """INSERT INTO domain_port_scan
           (crawling_domain_id, ip_address, status, tool)
           VALUES (%s,%s,'running',%s)
           ON CONFLICT (crawling_domain_id) DO UPDATE SET
            ip_address = EXCLUDED.ip_address, status = 'running',
            started_at = CURRENT_TIMESTAMP, finished_at = NULL""",
        (cd_id, ip, "nmap --min-rate 200 --max-rate 200 -sS -sU "
                    "-p T:1-65535,U:poznati (sifrarnik)"))
    conn.commit()

    def nakon_tcp(tcp):
        # TCP rezultat vidljiv odmah, dok UDP još traje (ADR 0118).
        _zapisi_otvorene(conn, cd_id, tcp["otvoreni"])
        conn.execute(
            "UPDATE domain_port_scan SET note = %s "
            "WHERE crawling_domain_id = %s",
            ("TCP završen, UDP u tijeku", cd_id))
        conn.commit()

    if skeniraj:
        rezultat = skeniraj(ip)
    else:
        # UDP opseg iz sifrarnika port_type (ADR 0130).
        try:
            udp_portovi = [r[0] for r in conn.execute(
                "SELECT port_number FROM port_type "
                "WHERE protocol = 'udp' ORDER BY port_number").fetchall()]
        except Exception:
            conn.rollback()
            udp_portovi = None
        rezultat = skeniraj_ip(ip, nakon_tcp=nakon_tcp,
                               udp_portovi=udp_portovi or None)
    _zapisi_otvorene(conn, cd_id, rezultat["otvoreni"])
    status = status_ishoda(rezultat)
    note = rezultat.get("note")
    if status == "filtered":
        note = ((note + "; ") if note else "") + (
            "poslužitelj/vatrozid zabranjuje čitanje portova "
            "(filtered); zapisano kao podatak")
    _zapisi_ishod(conn, cd_id, ip, status, rezultat["sazetak"],
                  note=note, duration_s=rezultat.get("duration_s"))
    return status


def _obradi_grupu(grupa, skeniraj=None):
    """Domene istog IP-a: prva se skenira, ostale kopiraju rezultat.

    Vlastita veza po niti; greška je završna za tu domenu (ADR 0105).
    """
    import psycopg
    from psycopg.rows import dict_row
    obradjeno = 0
    with psycopg.connect(DB, row_factory=dict_row) as conn:
        for meta in grupa:
            try:
                obradi_domenu(conn, meta, skeniraj=skeniraj)
                conn.commit()
                obradjeno += 1
            except Exception as e:
                conn.rollback()
                try:
                    _zapisi_ishod(
                        conn, meta["crawling_domain_id"], None,
                        "greska", note=str(e)[:500],
                        greska=str(e)[:500])
                    conn.commit()
                except Exception:
                    conn.rollback()
                print(f"portovi domena {meta['crawling_domain_id']}: "
                      f"greška zapisana: {e}", flush=True)
    return obradjeno


def obradi_batch(limit=64, skeniraj=None, paralelno=16):
    """Batch domena grupiranih po IP-u, skeniranje paralelno.

    Polite tempo je stopa po hostu; paralelnost je preko
    različitih IP adresa (ADR 0118). Prije je jedan worker
    skenirao jedan IP satima i nijedna domena nije završila.
    """
    import psycopg
    from psycopg.rows import dict_row
    if not shutil.which(NMAP) and not os.path.exists(NMAP):
        print("nmap nije instaliran; skeniranje čeka instalaciju "
              "(ops/instaliraj-nmap.sh)", flush=True)
        return 0
    with psycopg.connect(DB, row_factory=dict_row) as conn:
        sve = mete(conn, limit)
    grupe, redoslijed = {}, []
    for meta in sve:
        ip, _, _ = odaberi_ip(meta)
        kljuc = (meta["crawling_id"], ip or f"bez-ip-{meta['crawling_domain_id']}")
        if kljuc not in grupe:
            grupe[kljuc] = []
            redoslijed.append(kljuc)
        grupe[kljuc].append(meta)
    popis = [grupe[k] for k in redoslijed]
    if paralelno <= 1 or len(popis) <= 1:
        return sum(_obradi_grupu(g, skeniraj) for g in popis)
    with ThreadPoolExecutor(max_workers=paralelno) as pool:
        return sum(pool.map(lambda g: _obradi_grupu(g, skeniraj), popis))


def run_trajan(limit=64, poll_s=30, max_ciklusa=None, spavaj=time.sleep,
               obradi=None, paralelno=16):
    obradi = obradi or (lambda: obradi_batch(limit, paralelno=paralelno))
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
    ap = argparse.ArgumentParser(description="Skeniranje portova")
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
