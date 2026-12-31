"""Vision/OCR ekstrakcija teksta dokumenata i slika bez teksta.

Kad klasična ekstrakcija (pypdf, zip-XML, ...) ne nađe znakove, dokument
se renderira stranicu po stranicu (PDF preko PyMuPDF, uredski formati
preko LibreOfficea u PDF, slike izravno) i svaka se stranica šalje
vision modelu na ffosaiju (Ollama):

  1. tesseract hrv+eng - klasični OCR, ~0,8 s/stranica (mjereno)
  2. deepseek-ocr:3b  - specijalizirani vision OCR (~157 s/stranica
     pod opterećenjem), kad Tesseract ne nađe znakove
  3. qwen3-vl:8b      - opći vision model, zadnji fallback

Plain tekst svih stranica upisuje se u document_text s oznakom kako je
tekst dobiven (extraction_method='vision-ocr', tool='vision:<model>'),
anonimiziran, i dijeli u text_chunk chunkove za embedding/RAG i kao
dokaz tvrdnjama stručnjaka. Idempotentno: dokumenti s tekstom se
preskaču. Retroaktivno prolazi postojeće dokumente bez teksta;
--slike uključuje i samostalne slike (page_resource image).

Primjer (ffosai):
  set -a; . /etc/praprod/praprod.env; set +a
  /opt/praprod/venv/bin/python scripts/vision_ocr_dokumenata.py --limit 10
  /opt/praprod/venv/bin/python scripts/vision_ocr_dokumenata.py \
      --url-like '%Sazetak_M202%' --preuzmi-nedostajuce --tvrdnje

Trajni worker (ADR 0042, servis praprod-vision-ocr) neprestano
provjerava red pobiranja s uključenim OCR/vision: dokumenti idu prije
slika, slike se obrađuju samo Tesseractom, pauzirano/nacrt pobiranje
se ne obrađuje, a završeno smije dovršiti obradu. Svaki pokušaj
bilježi se na resursu (ocr_checked_at/ocr_status), pa se dokument bez
teksta ne vrti u krug, a prolazna greška ponavlja tek nakon 24 sata.
"""
import argparse
import base64
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))

from utils.anonimizator import anonimiziraj  # noqa: E402
from utils.dokumenti import chunkovi, izvuci_tekst  # noqa: E402
from utils.tipovi_dokumenata import (  # noqa: E402
    POZNATI, cisti_mime, ekstenzija_za_mime, prepoznaj_mime)

OLLAMA = os.environ.get("OLLAMA_URL", "http://localhost:11434")
MODELI = ["deepseek-ocr:3b", "qwen3-vl:8b"]
MIN_ZNAKOVA = 20
UREDSKI = {"doc", "docx", "xls", "xlsx", "ppt", "pptx", "odt", "ods",
           "odp", "rtf"}
SLIKE = {"jpg", "jpeg", "png", "gif", "webp", "bmp", "tif", "tiff",
         "ico"}
# Prolazne greške smiju se ponoviti nakon 24 h; "ok" (i kratak tekst) i
# "bez-teksta" završeni su rezultati i ne vrte se u krug (ADR 0042).
PONOVI_STATUSI = ("ne-moze-renderirati", "nema-datoteke", "greska")
# Vision je spori red (ADR 0086): kratak timeout, malo paralelnih
# poziva globalno (file lock slotovi, svi procesi), kapica stranica
# po dokumentu i osigurač nakon uzastopnih grešaka (npr. CUDA OOM).
VISION_TIMEOUT = int(os.environ.get("OCR_VISION_TIMEOUT", "180"))
VISION_PARALELNO = int(os.environ.get("OCR_VISION_PARALELNO", "3"))
VISION_MAKS_STRANICA = int(os.environ.get("OCR_VISION_MAKS_STRANICA", "30"))
_vision_brojac = {"gresaka": 0, "pauza_do": 0.0}
_vision_brava = threading.Lock()


def ekstenzija(url, local_path=""):
    for izvor in (local_path or "", url or ""):
        dio = izvor.split("?")[0].rsplit(".", 1)
        if len(dio) == 2 and 1 < len(dio[1]) <= 5:
            return dio[1].lower()
    return ""


def ollama_ocr(model, png):
    prompt = ("Transcribe all text in this document page exactly, "
              "plain text only, no commentary.")
    if model.startswith("qwen3-vl"):
        prompt += " /no_think"
    body = json.dumps({
        "model": model, "prompt": prompt,
        "images": [base64.b64encode(png).decode()],
        "stream": False, "options": {"temperature": 0},
    }).encode()
    req = urllib.request.Request(
        OLLAMA + "/api/generate", data=body,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=VISION_TIMEOUT) as r:
        return (json.load(r).get("response") or "").strip()


def tesseract_ocr(png):
    if not shutil.which("tesseract"):
        return ""
    try:
        p = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "hrv+eng"],
            input=png, capture_output=True, timeout=120)
        return p.stdout.decode("utf-8", "replace").strip()
    except Exception:
        return ""


def stranica_prazna(png):
    """Gotovo bijela stranica: vision model na njoj nema što čitati."""
    try:
        from PIL import Image, ImageStat
        slika = Image.open(io.BytesIO(png)).convert("L")
        slika.thumbnail((200, 200))
        return ImageStat.Stat(slika).mean[0] > 252
    except Exception:
        return False


