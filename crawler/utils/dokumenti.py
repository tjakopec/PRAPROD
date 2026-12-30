"""Izvlačenje teksta iz dokumenata i dijeljenje teksta u chunkove.

PDF: pypdf ako je instaliran. DOCX/XLSX/PPTX/ODT/ODS/ODP/EPUB: zip + XML
standardnom bibliotekom. TXT/CSV: dekodiranje. Ostalo: unsupported.
"""
import io
import logging
import re
import zipfile
import xml.etree.ElementTree as ET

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
            return ("\n".join(stranice).strip(), "pypdf",
                    getattr(pypdf, "__version__", ""), len(stranice), "done", None)
        if ext in _ZIP_XML:
            tekst, broj = _iz_zipa(sadrzaj, ext)
            return tekst, "stdlib-zip-xml", "1.0", broj, "done", None
        if ext in ("txt", "csv"):
            return (sadrzaj.decode("utf-8", "replace").strip(),
                    "stdlib-tekst", "1.0", None, "done", None)
        if ext == "rtf":
            sirovi = sadrzaj.decode("latin-1", "ignore")
            tekst = re.sub(r"\\[a-z]+-?\d* ?|[{}]", " ", sirovi)
            return (re.sub(r"\s+", " ", tekst.replace("\x00", "")).strip(),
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
