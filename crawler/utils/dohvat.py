"""Dohvat preko HTTP-a (urllib) i content-addressed pohrana na disk.

Sirovi HTML i datoteke uvijek idu na disk (odluka vlasnika), putanja je
određena SHA-256 otiskom sadržaja: <data_dir>/<vrsta>/<hash[:2]>/<hash>.<ext>
Isti sadržaj se fizički sprema samo jednom.

Bot zaštita (ADR 0090): neke domene (npr. iza Cloudflare-a) crawleru
bez JavaScripta vraćaju 403 s JS provjerom („Just a moment…“), dok
preglednik stranicu uredno otvori. Tada se stranica jednom dohvati
pravim preglednikom (Playwright Chromium), i dalje s poštenim
PRAPROD User-Agentom i uz robots.txt / razmak po hostu. Interaktivna
provjera (CAPTCHA/Turnstile klik) ne rješava se automatski — bilježi
se nalaz „bot zaštita“ i ide se dalje.
"""
import gzip
import hashlib
import os
import socket
import time
import urllib.error
import urllib.request

# Oznake challenge stranice bot zaštite (Cloudflare i slični).
_OZNAKE_BOT_ZASTITE = (
    "just a moment",
    "cf-challenge",
    "challenge-platform",
    "cf-mitigated",
    "attention required",
    "verify you are human",
    "checking your browser",
    "ddos protection by",
)


class Odgovor:
    def __init__(self, status, final_url, headers, sadrzaj, prevelik=False,
                 bot_zastita=False, nacin="http"):
        self.status = status
        self.final_url = final_url
        self.headers = headers or {}
        self.sadrzaj = sadrzaj or b""
        self.prevelik = prevelik
        # bot_zastita: odgovor je JS provjera bot zaštite, ne sadržaj.
        # nacin: "http" (urllib) ili "preglednik" (fallback, ADR 0090).
        self.bot_zastita = bot_zastita
        self.nacin = nacin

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


def je_bot_zastita(status, headers, sadrzaj):
    """Je li odgovor JS provjera bot zaštite (403/429/503 + oznake),
    a ne pravo pristupa ni greška poslužitelja (ADR 0090)."""
    if status not in (403, 429, 503):
        return False
    for kljuc, vrijednost in (headers or {}).items():
        if kljuc.lower() == "cf-mitigated" and \
                "challenge" in str(vrijednost).lower():
            return True
    tijelo = (sadrzaj or b"")[:65536].decode("utf-8", "ignore").lower()
    return any(oznaka in tijelo for oznaka in _OZNAKE_BOT_ZASTITE)


def je_prolazna_dns_greska(greska):
    """Je li greška prolazni pad DNS razrješenja (ADR 0122)?

    Odgađa se samo privremena nemogućnost razrješenja imena
    (EAI_AGAIN / Temporary failure, SERVFAIL, odbijen DNS upit),
    ne i trajno nepostojeća domena (EAI_NONAME / NXDOMAIN),
    odbijena veza, timeout, SSL ni HTTP status. Time prolazni pad
    resolvera ne gubi domenu i njezine poddomene, a ostale greške
    i dalje završavaju bez ponavljanja (ADR 0105).
    """
    vidjene = set()
    trenutna = greska
    while trenutna is not None and id(trenutna) not in vidjene:
        vidjene.add(id(trenutna))
        if isinstance(trenutna, socket.gaierror):
            if trenutna.errno == socket.EAI_AGAIN:
                return True
            tekst = str(trenutna).lower()
            return any(oznaka in tekst for oznaka in (
                "temporary failure in name resolution",
                "temporary failure in name",
                "servfail",
                "server failure",
                "dns query refused",
                "name resolution timed out",
            ))
        sljedeca = getattr(trenutna, "reason", None)
        if sljedeca is None:
            sljedeca = getattr(trenutna, "__cause__", None)
        if sljedeca is None:
            sljedeca = getattr(trenutna, "__context__", None)
        trenutna = sljedeca
    tekst = str(greska).lower()
    return any(oznaka in tekst for oznaka in (
        "temporary failure in name resolution",
        "temporary failure in name",
        "servfail",
        "dns query refused",
        "name resolution timed out",
    ))


def _raspakiraj(headers, sadrzaj):
    kodiranje = ""
    for kljuc, vrijednost in (headers or {}).items():
        if kljuc.lower() == "content-encoding":
            kodiranje = str(vrijednost).lower()
    if "gzip" in kodiranje and sadrzaj:
        try:
            return gzip.decompress(sadrzaj)
        except Exception:
            return sadrzaj
    return sadrzaj