class _VisionSlot:
    """Globalna kapica paralelnih vision poziva preko file lockova.

    Semaphore u procesu ne vrijedi: radi 8 OCR procesa, pa bi svaki
    smio 3 poziva i GPU bi opet pao na OOM-u (ADR 0086). Slotovi su
    datoteke u data direktoriju; flock drži samo jedan proces.
    """

    def __enter__(self):
        self._datoteka = None
        try:
            import fcntl
            osnova = os.environ.get(
                "OCR_VISION_SLOT_DIR",
                os.path.join(os.environ.get("PRAPROD_DATA_DIR",
                                            "/opt/praprod/podaci"),
                             "vision-slotovi"))
            os.makedirs(osnova, exist_ok=True)
            rok = time.time() + 300
            while time.time() < rok:
                for i in range(max(1, VISION_PARALELNO)):
                    datoteka = open(os.path.join(osnova, f"slot-{i}.lock"),
                                    "w")
                    try:
                        fcntl.flock(datoteka, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        self._datoteka = datoteka
                        return True
                    except OSError:
                        datoteka.close()
                time.sleep(2)
            return False
        except Exception:
            return True  # bez slotova radije radi nego stani

    def __exit__(self, *args):
        if self._datoteka is not None:
            self._datoteka.close()
        return False


def vision_poziv(model, png):
    """Vision poziv uz osigurač: 3 uzastopne greške = pauza 10 min."""
    with _vision_brava:
        if time.time() < _vision_brojac["pauza_do"]:
            return ""
    try:
        with _VisionSlot() as slot:
            if not slot:
                print("  vision slot zauzet, preskačem", flush=True)
                return ""
            tekst = ollama_ocr(model, png)
    except Exception as e:
        with _vision_brava:
            _vision_brojac["gresaka"] += 1
            if _vision_brojac["gresaka"] >= 3:
                _vision_brojac["pauza_do"] = time.time() + 600
                _vision_brojac["gresaka"] = 0
                print("  vision osigurač: pauza 10 min", flush=True)
        print(f"  {model} greška: {e}", flush=True)
        return ""
    with _vision_brava:
        _vision_brojac["gresaka"] = 0
    return tekst


def ocr_sve_stranice(stranice, bez_vision=False):
    """Tesseract za cijeli dokument prvo; vision samo ako teksta nema.

    Prije je prazna/naslovna stranica velikog dokumenta slala nit u
    vision na 15+ minuta iako su ostale stranice imale tekst
    (ADR 0086). Sada vision ide samo kad ukupan Tesseract tekst ne
    prolazi prag, samo na neprazne stranice i najviše
    VISION_MAKS_STRANICA po dokumentu.
    """
    tekstovi = [tesseract_ocr(png) for png in stranice]
    alati = ["ocr:tesseract-hrv-eng"] * len(stranice)
    ukupno = sum(len(t.strip()) for t in tekstovi)
    if not bez_vision and ukupno < MIN_ZNAKOVA:
        poziva = 0
        for i, png in enumerate(stranice):
            if poziva >= VISION_MAKS_STRANICA:
                break
            if len(tekstovi[i].strip()) >= MIN_ZNAKOVA:
                continue
            if stranica_prazna(png):
                continue
            poziva += 1
            for model in MODELI:
                tekst = vision_poziv(model, png)
                if len(tekst.strip()) >= MIN_ZNAKOVA:
                    tekstovi[i] = tekst.strip()
                    alati[i] = f"vision:{model}"
                    break
    parovi = [(t, a) for t, a in zip(tekstovi, alati) if t and t.strip()]
    return [t for t, _ in parovi], [a for _, a in parovi]


def renderiraj(sadrzaj, ext):
    """Vraća (lista PNG bajtova po stranici, razlog greške ili None).

    Razlog se bilježi u ocr_error: prije je ne-moze-renderirati u bazi
    bio bez razloga pa se uzrok nije mogao vidjeti (ADR 0076).
    """
    if ext in SLIKE:
        try:
            from PIL import Image
            img = Image.open(io.BytesIO(sadrzaj)).convert("RGB")
            buf = io.BytesIO()
            img.save(buf, "PNG")
            return [_smanji(buf.getvalue())], None
        except Exception as e:
            return [], f"slika {ext}: {e}"
    if ext in UREDSKI:
        sadrzaj, greska = _u_pdf(sadrzaj, ext)
        if not sadrzaj:
            return [], greska
        ext = "pdf"
    if ext == "pdf":
        try:
            import pymupdf
            doc = pymupdf.open(stream=sadrzaj, filetype="pdf")
            return ([_smanji(stranica.get_pixmap(dpi=150).tobytes("png"))
                     for stranica in doc], None)
        except Exception as e:
            return [], f"pdf: {e}"
    return [], f"nepodržana ekstenzija: {ext or '(bez)'}"


def _smanji(png, maks=1600):
    """Vision modeli su spori na velikim slikama; 1600 px je dovoljno."""
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(png))
        if max(img.size) <= maks:
            return png
        img.thumbnail((maks, maks))
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "PNG")
        return buf.getvalue()
    except Exception:
        return png


