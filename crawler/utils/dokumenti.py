"""Izvlačenje teksta iz dokumenata i dijeljenje teksta u chunkove.

PDF: pypdf ako je instaliran. DOCX/XLSX/PPTX/ODT/ODS/ODP/EPUB: zip + XML
standardnom bibliotekom. TXT/CSV: dekodiranje. Ostalo: unsupported.
"""
import io
import logging
import re
import zipfile
import xml.etree.ElementTree as ET

# Stari hrvatski PDF-ovi: bajtovi ISO-8859-2 pročitani kao MacRoman
# (č->Ë, ć->Ê, š->π, ž->æ, đ->, Č->», Ć->∆, Š->©, Ž->Æ, Đ->–).
_JAKI = {"Ë": "č", "Ê": "ć", "π": "š", "": "đ", "∆": "Ć"}
# Dvosmisleni (mogu biti pravi znakovi u drugim jezicima): samo uz jake
# oznake u istom tekstu i samo uz slovo.
_SLABI = {"Æ": "Ž", "æ": "ž", "©": "Š", "»": "Č"}


def popravi_mojibake(tekst):
    """Vraća (tekst, broj_popravaka). Ne dira tekst bez jasnih oznaka."""
    if not tekst:
        return tekst, 0
    jaki = sum(tekst.count(z) for z in _JAKI)
    slabi = sum(tekst.count(z) for z in _SLABI)
    if jaki < 2 and not (jaki >= 1 and slabi >= 2):
        return tekst, 0
    rez, broj = [], 0
    for i, znak in enumerate(tekst):
        if znak in _JAKI:
            rez.append(_JAKI[znak]); broj += 1
        elif znak == "–" and i > 0 and tekst[i-1].isupper() and \
                i + 1 < len(tekst) and tekst[i + 1].isupper():
            rez.append("Đ"); broj += 1
        elif znak in _SLABI and (
                (i > 0 and tekst[i - 1].isalpha()) or
                (i + 1 < len(tekst) and tekst[i + 1].isalpha())):
            rez.append(_SLABI[znak]); broj += 1
        else:
            rez.append(znak)
    return "".join(rez), broj


def dekodiraj_tekst(sadrzaj: bytes) -> str:
    """UTF-8, inače windows-1250 / ISO-8859-2 po karakterističnim bajtovima."""
    try:
        return sadrzaj.decode("utf-8")
    except UnicodeDecodeError:
        pass
    cp = sum(sadrzaj.count(bytes([b])) for b in (0x8A, 0x8E, 0x9A, 0x9E))
    iso = sum(sadrzaj.count(bytes([b])) for b in (0xA9, 0xAE, 0xB9, 0xBE))
    return sadrzaj.decode("windows-1250" if cp >= iso else "iso8859-2",
                           "replace")


_ZIP_XML = {
    "docx": ["word/document.xml"],
    "xlsx": [],  # posebna obrada: sharedStrings + listovi
    "pptx": [],  # posebna obrada: ppt/slides/slide*.xml
    "odt": ["content.xml"], "ods": ["content.xml"], "odp": ["content.xml"],
    "epub": [],  # posebna obrada: *.xhtml/*.html u zipu
}


def _xml_tekst(podaci: bytes) -> str:
    try:
        korijen = ET.fromstring(podaci)
    except ET.ParseError:
        return ""
    dijelovi = [t.strip() for t in korijen.itertext() if t and t.strip()]
    return " ".join(dijelovi)


def _iz_zipa(sadrzaj: bytes, ext: str):
    with zipfile.ZipFile(io.BytesIO(sadrzaj)) as z:
        imena = z.namelist()
        if ext == "xlsx":
            mete = [n for n in imena if n == "xl/sharedStrings.xml" or
                    re.match(r"xl/worksheets/sheet\d+\.xml$", n)]
        elif ext == "pptx":
            mete = sorted(n for n in imena
                          if re.match(r"ppt/slides/slide\d+\.xml$", n))
        elif ext == "epub":
            mete = [n for n in imena if n.lower().endswith((".xhtml", ".html", ".htm"))]
        else:
            mete = [n for n in _ZIP_XML.get(ext, []) if n in imena]
        tekst = "\n".join(_xml_tekst(z.read(n)) for n in mete)
        return tekst.strip(), (len(mete) or None)


def izvuci_tekst(sadrzaj: bytes, ext: str):
    """Vraća (tekst, alat, verzija, broj_stranica, status, greska)."""
    ext = (ext or "").lower().lstrip(".")
    try:
        if ext == "pdf":
            try:
                import pypdf
            except ImportError:
                return None, "pypdf", "", None, "unsupported", "pypdf nije instaliran"
            # pypdf upozorenja o fontovima (fontTools) ne pune log pobiranja
            logging.getLogger("pypdf").setLevel(logging.ERROR)
            citac = pypdf.PdfReader(io.BytesIO(sadrzaj))
            stranice = [(s.extract_text() or "") for s in citac.pages]
            return (popravi_mojibake("\n".join(stranice).strip())[0], "pypdf",
                    getattr(pypdf, "__version__", ""), len(stranice), "done", None)
        if ext in _ZIP_XML:
            tekst, broj = _iz_zipa(sadrzaj, ext)
            return popravi_mojibake(tekst)[0], "stdlib-zip-xml", "1.0", broj, "done", None
        if ext in ("txt", "csv"):
            return (popravi_mojibake(dekodiraj_tekst(sadrzaj).strip())[0],
                    "stdlib-tekst", "1.0", None, "done", None)
        if ext == "rtf":
            sirovi = sadrzaj.decode("latin-1", "ignore")
            tekst = re.sub(r"\\[a-z]+-?\d* ?|[{}]", " ", sirovi)
            return (popravi_mojibake(re.sub(r"\s+", " ", tekst.replace("\x00", "")).strip())[0],
                    "stdlib-rtf", "1.0", None, "done", None)
        return None, "nepoznato", "", None, "unsupported", f"ekstenzija {ext}"
    except Exception as e:  # oštećen dokument ne smije srušiti pobiranje
        return None, f"ekstrakcija-{ext}", "", None, "failed", str(e)[:500]


def chunkovi(tekst: str, velicina: int = 1500, preklapanje: int = 200):
    """Dijeli tekst na chunkove po granicama rečenica/odlomaka gdje je moguće."""
    tekst = re.sub(r"\s+", " ", tekst or "").strip()
    if len(tekst) < 200:
        return [tekst] if tekst else []
    rez, pocetak = [], 0
    while pocetak < len(tekst):
        kraj = min(pocetak + velicina, len(tekst))
        if kraj < len(tekst):
            granica = max(tekst.rfind(". ", pocetak, kraj),
                          tekst.rfind(" ", pocetak, kraj))
            if granica > pocetak + velicina // 2:
                kraj = granica + 1
        rez.append(tekst[pocetak:kraj].strip())
        if kraj >= len(tekst):
            break
        pocetak = max(kraj - preklapanje, pocetak + 1)
    return [c for c in rez if c]
