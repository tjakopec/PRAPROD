"""Skeniranje portova kao vrsta posla (ADR 0109): zadano
isključeno, svih 65535 TCP+UDP polite, dedup po IP-u, filtered
kao podatak, šifrarnik portova, hide/show panel, javno agregati."""
import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))
sys.path.insert(0, os.path.join(KORIJEN, "scripts"))

from api import upravljanje as api  # noqa: E402
import podaci_ui as ui  # noqa: E402
import skeniranje_portova as sp  # noqa: E402


def _sadrzaj(*dijelovi):
    with open(os.path.join(KORIJEN, *dijelovi), encoding="utf-8") as f:
        return f.read()


XML_OK = """<?xml version="1.0"?>
<nmaprun><host><status state="up" reason="syn-ack"/>
<ports>
<extraports state="closed" count="65530">
<extrareasons reason="resets" count="65530" proto="tcp"/></extraports>
<extraports state="filtered" count="65530">
<extrareasons reason="no-responses" count="65530" proto="udp"/></extraports>
<port protocol="tcp" portid="80"><state state="open" reason="syn-ack"/>
<service name="http"/></port>
<port protocol="tcp" portid="443"><state state="open" reason="syn-ack"/>
<service name="https"/></port>
<port protocol="tcp" portid="22"><state state="filtered"
reason="no-response"/><service name="ssh"/></port>
<port protocol="udp" portid="53"><state state="open|filtered"
reason="no-response"/><service name="domain"/></port>
</ports></host></nmaprun>"""

XML_FILTERED = """<?xml version="1.0"?>
<nmaprun><host><status state="up" reason="user-set"/>
<ports>
<extraports state="filtered" count="65535">
<extrareasons reason="no-responses" count="65535" proto="tcp"/></extraports>
<extraports state="filtered" count="65535">
<extrareasons reason="no-responses" count="65535" proto="udp"/></extraports>
</ports></host></nmaprun>"""


def test_vrsta_zadano_iskljucena():
    assert api.VRSTE_POSLOVA["portovi"] == "job_port_scan"
    assert api.normaliziraj_vrste()["portovi"] is False
    assert api.normaliziraj_vrste({"portovi": True})["portovi"] is True
    assert "portovi" in api._UPITI_ZAVRSETKA


def test_obrazac_hr_en():
    hr = ui.obrazac_novo_pobiranje("hr")
    assert 'name="vrsta_portovi" value="1" checked' not in hr
    assert "Skeniranje portova" in hr
    en = ui.obrazac_novo_pobiranje("en")
    assert "Port scanning" in en


def test_nmap_naredba_polite_svi_portovi():
    naredba = sp.nmap_naredba("203.0.113.10")
    assert "--max-rate" in naredba and "200" in naredba
    # ADR 0123: stopa je i pod i strop, inače UDP visi satima.
    assert "--min-rate" in naredba
    assert naredba[naredba.index("--min-rate") + 1] == "200"
    assert "--initial-rtt-timeout" in naredba
    assert "--max-rtt-timeout" in naredba
    assert any(p.startswith("T:1-65535,U:53") for p in naredba)
    assert "-sS" in naredba and "-sU" in naredba
    assert "-sV" not in naredba
    assert naredba[-1] == "203.0.113.10"


def test_parsiranje_xml_otvoreni_i_sazetak():
    rezultat = sp.parsiraj_nmap_xml(XML_OK)
    otvoreni = {(o["protocol"], o["port"], o["state"])
                for o in rezultat["otvoreni"]}
    assert otvoreni == {("tcp", 80, "open"), ("tcp", 443, "open"),
                        ("udp", 53, "open|filtered")}
    s = rezultat["sazetak"]
    assert s["tcp_open"] == 2 and s["tcp_closed"] == 65530
    assert s["tcp_filtered"] == 1 and s["udp_filtered"] == 65530
    assert s["udp_open_filtered"] == 1
    assert sp.status_ishoda(rezultat) == "ok"


def test_filtered_je_podatak_ne_greska():
    rezultat = sp.parsiraj_nmap_xml(XML_FILTERED)
    assert rezultat["otvoreni"] == []
    assert rezultat["sazetak"]["tcp_filtered"] == 65535
    assert sp.status_ishoda(rezultat) == "filtered"


def test_odaberi_ip_privatna_i_javna():
    ip, status, _note = sp.odaberi_ip(
        {"domainname": "primjer.hr", "ipv4_address": "192.168.1.5"})
    assert ip is None and status == "privatna-ip"
    ip, status, _note = sp.odaberi_ip(
        {"domainname": "primjer.hr",
         "resolved_ips": ["2001:db8::1", "203.0.113.7"]})
    # dokumentacijske adrese nisu globalne; obje se odbijaju
    assert ip is None and status == "privatna-ip"
    ip, status, _note = sp.odaberi_ip(
        {"domainname": "primjer.hr", "ipv4_address": "8.8.8.8"})
    assert ip == "8.8.8.8" and status is None