def _u_pdf(sadrzaj, ext):
    """Uredski dokument u PDF; vraća (bajtovi ili None, razlog greške).

    Svaka konverzija dobiva vlastiti LibreOffice profil
    (-env:UserInstallation): s istim profilom paralelne konverzije
    (8 OCR procesa x 8 niti) padaju na zaključavanju profila, pa je
    većina .doc/.xls završavala kao ne-moze-renderirati iako se
    pojedinačno konvertiraju bez problema (ADR 0076, mjereno
    2026-12-31: 4 od 8 paralelnih konverzija palo).
    """
    soffice = shutil.which("libreoffice") or shutil.which("soffice")
    if not soffice:
        return None, "libreoffice nije instaliran"
    with tempfile.TemporaryDirectory() as tmp:
        ulaz = os.path.join(tmp, f"dokument.{ext}")
        with open(ulaz, "wb") as f:
            f.write(sadrzaj)
        profil = "file://" + os.path.join(tmp, "profil")
        try:
            p = subprocess.run(
                [soffice, f"-env:UserInstallation={profil}",
                 "--headless", "--convert-to", "pdf",
                 "--outdir", tmp, ulaz],
                capture_output=True, timeout=600)
            pdf = os.path.join(tmp, "dokument.pdf")
            if os.path.exists(pdf):
                with open(pdf, "rb") as f:
                    return f.read(), None
            razlog = (p.stderr or p.stdout or b"").decode(
                "utf-8", "replace").strip().splitlines()
            return None, (f"libreoffice {ext} kod {p.returncode}: "
                          + (razlog[-1] if razlog else "bez PDF-a"))
        except Exception as e:
            return None, f"libreoffice {ext}: {e}"


def razred_http_statusa(status_code):
    """Zašto dokument nije dostupan, prema HTTP statusu (ADR 0088)."""
    if status_code in (404, 410):
        return "mrežna trulež"
    if status_code in (401, 403):
        return "pravo pristupa"
    if status_code and status_code >= 500:
        return "greška poslužitelja"
    return "nedostupno na poslužitelju"


def http_status_greske(greska):
    import urllib.error
    if isinstance(greska, urllib.error.HTTPError):
        return greska.code
    return None


def trajno_nedostupno(greska):
    """Je li greška preuzimanja trajna za ovo pobiranje?

    Odluka vlasnika (ADR 0088): dokument koji je povezan, a pri
    dohvaćanju vrati HTTP status greške (500, 403, 404, ...), dobiva
    zabilježen taj status i time je za ovo pobiranje završen —
    status se zapiše i ide se dalje, bez ponavljanja za 24 h i bez
    brojanja kao OCR greška. Razlog može biti mrežna trulež, pravo
    pristupa ili greška poslužitelja; u svakom slučaju zapisano je
    što je poslužitelj odgovorio. Mrtav host isto je završan.
    Timeout i SSL ostaju prolazne greške s ponavljanjem.
    """
    if http_status_greske(greska) is not None:
        return True
    tekst = str(greska).lower()
    # Mrtav host (npr. arhiva.fthm.hr, 174 dokumenta) neće oživjeti
    # ponavljanjem za 24 h unutar istog pobiranja (ADR 0086).
    return any(oznaka in tekst for oznaka in (
        "name or service not known", "nodename nor servname",
        "name resolution", "no route to host", "host is unreachable",
        "network is unreachable", "connection refused",
        "[errno 111]", "[errno 113]", "[errno 101]"))


def svg_tekst(sadrzaj):
    """Tekst iz SVG-a (vektorska slika): <text> elementi, bez OCR-a."""
    import html as html_mod
    import re
    try:
        izvor = sadrzaj.decode("utf-8", "replace")
    except Exception:
        return ""
    dijelovi = []
    for blok in re.findall(r"<text[^>]*>(.*?)</text>", izvor,
                           flags=re.S | re.I):
        cist = " ".join(html_mod.unescape(
            re.sub(r"<[^>]+>", " ", blok)).split())
        if cist:
            dijelovi.append(cist)
    return " ".join(dijelovi).strip()


def preuzmi(url):
    req = urllib.request.Request(
        urllib.parse.quote(url, safe=":/?&=%#"),
        headers={"User-Agent": "PRAPROD/1.0 (vision-ocr)"})
    zadnja = None
    # 60 s i najviše 2 pokušaja: mrtav host je prije držao nit
    # 3 x 300 s (ADR 0086). Trajne greške se ne ponavljaju.
    for _ in range(2):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as e:  # npr. IncompleteRead na velikom PDF-u
            zadnja = e
            if trajno_nedostupno(e):
                raise
            if "CERTIFICATE_VERIFY_FAILED" in str(e):
                # Kao statistika domene (ADR 0058): dokument postoji,
                # certifikat poslužitelja je neispravan; sadržaj se
                # samo čita, pa pričuvni dohvat bez provjere.
                import ssl
                ctx = ssl._create_unverified_context()
                with urllib.request.urlopen(req, timeout=60,
                                            context=ctx) as r:
                    return r.read()
    raise zadnja


def spremi_datoteku(sadrzaj, ext, data_dir):
    digest = hashlib.sha256(sadrzaj).hexdigest()
    putanja = os.path.join(data_dir, "resursi", digest[:2],
                           f"{digest}.{ext or 'bin'}")
    os.makedirs(os.path.dirname(putanja), exist_ok=True)
    if not os.path.exists(putanja):
        with open(putanja, "wb") as f:
            f.write(sadrzaj)
    return putanja