def dohvati(url, user_agent, timeout_s=30.0, max_bytes=None):
    """GET s ograničenjem veličine. HTTP greške vraćaju status i tijelo.

    Zaglavlja su potpunija, ali poštena: isti identificirajući
    User-Agent, bez lažnog predstavljanja kao preglednik (ADR 0090)."""
    zahtjev = urllib.request.Request(url, headers={
        "User-Agent": user_agent,
        "Accept": "text/html,application/xhtml+xml,application/pdf,"
                  "image/*,*/*;q=0.8",
        "Accept-Language": "hr,en;q=0.8",
        "Accept-Encoding": "gzip",
    })
    granica = (max_bytes + 1) if max_bytes else None
    try:
        with urllib.request.urlopen(zahtjev, timeout=timeout_s) as odg:
            sadrzaj = odg.read(granica) if granica else odg.read()
            zaglavlja = dict(odg.headers)
            return Odgovor(odg.status, odg.geturl(), zaglavlja,
                           _raspakiraj(zaglavlja, sadrzaj),
                           bool(max_bytes and len(sadrzaj) > max_bytes),
                           bot_zastita=je_bot_zastita(
                               odg.status, zaglavlja, sadrzaj))
    except urllib.error.HTTPError as e:
        try:
            sadrzaj = e.read(granica) if granica else e.read()
        except Exception:
            sadrzaj = b""
        zaglavlja = dict(e.headers or {})
        return Odgovor(e.code, e.geturl() or url, zaglavlja,
                       _raspakiraj(zaglavlja, sadrzaj),
                       bot_zastita=je_bot_zastita(e.code, zaglavlja,
                                                  sadrzaj))


def dohvati_preglednikom(url, user_agent, timeout_s=45.0, max_bytes=None):
    """Fallback pravim preglednikom (Playwright Chromium, ADR 0090).

    Isti pošteni User-Agent; čeka da se JS provjera sama razriješi.
    Ako ostane interaktivna provjera (CAPTCHA/Turnstile), vraća
    odgovor s bot_zastita=True — ne rješava se automatski."""
    if os.path.isdir("/opt/praprod/ms-playwright"):
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH",
                              "/opt/praprod/ms-playwright")
    from playwright.sync_api import sync_playwright

    rok_ms = int(timeout_s * 1000)
    with sync_playwright() as pw:
        preglednik = pw.chromium.launch(headless=True,
                                        args=["--no-sandbox"])
        try:
            kontekst = preglednik.new_context(
                user_agent=user_agent, locale="hr-HR")
            stranica = kontekst.new_page()
            odgovor = stranica.goto(url, wait_until="domcontentloaded",
                                    timeout=rok_ms)
            status = odgovor.status if odgovor else 200
            # JS provjera se obično sama razriješi i stranica se
            # ponovno učita; pričekaj kratko da challenge nestane.
            kraj = time.monotonic() + min(15.0, timeout_s / 2)
            while time.monotonic() < kraj:
                html = stranica.content()
                if not je_bot_zastita(
                        403, {}, html.encode("utf-8", "ignore")):
                    break
                stranica.wait_for_timeout(1000)
            html = stranica.content()
            sadrzaj = html.encode("utf-8")
            if max_bytes and len(sadrzaj) > max_bytes:
                sadrzaj = sadrzaj[:max_bytes + 1]
            if je_bot_zastita(403, {}, sadrzaj):
                return Odgovor(403, stranica.url,
                               {"Content-Type": "text/html; charset=utf-8"},
                               sadrzaj, bot_zastita=True,
                               nacin="preglednik")
            return Odgovor(200 if status in (403, 429, 503) else status,
                           stranica.url,
                           {"Content-Type": "text/html; charset=utf-8"},
                           sadrzaj,
                           bool(max_bytes and len(sadrzaj) > max_bytes),
                           nacin="preglednik")
        finally:
            preglednik.close()


def dohvati_s_fallbackom(url, user_agent, timeout_s=30.0, max_bytes=None,
                         preglednik=None):
    """Dohvat stranice: prvo HTTP, a kod bot zaštite jednom pravim
    preglednikom (ADR 0090). Ako fallback ne prođe, vraća izvorni
    odgovor označen bot_zastita=True da se nalaz zabilježi."""
    odg = dohvati(url, user_agent, timeout_s, max_bytes)
    if not odg.bot_zastita:
        return odg
    preglednik = preglednik or dohvati_preglednikom
    try:
        pricuvni = preglednik(url, user_agent,
                              max(timeout_s, 45.0), max_bytes)
    except Exception:
        return odg
    if pricuvni is not None and not pricuvni.bot_zastita and \
            pricuvni.status == 200 and pricuvni.sadrzaj:
        return pricuvni
    return odg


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
