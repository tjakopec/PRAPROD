import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import upravljac_opterecenja as uo


def test_cpu_posto():
    assert uo.cpu_posto((100, 1000), (150, 2000)) == 95.0
    assert uo.cpu_posto((0, 0), (500, 1000)) == 50.0
    assert uo.cpu_posto((10, 100), (10, 100)) == 0.0


def test_crawler_skala_po_redu():
    assert uo.zeljene_instance("pobiranje", 0, 10, 4) == 4
    assert uo.zeljene_instance("pobiranje", 266, 10, 4) == 17
    assert uo.zeljene_instance("pobiranje", 5000, 10, 4) == 24


def test_cpu_zastita_bez_rasta_i_gasenje():
    assert uo.zeljene_instance("pobiranje", 5000, 90, 10) == 10
    assert uo.zeljene_instance("pobiranje", 5000, 96, 10) == 6
    assert uo.zeljene_instance("snimke", 5000, 96, 6) == 2
    assert uo.zeljene_instance("snimke", 5000, 96, 3) == 1


def test_snimke_lighthouse_w3c_pragovi():
    assert uo.zeljene_instance("snimke", 10, 10, 1) == 2
    assert uo.zeljene_instance("snimke", 50, 10, 1) == 4
    assert uo.zeljene_instance("lighthouse", 500, 10, 1) == 6
    assert uo.zeljene_instance("w3c", 50, 10, 1) == 3
    assert uo.zeljene_instance("w3c", 500, 10, 1) == 4


def test_ocr_kvota():
    assert uo.ocr_kvota(0, 10) == 800
    assert uo.ocr_kvota(100, 10) == 2000
    assert uo.ocr_kvota(5000, 10) == 2600
    assert uo.ocr_kvota(100, 75) == 1600
    assert uo.ocr_kvota(100, 90) == 800


def test_jedinice():
    assert uo.jedinice("pobiranje", 2) == [
        "praprod-crawler@1.service", "praprod-crawler@2.service"]
    assert uo.jedinice("snimke", 3) == [
        "praprod-snimke.service", "praprod-snimke@2.service",
        "praprod-snimke@3.service"]


class LazniSystemctl:
    def __init__(self, aktivne):
        self.aktivne = set(aktivne)
        self.naredbe = []

    def __call__(self, args, **kw):
        self.naredbe.append(args)
        class Rez:
            stdout = ""
        rez = Rez()
        if args[1] == "is-active":
            rez.stdout = "\n".join(
                "active" if a in self.aktivne else "inactive"
                for a in args[2:])
        elif args[1] == "start":
            self.aktivne.add(args[2])
        elif args[1] == "stop":
            self.aktivne.discard(args[2])
        return rez


def test_ciklus_skala_gore_odmah_dolje_s_histerezom():
    lazni = LazniSystemctl([f"praprod-crawler@{i}.service"
                            for i in range(1, 5)])
    up = uo.Upravljac(pokreni=lazni)
    up.ciklus(10, {"pobiranje": 266, "ocr": 100})
    assert "praprod-crawler@17.service" in lazni.aktivne
    assert any("CPUQuota=2000%" in " ".join(n) for n in lazni.naredbe)
    # Red nestane: gašenje tek nakon 3 ciklusa.
    up.ciklus(10, {"pobiranje": 0, "ocr": 0})
    up.ciklus(10, {"pobiranje": 0, "ocr": 0})
    assert "praprod-crawler@17.service" in lazni.aktivne
    up.ciklus(10, {"pobiranje": 0, "ocr": 0})
    assert "praprod-crawler@17.service" not in lazni.aktivne
    assert "praprod-crawler@4.service" in lazni.aktivne