def kandidati(conn, limit=0, url_like=None, slike=False,
              preuzmi_nedostajuce=False):
    uvjet_vrste = ("(pr.is_document OR (pr.mime_type LIKE 'image/%%' "
                   "AND coalesce(pr.file_size_bytes, 0) > 20000))"
                   if slike else "pr.is_document")
    uvjet_datoteke = ("" if preuzmi_nedostajuce
                      else "AND pr.local_path IS NOT NULL")
    # Samo resursi pobiranja s uključenim OCR/vision (ADR 0019).
    # Ploča poslova i automatski završetak broje isti uvjet za
    # dokumente i slike (ADR 0048): nema gotovog teksta duljeg od
    # praga i pokušaj nije završen/recentan.
    sql = (f"SELECT pr.id, pr.resource_url, pr.local_path, pr.mime_type, "
           f"pr.is_document, pr.content_hash_sha256, pr.status_code "
           f"FROM page_resource pr "
           "JOIN crawling_domain cd ON cd.id = pr.crawling_domain_id "
           "JOIN crawling c ON c.id = cd.crawling_id AND c.job_ocr AND c.status NOT IN ('paused','draft') "
           f"WHERE {uvjet_vrste} {uvjet_datoteke} "
           "AND NOT EXISTS (SELECT 1 FROM document_text dt "
           "WHERE dt.page_resource_id = pr.id AND dt.status = 'done' "
           "AND coalesce(dt.char_count, 0) > %s) "
           "AND (pr.ocr_checked_at IS NULL OR "
           "(pr.ocr_status IN ('ne-moze-renderirati','nema-datoteke',"
           "'greska') AND pr.ocr_checked_at < "
           "now() - interval '24 hours')) ")
    parametri = [MIN_ZNAKOVA]
    if url_like:
        sql += "AND pr.resource_url ILIKE %s "
        parametri.append(url_like)
    # Dokumenti prije slika: ploča i tvrdnje prate dokumente, slike su
    # dopuna kad dokumenata nema dovoljno za pun batch.
    sql += "ORDER BY cd.crawling_id, pr.is_document DESC, pr.id"
    if limit:
        # Preuzimanje posla advisory lockom (ADR 0063): vise OCR
        # procesa ne radi isti resurs. Lock je po hashu sadržaja kad
        # postoji (ADR 0086): isti dokument na više resursa OCR-a se
        # jednom, ostali u sljedećem batchu kopiraju gotov tekst.
        # Ključ locka vraća se kao zadnji stupac za otključavanje.
        sql = (f"SELECT k.*, CASE WHEN k.content_hash_sha256 IS NOT NULL "
               f"THEN 7105000000000 + hashtext(k.content_hash_sha256) "
               f"ELSE 7104000000000 + k.id END AS kljuc_locka "
               f"FROM ({sql} LIMIT {int(limit) * 6}) k "
               "WHERE pg_try_advisory_lock(CASE WHEN "
               "k.content_hash_sha256 IS NOT NULL THEN "
               "7105000000000 + hashtext(k.content_hash_sha256) "
               "ELSE 7104000000000 + k.id END) "
               f"LIMIT {int(limit)}")
    with conn.cursor() as cur:
        cur.execute(sql, parametri)
        return cur.fetchall()



def hash_resursa(red):
    """SHA-256 sadržaja resursa: stupac ili ime datoteke (hash.ext)."""
    if len(red) > 5 and red[5]:
        return red[5]
    if len(red) > 2 and red[2]:
        ime = os.path.splitext(os.path.basename(red[2]))[0]
        if len(ime) == 64 and all(c in "0123456789abcdef" for c in ime):
            return ime
    return None


def postojeci_tekst(conn, otisak, pr_id):
    """Gotov tekst istog sadržaja na drugom resursu (deduplikacija).

    Trećina reda dokumenata već ima tekst za isti content_hash na
    drugom resursu (mjereno 2026-12-31, ADR 0086); kopiranje je
    trenutno umjesto ponovnog OCR-a.
    """
    with conn.cursor() as cur:
        cur.execute(
            "SELECT dt.extracted_text, dt.tool, dt.page_count "
            "FROM page_resource pr JOIN document_text dt "
            "ON dt.page_resource_id = pr.id AND dt.status = 'done' "
            "AND coalesce(dt.char_count, 0) > %s "
            "WHERE pr.content_hash_sha256 = %s AND pr.id <> %s "
            "ORDER BY dt.char_count DESC LIMIT 1",
            (MIN_ZNAKOVA, otisak, pr_id))
        return cur.fetchone()


