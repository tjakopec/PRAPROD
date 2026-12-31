"""Dohvat preko HTTP-a (urllib) i content-addressed pohrana na disk.

Sirovi HTML i datoteke uvijek idu na disk (odluka vlasnika), putanja je
određena SHA-256 otiskom sadržaja: <data_dir>/<vrsta>/<hash[:2]>/<hash>.<ext>
Isti sadržaj se fizički sprema samo jednom.
"""
import hashlib
import os
import urllib.error
import urllib.request


class Odgovor:
    def __init__(self, status, final_url, headers, sadrzaj, prevelik=False):
        self.status = status
        self.final_url = final_url
        self.headers = headers or {}
        self.sadrzaj = sadrzaj or b""
        self.prevelik = prevelik

    @property
    def content_type(self):
        return self.headers.get("Content-Type", "")

    @property
    def velicina(self):
        """Veličina odgovora u bajtovima (metapodatak, ADR 0043):
        Content-Length zaglavlje, inače stvarna duljina tijela."""
        for kljuc, vrijednost in self.headers.items():
            if kljuc.lower() == "content-length":
                try:
                    return int(vrijednost)
                except (TypeError, ValueError):
                    break
        return None if self.prevelik else len(self.sadrzaj)


def dohvati(url, user_agent, timeout_s=30.0, max_bytes=None):
    """GET s ograničenjem veličine. HTTP greške vraćaju status i tijelo."""
    zahtjev = urllib.request.Request(url, headers={
        "User-Agent": user_agent,
        "Accept": "*/*",
    })
    granica = (max_bytes + 1) if max_bytes else None
    try:
        with urllib.request.urlopen(zahtjev, timeout=timeout_s) as odg:
            sadrzaj = odg.read(granica) if granica else odg.read()
            return Odgovor(odg.status, odg.geturl(), dict(odg.headers),
                           sadrzaj, bool(max_bytes and len(sadrzaj) > max_bytes))
    except urllib.error.HTTPError as e:
        try:
            sadrzaj = e.read(granica) if granica else e.read()
        except Exception:
            sadrzaj = b""
        return Odgovor(e.code, e.geturl() or url, dict(e.headers or {}), sadrzaj)


def sha256(sadrzaj: bytes) -> str:
    return hashlib.sha256(sadrzaj).hexdigest()


def spremi_content_addressed(data_dir, vrsta, sadrzaj: bytes, ekstenzija):
    """Sprema sadržaj po otisku; vraća (putanja, hash, je_li_novo)."""
    otisak = sha256(sadrzaj)
    ext = (ekstenzija or "bin").lower().lstrip(".")[:10] or "bin"
    mapa = os.path.join(data_dir, vrsta, otisak[:2])
    putanja = os.path.join(mapa, f"{otisak}.{ext}")
    if os.path.exists(putanja):
        return putanja, otisak, False
    os.makedirs(mapa, exist_ok=True)
    privremena = putanja + f".tmp-{os.getpid()}"
    with open(privremena, "wb") as f:
        f.write(sadrzaj)
    os.replace(privremena, putanja)
    return putanja, otisak, True
