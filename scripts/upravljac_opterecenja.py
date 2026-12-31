"""Upravljač opterećenja (autoscaler, ADR 0063).

Cilj vlasnika: stroj s poslovima radi oko 80 % CPU-a, web i AI
korisnici zadržavaju prednost (batch slice kvota 2600 % = 26/32
jezgre, CPUWeight=20 na batch servisima).

Svakih 60 s upravljač čita CPU iz /proc/stat (delta od prošlog
ciklusa) i dubine redova aktivnih + završenih pobiranja (isti brojevi
kao ploča poslova, ADR 0032/0048; pauzirano/nacrt se ne broji), pa:

- crawler: instance praprod-crawler@1..N (baza 4, najviše 128,
  ADR 0097); željeni broj je zbroj postavki niti aktivnih pobiranja
  (crawling.thread_count), ograničen redom koji čeka/radi;
  posao se uzima s FOR UPDATE SKIP LOCKED pa je skaliranje sigurno,
  razmak 2 s/host ne mijenja se — paralelno se radi više hostova;
- OCR/vision: CPUQuota dinamički 800/1600/2000 % (systemctl
  set-property, bez restarta workera);
- snimke/Lighthouse/W3C: dodatne template instance @2..@N, posao se
  preuzima advisory lockom po stranici pa nema dvostrukog rada.

Skaliranje gore je odmah, dolje tek nakon 3 ciklusa zaredom s manjom
željom (histereza). Iznad 88 % CPU-a nema rasta, iznad 94 % dodatne
instance se gase. Baza (crawler@1..4 i po jedna instanca ostalih)
nikad se ne gasi odavde.
"""
import argparse
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "tvrdnje"))

CILJ_CPU = 80
CPU_BEZ_RASTA = 88
CPU_GASI = 94
CIKLUSA_ZA_GASENJE = 3

# vrsta: (bazne instance, najviše instanci, pragovi reda za rast)
VRSTE = {
    "pobiranje": {"baza": 4, "max": 128},
    "snimke": {"baza": 1, "max": 6},
    "lighthouse": {"baza": 1, "max": 6},
    "w3c": {"baza": 1, "max": 4},
    "ocr": {"baza": 1, "max": 8},
}


def procitaj_cpu():
    """(idle, ukupno) jiffies iz /proc/stat."""
    with open("/proc/stat") as f:
        for redak in f:
            if redak.startswith("cpu "):
                dijelovi = [int(x) for x in redak.split()[1:]]
                idle = dijelovi[3] + (dijelovi[4] if len(dijelovi) > 4 else 0)
                return idle, sum(dijelovi)
    return 0, 0


def cpu_posto(prije, poslije):
    """Postotak zauzetog CPU-a između dva očitanja /proc/stat."""
    d_idle = poslije[0] - prije[0]
    d_ukupno = poslije[1] - prije[1]
    if d_ukupno <= 0:
        return 0.0
    return max(0.0, min(100.0, 100.0 * (1 - d_idle / d_ukupno)))