def zabiljezi_tip_dokumenta(conn, pr_id, mime):
    """Upis stvarnog MIME tipa i veze na šifrarnik (ADR 0088).

    Novi format automatski ulazi u šifrarnik kao 'ceka-podrsku' dok
    mu se ne doda podrška (pravilo u AGENTS.md); poznati tip dobiva
    početne podatke o obradi. Vraća status podrške ili None.
    """
    mime = cisti_mime(mime)
    if not mime:
        return None
    poznat = POZNATI.get(mime)
    if poznat:
        exts, hr, en, kategorija, obradjivac, podrska = poznat
    else:
        exts = hr = en = obradjivac = None
        kategorija, podrska = "ostalo", "ceka-podrsku"
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO document_type (mime_type, extensions, name_hr, "
            "name_en, category, processor, support_status) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (mime_type) DO UPDATE SET "
            "last_seen_at = CURRENT_TIMESTAMP RETURNING id, support_status",
            (mime, exts, hr, en, kategorija, obradjivac, podrska))
        tip_id, podrska = cur.fetchone()
        cur.execute(
            "UPDATE page_resource SET detected_mime_type = %s, "
            "document_type_id = %s WHERE id = %s", (mime, tip_id, pr_id))
    conn.commit()
    return podrska


def oznaci_pokusaj(conn, pr_id, status, greska=None, status_code=None):
    """Zabilježi OCR pokušaj: red, tempo ploče i ponavljanje (ADR 0042).

    HTTP status greške zapisuje se na resurs (ADR 0088): status je
    nalaz pobiranja (mrežna trulež / pravo pristupa / greška
    poslužitelja), ne OCR greška.
    """
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE page_resource SET ocr_checked_at = CURRENT_TIMESTAMP, "
            "ocr_status = %s, ocr_error = %s, "
            "status_code = coalesce(%s, status_code) WHERE id = %s",
            (status, str(greska)[:500] if greska else None,
             status_code, pr_id))
    conn.commit()


def upisi(conn, pr_id, tekst, alat, broj_stranica):
    metoda = ('vision-ocr' if alat.startswith(('vision:', 'ocr:'))
              else 'ekstrakcija')
    tekst = anonimiziraj(tekst)
    digest = hashlib.sha256(tekst.encode()).hexdigest()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id FROM document_text WHERE page_resource_id = %s "
            "ORDER BY id LIMIT 1", (pr_id,))
        red = cur.fetchone()
        if red:
            cur.execute(
                "UPDATE document_text SET extracted_text = %s, tool = %s, "
                "tool_version = %s, extraction_method = %s, "
                "page_count = %s, char_count = %s, text_hash_sha256 = %s, "
                "anonymized = TRUE, status = 'done', error = NULL "
                "WHERE id = %s RETURNING id",
                (tekst, alat, alat.split(":", 1)[-1], metoda, broj_stranica,
                 len(tekst), digest, red[0]))
        else:
            cur.execute(
                "INSERT INTO document_text (page_resource_id, "
                "extracted_text, tool, tool_version, extraction_method, "
                "page_count, char_count, text_hash_sha256, anonymized, "
                "status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,TRUE,"
                "'done') RETURNING id",
                (pr_id, tekst, alat, alat.split(":", 1)[-1], metoda,
                 broj_stranica, len(tekst), digest))
        dt_id = cur.fetchone()[0]
        cur.execute("DELETE FROM text_chunk WHERE document_text_id = %s "
                    "AND embedding IS NULL", (dt_id,))
        cur.execute("SELECT coalesce(max(chunk_index), -1) FROM text_chunk "
                    "WHERE document_text_id = %s", (dt_id,))
        pocetak = cur.fetchone()[0] + 1
        broj = 0
        for i, chunk in enumerate(chunkovi(tekst)):
            cur.execute(
                "INSERT INTO text_chunk (document_text_id, chunk_index, "
                "chunk_text, char_count) VALUES (%s,%s,%s,%s) "
                "ON CONFLICT DO NOTHING",
                (dt_id, pocetak + i, chunk, len(chunk)))
            broj += cur.rowcount
    conn.commit()
    return dt_id, broj