def test_panel_hide_show_hr_en():
    domena = {
        "port_sken": {"ip_address": "203.0.113.10", "status": "ok",
                      "tcp_open": 1, "tcp_filtered": 0,
                      "tcp_closed": 65534, "udp_open": 0,
                      "udp_open_filtered": 0, "udp_filtered": 65535,
                      "udp_closed": 0, "duration_s": 12,
                      "finished_at": "2027-01-01 10:00", "note": None},
        "portovi": [{"port_number": 443, "protocol": "tcp",
                     "name_hr": "HTTPS", "name_en": "HTTPS",
                     "description_hr": "Mrežne stranice uz TLS.",
                     "description_en": "Web over TLS.",
                     "state": "open", "service": "https",
                     "evidence": "syn-ack"}]}
    hr = ui._portovi_panel_html(domena, "hr")
    assert "<details" in hr and "Skeniranje portova" in hr
    assert "443/tcp" in hr and "HTTPS" in hr
    en = ui._portovi_panel_html(domena, "en")
    assert "Port scanning" in en and "Web over TLS." in en
    prazno = ui._portovi_panel_html({}, "hr")
    assert "Nema zapisa skeniranja portova" in prazno


def test_migracija_i_sifrarnik():
    sql = _sadrzaj("migracije", "033_skeniranje_portova.sql")
    assert "job_port_scan" in sql and "DEFAULT FALSE" in sql
    assert "CREATE TABLE IF NOT EXISTS port_type" in sql
    assert "'443/tcp'" in sql and "'53/udp'" in sql
    assert "domain_port_scan" in sql and "domain_open_port" in sql
    assert api.SIFRARNICI_ANALIZA["port_type"][0] == "domain_open_port"
    worker = _sadrzaj("scripts", "skeniranje_portova.py")
    assert "job_port_scan" in worker
    assert "isti IP" in worker
    assert os.path.exists(os.path.join(
        KORIJEN, "ops", "systemd",
        "praprod-skeniranje-portova.service"))
    assert os.path.exists(os.path.join(
        KORIJEN, "ops", "instaliraj-nmap.sh"))


def test_javno_samo_agregati():
    app = _sadrzaj("tvrdnje", "app.py")
    assert '"portovi": {"mjereno"' in app
    assert "domain_open_port" in app
    ploca = _sadrzaj("tvrdnje", "poslovi_ploca.py")
    assert '"kljuc": "portovi"' in ploca


def test_nmap_tcp_udp_odvojeno_i_paralelno():
    # ADR 0118: TCP i UDP odvojena pokretanja, batch paralelan po IP-u.
    tcp = sp.nmap_naredba("203.0.113.10", "tcp")
    udp = sp.nmap_naredba("203.0.113.10", "udp")
    assert "T:1-65535" in tcp and "-sU" not in tcp
    # UDP samo poznati portovi (ADR 0130), ne puni opseg
    assert "U:1-65535" not in udp and "-sS" not in udp
    assert any(p.startswith("U:53") for p in udp)
    # ADR 0123: UDP bez ponovnog pokušaja, TCP rezerva s jednim;
    # strop po protokolu 15 minuta, ne 6 sati.
    assert udp[udp.index("--max-retries") + 1] == "0"
    assert tcp[tcp.index("--max-retries") + 1] == "1"
    assert "--min-rate" in udp and "--min-rate" in tcp
    assert sp.TIMEOUT_S == 900
    pozivi = []

    class Proces:
        returncode = 0
        stderr = ""

        def __init__(self, stdout):
            self.stdout = stdout

    def pokreni(naredba, **kw):
        pozivi.append(naredba)
        return Proces(XML_OK)

    nakon = []
    rezultat = sp.skeniraj_ip("203.0.113.10", pokreni=pokreni,
                              nakon_tcp=nakon.append)
    assert len(pozivi) == 2 and len(nakon) == 1
    assert rezultat["sazetak"]["tcp_open"] == 4  # TCP+UDP XML zbrojeni
    import inspect
    assert inspect.signature(sp.obradi_batch).parameters[
        "paralelno"].default == 16


def test_masscan_tcp_parsiranje():
    rezultat = sp.parsiraj_masscan(
        "#masscan\nopen tcp 443 203.0.113.10 123\n"
        "open tcp 80 203.0.113.10 123\n# end\n")
    assert [o["port"] for o in rezultat["otvoreni"]] == [80, 443]
    assert rezultat["sazetak"]["tcp_open"] == 2
    assert rezultat["sazetak"]["tcp_filtered"] == 65533