def _zeljeno_po_redu(vrsta, ceka, niti=None, radi=0):
    if vrsta == "pobiranje":
        if niti is not None:
            # Postavka niti po pobiranju (ADR 0097): instance prate
            # zbroj niti aktivnih pobiranja, ali ne više od poslova
            # koji čekaju ili rade i ne iznad fizičkog stropa 128.
            return max(4, min(128, niti, ceka + radi))
        if ceka <= 8:
            return 4
        return min(24, 4 + ceka // 20)
    if vrsta in ("snimke", "lighthouse"):
        if ceka > 80:
            return 6
        if ceka > 20:
            return 4
        if ceka > 5:
            return 2
        return 1
    if vrsta == "ocr":
        if ceka > 5000:
            return 8
        if ceka > 2000:
            return 6
        if ceka > 500:
            return 4
        if ceka > 100:
            return 2
        return 1
    if vrsta == "w3c":
        if ceka > 100:
            return 4
        if ceka > 40:
            return 3
        if ceka > 10:
            return 2
        return 1
    return 1


def zeljene_instance(vrsta, ceka, cpu, trenutne, niti=None, radi=0):
    """Željeni broj instanci uz CPU zaštitu (bez histereze)."""
    cfg = VRSTE[vrsta]
    zeljeno = _zeljeno_po_redu(vrsta, ceka, niti=niti, radi=radi)
    if cpu > CPU_GASI:
        zeljeno = min(zeljeno, max(cfg["baza"], trenutne - 4))
    elif cpu > CPU_BEZ_RASTA:
        zeljeno = min(zeljeno, trenutne)
    return max(cfg["baza"], min(cfg["max"], zeljeno))


def ocr_kvota(ceka, cpu):
    """CPUQuota % za OCR/vision: red + slobodan CPU = više jezgri."""
    if not ceka:
        return 800
    if cpu < 70:
        # Velik red: OCR smije do pune batch kvote (2600 %); niti
        # često čekaju mrežu/vision pa CPU izgleda slobodan i kvota
        # je padala usred posla (ADR 0086).
        return 2600 if ceka > 2000 else 2000
    if cpu < 85:
        return 1600
    return 800


def jedinice(vrsta, broj):
    """Nazivi systemd jedinica za prvih `broj` instanci vrste."""
    if vrsta == "pobiranje":
        return [f"praprod-crawler@{i}.service" for i in range(1, broj + 1)]
    imena = {"snimke": "praprod-snimke", "lighthouse": "praprod-lighthouse",
             "w3c": "praprod-w3c", "ocr": "praprod-vision-ocr"}
    baza = imena[vrsta]
    return [f"{baza}.service"] + [f"{baza}@{i}.service"
                                   for i in range(2, broj + 1)]


def sve_jedinice(vrsta):
    return jedinice(vrsta, VRSTE[vrsta]["max"])


class Upravljac:
    def __init__(self, pokreni=subprocess.run, dry_run=False):
        self.pokreni = pokreni
        self.dry_run = dry_run
        self.manje_zaredom = {v: 0 for v in VRSTE}
        self.ocr_kvota_sada = None

    def _systemctl(self, *args):
        if self.dry_run:
            print("dry-run systemctl", " ".join(args), flush=True)
            return ""
        rez = self.pokreni(["systemctl", *args], capture_output=True,
                           text=True, timeout=60)
        return rez.stdout.strip()

    def aktivne(self, vrsta):
        """Broj aktivnih instanci vrste (samo dodatne se diraju)."""
        nazivi = sve_jedinice(vrsta)
        izlaz = self._systemctl("is-active", *nazivi)
        stanja = izlaz.splitlines() if izlaz else []
        return sum(1 for s in stanja
                   if s.strip() in ("active", "activating"))

    def primijeni(self, vrsta, zeljeno, trenutne):
        """Pokreni/ugasi dodatne instance; vrati opis akcija."""
        akcije = []
        cilj = jedinice(vrsta, zeljeno)
        sve = sve_jedinice(vrsta)
        baza = VRSTE[vrsta]["baza"]
        for naziv in cilj[baza:]:
            stanje = self._systemctl("is-active", naziv)
            if stanje not in ("active", "activating"):
                self._systemctl("start", naziv)
                akcije.append(f"start {naziv}")
        for naziv in sve[zeljeno:]:
            stanje = self._systemctl("is-active", naziv)
            if stanje in ("active", "activating"):
                self._systemctl("stop", naziv)
                akcije.append(f"stop {naziv}")
        return akcije

    def ciklus(self, cpu, redovi):
        """Jedan ciklus: redovi = {kljuc: ceka}; vrati log redak."""
        akcije = []
        for vrsta in VRSTE:
            trenutne = max(VRSTE[vrsta]["baza"], self.aktivne(vrsta))
            zeljeno = zeljene_instance(
                vrsta, redovi.get(vrsta, 0), cpu, trenutne,
                niti=redovi.get("pobiranje_niti") if vrsta == "pobiranje"
                else None,
                radi=redovi.get("pobiranje_radi", 0))
            if zeljeno < trenutne and cpu <= CPU_GASI:
                self.manje_zaredom[vrsta] += 1
                if self.manje_zaredom[vrsta] < CIKLUSA_ZA_GASENJE:
                    zeljeno = trenutne
            else:
                self.manje_zaredom[vrsta] = 0
            if zeljeno != trenutne:
                akcije += self.primijeni(vrsta, zeljeno, trenutne)
        ukupna_kvota = ocr_kvota(redovi.get("ocr", 0), cpu)
        instance = max(1, self.aktivne("ocr"))
        kvota = max(200, ukupna_kvota // instance)
        if kvota != self.ocr_kvota_sada:
            for naziv in jedinice("ocr", VRSTE["ocr"]["max"]):
                self._systemctl("set-property", "--runtime", naziv,
                                f"CPUQuota={kvota}%")
            akcije.append(f"ocr CPUQuota={kvota}%/instanca")
            self.ocr_kvota_sada = kvota
        redak = (f"cpu={cpu:.0f}% redovi="
                 + ",".join(f"{k}:{redovi.get(k, 0)}" for k in
                            ("pobiranje", "ocr", "snimke", "lighthouse",
                             "w3c", "embedding"))
                 + " akcije=" + ("; ".join(akcije) if akcije else "-"))
        print(redak, flush=True)
        return redak


def redovi_iz_baze(conn):
    """Dubine redova aktivnih + završenih pobiranja (ploča poslova)."""
    import poslovi_ploca
    ukupno = {}
    with conn.cursor() as cur:
        for status in ("active", "done"):
            for v in poslovi_ploca._vrste_za_status(cur, status):
                ukupno[v["kljuc"]] = ukupno.get(v["kljuc"], 0) + v["ceka"]
                if v["kljuc"] == "pobiranje":
                    ukupno["pobiranje_radi"] = (
                        ukupno.get("pobiranje_radi", 0) + v.get("radi", 0))
        # Zbroj postavki niti aktivnih pobiranja s uključenim
        # pobiranjem (ADR 0097); bez stupca (stara baza) preskoči.
        try:
            cur.execute(
                "SELECT COALESCE(sum(thread_count), 0) FROM crawling "
                "WHERE status = 'active' AND job_crawl")
            ukupno["pobiranje_niti"] = int(cur.fetchone()[0])
        except Exception:
            conn.rollback()
    return ukupno


def main(argv=None):
    p = argparse.ArgumentParser(
        description="Upravljač opterećenja PRAPROD workera (ADR 0063)")
    p.add_argument("--trajni", action="store_true")
    p.add_argument("--poll-seconds", type=int, default=60)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)
    import psycopg
    upravljac = Upravljac(dry_run=args.dry_run)
    prije = procitaj_cpu()
    time.sleep(5)
    while True:
        poslije = procitaj_cpu()
        cpu = cpu_posto(prije, poslije)
        prije = poslije
        try:
            with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
                redovi = redovi_iz_baze(conn)
            upravljac.ciklus(cpu, redovi)
        except Exception as greska:
            # Upravljač ne pada: greška ciklusa ne smije u restart krug.
            print(f"upravljač ciklus pao: {greska}", flush=True)
        if not args.trajni:
            return 0
        time.sleep(args.poll_seconds)


if __name__ == "__main__":
    sys.exit(main())