def tvrdnja_za_dokument(conn, pr_id, url, dt_id):
    """Jedna tvrdnja stručnjaku (Velagić, sadržaj) s FK dokazom."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT 1 FROM claim_evidence WHERE document_text_id = %s "
            "AND evidence_text LIKE 'vision-ocr%%'", (dt_id,))
        if cur.fetchone():
            return False
        cur.execute("SELECT id FROM expert WHERE slug = 'velagic'")
        expert = cur.fetchone()
        cur.execute(
            "SELECT id, chunk_text FROM text_chunk "
            "WHERE document_text_id = %s ORDER BY chunk_index LIMIT 1",
            (dt_id,))
        chunk = cur.fetchone()
        if not expert or not chunk:
            return False
        naziv = url.rsplit("/", 1)[-1]
        cur.execute(
            "SELECT cd.crawling_id FROM page_resource pr "
            "JOIN crawling_domain cd ON cd.id = pr.crawling_domain_id "
            "WHERE pr.id = %s", (pr_id,))
        red = cur.fetchone()
        if not red:
            return False
        cur.execute(
            "INSERT INTO claim (expert_id, area, url, claim_text, "
            "evidence_text, source, crawling_id) VALUES (%s, "
            "'Sadržaj i nakladništvo', %s, %s, %s, 'vision-ocr', %s) "
            "RETURNING id",
            (expert[0], url,
             f"Dokument {naziv} sadržava tekst koji počinje: "
             f"„{chunk[1][:160]}…“",
             chunk[1][:500], red[0]))
        claim_id = cur.fetchone()[0]
        cur.execute(
            "INSERT INTO claim_evidence (claim_id, document_text_id, "
            "text_chunk_id, evidence_text) VALUES (%s,%s,%s,%s)",
            (claim_id, dt_id, chunk[0],
             "vision-ocr: tekst dobiven vision/OCR modelom"))
        # Faza tvrdnji pobiranja (ADR 0043): brisanje datoteka čeka je.
        cur.execute(
            "UPDATE crawling SET claims_generated_at = CURRENT_TIMESTAMP "
            "WHERE id = %s", (red[0],))
    conn.commit()
    return True


def obradi_jedan(red, data_dir, preuzmi_nedostajuce, bez_vision=False):
    """Obrada jednog resursa.

    Vraća (pr_id, url, tekst, alat, stranica, status, local_path,
    razlog, mime, http_status). MIME je stvarni tip iz sadržaja
    (ADR 0088), http_status status greške poslužitelja ako ga je bilo.
    """
    pr_id, url, local_path, _mime = red[:4]
    ext = ekstenzija(url, local_path or "")
    if local_path and os.path.exists(local_path):
        with open(local_path, "rb") as f:
            sadrzaj = f.read()
    elif preuzmi_nedostajuce:
        status_code = red[6] if len(red) > 6 else None
        if status_code and status_code >= 400:
            # Crawler je već zabilježio HTTP status greške; status
            # je nalaz i ide se dalje, bez ponovnog preuzimanja
            # (ADR 0088, prije samo 404/410).
            return (pr_id, url, None, "", 0, "nedostupno",
                    local_path,
                    f"HTTP {status_code} "
                    f"({razred_http_statusa(status_code)}, crawler)",
                    None, status_code)
        try:
            sadrzaj = preuzmi(url)
        except Exception as e:
            if trajno_nedostupno(e):
                kod = http_status_greske(e)
                razlog = (f"HTTP {kod} ({razred_http_statusa(kod)})"
                          if kod else str(e))
                return (pr_id, url, None, "", 0, "nedostupno",
                        local_path, razlog, None, kod)
            raise
        local_path = spremi_datoteku(sadrzaj, ext, data_dir)
    else:
        return pr_id, url, None, "", 0, "nema-datoteke", local_path
    # Stvarni MIME iz sadržaja: deklarirani tip i ekstenzija često
    # lažu (npr. PDF koji je zapravo HTML greška poslužitelja).
    mime = prepoznaj_mime(sadrzaj, _mime, ext)
    stvarna_ext = ekstenzija_za_mime(mime)
    if stvarna_ext and stvarna_ext != ext:
        ext = stvarna_ext
    # SVG je vektorski tekst, ne slika za OCR (ADR 0076).
    if ext == "svg" or (mime or "").startswith("image/svg"):
        tekst = svg_tekst(sadrzaj)
        if len(tekst) > MIN_ZNAKOVA:
            return (pr_id, url, tekst, "ekstrakcija:svg-tekst", 1,
                    "ok", local_path, None, mime, None)
        return (pr_id, url, None, "", 1, "bez-teksta", local_path,
                None, mime, None)
    # prvo klasična ekstrakcija (npr. dokument tek preuzet, a ima tekst)
    tekst, alat, _verzija, broj, status, _greska = izvuci_tekst(sadrzaj, ext)
    if status == "done" and tekst and len(tekst.strip()) > MIN_ZNAKOVA:
        return (pr_id, url, tekst, alat, broj or 1, "ok", local_path,
                None, mime, None)
    stranice, razlog = renderiraj(sadrzaj, ext)
    if not stranice:
        # Nepodržan format: upisan je u šifrarnik kao ceka-podrsku
        # i ne vrti se u krug; kad podrška dođe, vraća se u red
        # (ADR 0088). Ostalo je prolazno renderiranje.
        status = ("ceka-podrsku" if (razlog or "").startswith(
            "nepodržana ekstenzija") else "ne-moze-renderirati")
        return (pr_id, url, None, "", 0, status, local_path, razlog,
                mime, None)
    tekstovi, alati = ocr_sve_stranice(stranice, bez_vision)
    if not tekstovi:
        return (pr_id, url, None, "", len(stranice), "bez-teksta",
                local_path, None, mime, None)
    # alat dokumenta: najčešći alat među stranicama
    alat = max(set(alati), key=alati.count)
    return (pr_id, url, "\n\n".join(tekstovi), alat, len(stranice),
            "ok", local_path, None, mime, None)



def obradi_batch(args):
    """Jedan batch kandidata; vraća broj pokušanih resursa."""
    import psycopg
    data_dir = os.environ.get("PRAPROD_DATA_DIR", "/opt/praprod/podaci")
    statistika = {"kandidata": 0, "ocr": 0, "chunkova": 0, "tvrdnji": 0,
                  "bez_teksta": 0, "ne_moze_renderirati": 0,
                  "nema_datoteke": 0, "greska": 0}
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        redovi = kandidati(conn, args.limit, args.url_like, args.slike,
                           args.preuzmi_nedostajuce)
        try:
            return _obradi_redove(conn, redovi, args, data_dir, statistika)
        finally:
            with conn.cursor() as cur:
                for red in redovi:
                    kljuc = red[7] if len(red) > 7 and red[7] else \
                        7104000000000 + red[0]
                    cur.execute("SELECT pg_advisory_unlock(%s)",
                                (kljuc,))


def _obradi_redove(conn, redovi, args, data_dir, statistika):
    statistika["kandidata"] = len(redovi)
    print(f"kandidata: {len(redovi)}", flush=True)

    def zapisi_ok(red, tekst, alat, stranica, oznaka="ok"):
        pr_id, url = red[0], red[1]
        je_dokument = bool(red[4]) if len(red) > 4 else True
        dt_id, broj = upisi(conn, pr_id, tekst, alat, stranica)
        oznaci_pokusaj(conn, pr_id, "ok")
        statistika["ocr"] += 1
        statistika["chunkova"] += broj
        if args.tvrdnje and je_dokument:
            try:
                if tvrdnja_za_dokument(conn, pr_id, url, dt_id):
                    statistika["tvrdnji"] += 1
            except Exception as e:
                conn.rollback()
                print(f"{pr_id} tvrdnja-greska {e}", flush=True)
        print(f"{pr_id} {oznaka} {alat} stranica={stranica} "
              f"znakova={len(tekst)} chunkova={broj} {url[:80]}",
              flush=True)

    def zapisi_rezultat(red, rezultat):
        """Upis jednog rezultata; vraća (status, tekst, alat, stranica, razlog)."""
        pr_id, url = red[0], red[1]
        (pr_id, url, tekst, alat, stranica, status,
         local_path) = rezultat[:7]
        razlog = rezultat[7] if len(rezultat) > 7 else None
        mime = rezultat[8] if len(rezultat) > 8 else None
        http_status = rezultat[9] if len(rezultat) > 9 else None
        try:
            if mime:
                try:
                    zabiljezi_tip_dokumenta(conn, pr_id, mime)
                except Exception as e:
                    # Šifrarnik ne smije srušiti upis rezultata.
                    conn.rollback()
                    print(f"{pr_id} tip-dokumenta-greska {e}",
                          flush=True)
            if local_path:
                # Veličina i hash su metapodaci (ADR 0043);
                # ponovno preuzeta datoteka više nije obrisana.
                velicina = (os.path.getsize(local_path)
                            if os.path.isfile(local_path) else None)
                otisak = os.path.splitext(
                    os.path.basename(local_path))[0]
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE page_resource SET local_path = %s, "
                        "file_size_bytes = coalesce(%s, "
                        "file_size_bytes), content_length_bytes = "
                        "coalesce(%s, content_length_bytes), "
                        "content_hash_sha256 = coalesce(%s, "
                        "content_hash_sha256), "
                        "file_deleted_at = NULL WHERE id = %s",
                        (local_path, velicina, velicina,
                         otisak if len(otisak) == 64 else None,
                         pr_id))
                conn.commit()
            if status != "ok":
                statistika[status.replace("-", "_")] = \
                    statistika.get(status.replace("-", "_"), 0) + 1
                oznaci_pokusaj(conn, pr_id, status, razlog,
                               status_code=http_status)
                print(f"{pr_id} {status} {razlog or ''} "
                      f"{url[:100]}", flush=True)
                return status, "", alat, stranica, razlog
            zapisi_ok(red, tekst, alat, stranica)
            return status, tekst, alat, stranica, razlog
        except Exception as e:
            conn.rollback()
            statistika["greska"] += 1
            print(f"{pr_id} greska-upisa {e} {url[:100]}", flush=True)
            try:
                oznaci_pokusaj(conn, pr_id, "greska", e)
            except Exception:
                conn.rollback()
            return "greska", "", alat, stranica, str(e)

    def pokreni(red):
        je_dokument = bool(red[4]) if len(red) > 4 else True
        # Trajni worker: dokumenti puni lanac, slike samo
        # Tesseract da prazne slike ne troše GPU (ADR 0042).
        bez_vision = args.bez_vision or (
            getattr(args, "trajni", False) and not je_dokument)
        return obradi_jedan(red, data_dir, args.preuzmi_nedostajuce,
                            bez_vision)

    def obradi_paralelno(lista):
        """Obrada liste u poolu; vraća {pr_id: (status, tekst, ...)}."""
        rezultati = {}
        if not lista:
            return rezultati
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            poslovi = {pool.submit(pokreni, red): red for red in lista}
            # Upisuj čim posao završi: jedan veliki dokument ne smije
            # držati gotove rezultate i tempo ploče na nuli.
            for posao in as_completed(poslovi):
                red = poslovi[posao]
                pr_id, url = red[0], red[1]
                try:
                    rezultat = posao.result()
                except Exception as e:
                    status = ("nedostupno" if trajno_nedostupno(e)
                              else "greska")
                    statistika[status] = statistika.get(status, 0) + 1
                    print(f"{pr_id} {status} {e} {url[:100]}",
                          flush=True)
                    try:
                        oznaci_pokusaj(
                            conn, pr_id, status, e,
                            status_code=http_status_greske(e))
                    except Exception:
                        conn.rollback()
                    rezultati[pr_id] = (status, "", "", 0, str(e))
                    continue
                rezultati[pr_id] = zapisi_rezultat(red, rezultat)
        return rezultati

    # 1. Deduplikacija po hashu: gotov tekst istog sadržaja kopira se
    #    trenutno, bez OCR-a (ADR 0086).
    preostali = []
    for red in redovi:
        otisak = hash_resursa(red)
        kopija = postojeci_tekst(conn, otisak, red[0]) if otisak else None
        if kopija:
            tekst, alat, stranica = kopija
            try:
                zapisi_ok(red, tekst, alat or "ekstrakcija:dedup-hash",
                          stranica or 1, oznaka="dedup-hash")
                statistika["dedup"] = statistika.get("dedup", 0) + 1
                continue
            except Exception as e:
                conn.rollback()
                print(f"{red[0]} dedup-greska {e}", flush=True)
        preostali.append(red)

    # 2. Grupiranje: isti hash/URL obrađuje se jednom, sljedbenici
    #    kopiraju rezultat; preuzimanja s istog hosta najviše 2
    #    paralelno, ostali čekaju ishod (circuit breaker za mrtav
    #    host: 174 dokumenta istog hosta ne pokušava se svaki).
    vodje, sljedbenici = [], {}
    vidjeni_hash, vidjeni_url, host_broj, host_vodja = {}, {}, {}, {}
    for red in preostali:
        otisak, url = hash_resursa(red), red[1]
        if otisak and otisak in vidjeni_hash:
            sljedbenici.setdefault(vidjeni_hash[otisak], []).append(
                (red, "kopija"))
            continue
        if url in vidjeni_url:
            sljedbenici.setdefault(vidjeni_url[url], []).append(
                (red, "kopija"))
            continue
        treba_preuzeti = not (len(red) > 2 and red[2]
                              and os.path.exists(red[2]))
        host = urllib.parse.urlparse(url).netloc.lower()
        if (treba_preuzeti and args.preuzmi_nedostajuce
                and host_broj.get(host, 0) >= 2):
            sljedbenici.setdefault(host_vodja[host], []).append(
                (red, "host"))
            continue
        vodje.append(red)
        if otisak:
            vidjeni_hash[otisak] = red[0]
        vidjeni_url[url] = red[0]
        if treba_preuzeti:
            host_broj[host] = host_broj.get(host, 0) + 1
            host_vodja.setdefault(host, red[0])

    rezultati = obradi_paralelno(vodje)

    # 3. Sljedbenici: kopije preuzimaju rezultat vođe; host
    #    sljedbenici mrtvog hosta označavaju se nedostupno bez
    #    pokušaja, ostali se obrađuju u drugom prolazu.
    drugi_prolaz = []
    for vodja_id, lista in sljedbenici.items():
        status, tekst, alat, stranica, razlog = rezultati.get(
            vodja_id, ("greska", "", "", 0, "vođa bez rezultata"))
        for red, vrsta in lista:
            if vrsta == "host" and status != "nedostupno":
                drugi_prolaz.append(red)
                continue
            try:
                if status == "ok":
                    zapisi_ok(red, tekst, alat, stranica,
                              oznaka="dedup-batch")
                    statistika["dedup"] = statistika.get("dedup", 0) + 1
                else:
                    statistika[status.replace("-", "_")] = \
                        statistika.get(status.replace("-", "_"), 0) + 1
                    oznaci_pokusaj(conn, red[0], status, razlog)
                    print(f"{red[0]} {status} (sljedbenik) "
                          f"{red[1][:100]}", flush=True)
            except Exception as e:
                conn.rollback()
                statistika["greska"] += 1
                print(f"{red[0]} greska-sljedbenik {e}", flush=True)
    obradi_paralelno(drugi_prolaz)

    print(json.dumps(statistika, ensure_ascii=False), flush=True)
    return statistika["kandidata"]


def run_trajan(args, max_ciklusa=None, spavaj=time.sleep, obradi=None):
    """Trajni worker (ADR 0042): pun batch odmah nastavlja, inače spava."""
    obradi = obradi or (lambda: obradi_batch(args))
    ukupno = ciklusi = 0
    while max_ciklusa is None or ciklusi < max_ciklusa:
        ciklusi += 1
        try:
            obradjeno = obradi() or 0
        except Exception as greska:
            # Worker ne pada: greška ciklusa ne smije u restart krug.
            print(f"OCR ciklus pao: {greska}", flush=True)
            obradjeno = 0
        ukupno += obradjeno
        if args.limit and obradjeno >= args.limit:
            continue
        if max_ciklusa is None or ciklusi < max_ciklusa:
            spavaj(args.poll_seconds)
    return ukupno


def main(argv=None):
    p = argparse.ArgumentParser(description="Vision/OCR dokumenata bez teksta")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--url-like", default=None)
    p.add_argument("--slike", action="store_true",
                   help="uključi i samostalne slike")
    p.add_argument("--preuzmi-nedostajuce", action="store_true",
                   help="preuzmi dokumente bez local_path")
    p.add_argument("--tvrdnje", action="store_true",
                   help="stvori tvrdnju stručnjaku po dokumentu")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--bez-vision", action="store_true",
                   help="samo Tesseract (npr. slike, da prazne ne troše GPU)")
    p.add_argument("--trajni", action="store_true",
                   help="trajni worker: čeka resurse pobiranja (ADR 0042)")
    p.add_argument("--poll-seconds", type=int, default=30,
                   help="razmak provjere praznog reda (trajni worker)")
    args = p.parse_args(argv)
    if args.trajni:
        args.limit = args.limit or 12
        run_trajan(args)
        return 0
    obradi_batch(args)
    return 0

if __name__ == "__main__":
    sys.exit(main())
