"""Tipovi dokumenata: prepoznavanje MIME tipa iz sadržaja (ADR 0088).

Deklarirani MIME (Content-Type zaglavlje) često je kriv, pa se stvarni
tip prepoznaje iz magic bajtova datoteke. Šifrarnik `document_type` u
bazi vodi koji se tip čime obrađuje i ima li podršku; ovaj modul je
izvor početnih (seed) podataka i prepoznavanja. Novi format na koji
sustav naiđe upisuje se u šifrarnik kao "ceka-podrsku" dok mu se ne
doda podrška (pravilo u AGENTS.md).
"""
import io
import zipfile

# mime -> (ekstenzije, naziv_hr, naziv_en, kategorija, obradjivac,
#          status_podrske)
# obradjivac: čime se tip obrađuje u sustavu.
# status_podrske: podrzan / djelomicno / ceka-podrsku / nepodrzan
POZNATI = {
    "application/pdf": ("pdf", "PDF dokument", "PDF document", "dokument",
                        "pypdf tekst; PyMuPDF render + Tesseract/vision OCR",
                        "podrzan"),
    "application/msword": ("doc", "Word dokument (stari)", "Word document (legacy)",
                           "dokument", "LibreOffice u PDF + OCR", "podrzan"),
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        ("docx", "Word dokument", "Word document", "dokument",
         "zip-XML tekst; LibreOffice u PDF + OCR", "podrzan"),
    "application/vnd.ms-excel": ("xls", "Excel tablica (stara)",
                                 "Excel spreadsheet (legacy)", "dokument",
                                 "LibreOffice u PDF + OCR", "podrzan"),
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":
        ("xlsx", "Excel tablica", "Excel spreadsheet", "dokument",
         "zip-XML tekst; LibreOffice u PDF + OCR", "podrzan"),
    "application/vnd.ms-powerpoint": ("ppt", "PowerPoint prezentacija (stara)",
                                      "PowerPoint presentation (legacy)",
                                      "dokument", "LibreOffice u PDF + OCR",
                                      "podrzan"),
    "application/vnd.openxmlformats-officedocument.presentationml.presentation":
        ("pptx", "PowerPoint prezentacija", "PowerPoint presentation",
         "dokument", "zip-XML tekst; LibreOffice u PDF + OCR", "podrzan"),
    "application/vnd.oasis.opendocument.text":
        ("odt", "OpenDocument tekst", "OpenDocument text", "dokument",
         "zip-XML tekst; LibreOffice u PDF + OCR", "podrzan"),
    "application/vnd.oasis.opendocument.spreadsheet":
        ("ods", "OpenDocument tablica", "OpenDocument spreadsheet",
         "dokument", "zip-XML tekst; LibreOffice u PDF + OCR", "podrzan"),
    "application/vnd.oasis.opendocument.presentation":
        ("odp", "OpenDocument prezentacija", "OpenDocument presentation",
         "dokument", "zip-XML tekst; LibreOffice u PDF + OCR", "podrzan"),
    "application/epub+zip": ("epub", "EPUB knjiga", "EPUB book", "dokument",
                             "zip-XML tekst", "podrzan"),
    "application/rtf": ("rtf", "RTF dokument", "RTF document", "dokument",
                        "stdlib RTF tekst; LibreOffice u PDF + OCR",
                        "podrzan"),
    "text/plain": ("txt", "Običan tekst", "Plain text", "dokument",
                   "izravno čitanje teksta", "podrzan"),
    "text/csv": ("csv", "CSV tablica", "CSV table", "dokument",
                 "izravno čitanje teksta", "podrzan"),
    "text/html": ("html htm", "HTML stranica", "HTML page", "dokument",
                  "HTML ekstrakcija teksta", "podrzan"),
    "application/xml": ("xml", "XML dokument", "XML document", "dokument",
                        "izravno čitanje teksta", "djelomicno"),
    "text/xml": ("xml", "XML dokument", "XML document", "dokument",
                 "izravno čitanje teksta", "djelomicno"),
    "image/jpeg": ("jpg jpeg", "JPEG slika", "JPEG image", "slika",
                   "Tesseract OCR", "podrzan"),
    "image/png": ("png", "PNG slika", "PNG image", "slika",
                  "Tesseract OCR", "podrzan"),
    "image/gif": ("gif", "GIF slika", "GIF image", "slika",
                  "Tesseract OCR", "podrzan"),
    "image/webp": ("webp", "WebP slika", "WebP image", "slika",
                   "Tesseract OCR", "podrzan"),
    "image/bmp": ("bmp", "BMP slika", "BMP image", "slika",
                  "Tesseract OCR", "podrzan"),
    "image/tiff": ("tif tiff", "TIFF slika", "TIFF image", "slika",
                   "Tesseract OCR", "podrzan"),
    "image/x-icon": ("ico", "Ikona", "Icon", "slika",
                     "Tesseract OCR", "podrzan"),
    "image/svg+xml": ("svg", "SVG slika", "SVG image", "slika",
                      "tekst iz <text> elemenata, bez OCR-a", "podrzan"),
    "application/zip": ("zip", "ZIP arhiva", "ZIP archive", "arhiva",
                        "raspakiravanje arhive", "ceka-podrsku"),
    "application/x-rar-compressed": ("rar", "RAR arhiva", "RAR archive",
                                     "arhiva", "raspakiravanje arhive",
                                     "ceka-podrsku"),
    "application/x-7z-compressed": ("7z", "7z arhiva", "7z archive",
                                    "arhiva", "raspakiravanje arhive",
                                    "ceka-podrsku"),
    "application/gzip": ("gz", "gzip arhiva", "gzip archive", "arhiva",
                         "raspakiravanje arhive", "ceka-podrsku"),
    "text/css": ("css", "CSS stil", "CSS stylesheet", "ostalo",
                 "resurs stranice, ne dokument", "djelomicno"),
    "text/javascript": ("js", "JavaScript", "JavaScript", "ostalo",
                        "resurs stranice, ne dokument", "djelomicno"),
    "application/javascript": ("js", "JavaScript", "JavaScript",
                               "ostalo", "resurs stranice, ne dokument",
                               "djelomicno"),
    "application/x-javascript": ("js", "JavaScript", "JavaScript",
                                 "ostalo",
                                 "resurs stranice, ne dokument",
                                 "djelomicno"),
    "application/json": ("json", "JSON podaci", "JSON data", "ostalo",
                         "izravno čitanje teksta", "djelomicno"),
    "application/manifest+json": ("webmanifest", "Web manifest",
                                  "Web manifest", "ostalo",
                                  "resurs stranice, ne dokument",
                                  "djelomicno"),
    "application/rss+xml": ("rss", "RSS kanal", "RSS feed", "dokument",
                            "izravno čitanje teksta", "djelomicno"),
    "font/woff2": ("woff2", "WOFF2 font", "WOFF2 font", "ostalo",
                   "font, ne obrađuje se", "nepodrzan"),
    "font/woff": ("woff", "WOFF font", "WOFF font", "ostalo",
                  "font, ne obrađuje se", "nepodrzan"),
    "font/ttf": ("ttf", "TrueType font", "TrueType font", "ostalo",
                 "font, ne obrađuje se", "nepodrzan"),
    "application/font-woff": ("woff", "WOFF font", "WOFF font",
                              "ostalo", "font, ne obrađuje se",
                              "nepodrzan"),
    "application/font-woff2": ("woff2", "WOFF2 font", "WOFF2 font",
                               "ostalo", "font, ne obrađuje se",
                               "nepodrzan"),
    "x-font/woff": ("woff", "WOFF font", "WOFF font", "ostalo",
                    "font, ne obrađuje se", "nepodrzan"),
    "image/avif": ("avif", "AVIF slika", "AVIF image", "slika",
                   "Tesseract OCR (ovisno o PIL podršci)", "djelomicno"),
    "image/jpg": ("jpg", "JPEG slika", "JPEG image", "slika",
                  "Tesseract OCR", "podrzan"),
    "image/vnd.microsoft.icon": ("ico", "Ikona", "Icon", "slika",
                                 "Tesseract OCR", "podrzan"),
    "video/mp4": ("mp4", "MP4 video", "MP4 video", "ostalo",
                  "transkripcija govora (buduća podrška)",
                  "ceka-podrsku"),
    "video/webm": ("webm", "WebM video", "WebM video", "ostalo",
                   "transkripcija govora (buduća podrška)",
                   "ceka-podrsku"),
    "video/ogg": ("ogv", "Ogg video", "Ogg video", "ostalo",
                  "transkripcija govora (buduća podrška)",
                  "ceka-podrsku"),
    "video/x-msvideo": ("avi", "AVI video", "AVI video", "ostalo",
                        "transkripcija govora (buduća podrška)",
                        "ceka-podrsku"),
    "video/quicktime": ("mov", "QuickTime video", "QuickTime video",
                        "ostalo",
                        "transkripcija govora (buduća podrška)",
                        "ceka-podrsku"),
    "video/x-matroska": ("mkv", "Matroska video", "Matroska video",
                         "ostalo",
                         "transkripcija govora (buduća podrška)",
                         "ceka-podrsku"),
    "audio/mpeg": ("mp3", "MP3 zvuk", "MP3 audio", "ostalo",
                   "transkripcija govora (buduća podrška)",
                   "ceka-podrsku"),
    "application/rar": ("rar", "RAR arhiva", "RAR archive", "arhiva",
                        "raspakiravanje arhive", "ceka-podrsku"),
    "application/vnd.rar": ("rar", "RAR arhiva", "RAR archive",
                            "arhiva", "raspakiravanje arhive",
                            "ceka-podrsku"),
    "application/x-shockwave-flash": ("swf", "Flash (zastarjelo)",
                                      "Flash (obsolete)", "ostalo",
                                      "zastarjela tehnologija, bez "
                                      "čitača", "nepodrzan"),
    "application/octet-stream": ("bin", "Nepoznata binarna datoteka",
                                 "Unknown binary file", "ostalo",
                                 "nepoznato", "ceka-podrsku"),
}

# Ekstenzija -> MIME, za OLE (doc/xls/ppt dijele magic) i pričuvu.
EKSTENZIJA_MIME = {}
for _mime, (_exts, *_ostalo) in POZNATI.items():
    for _ext in _exts.split():
        EKSTENZIJA_MIME.setdefault(_ext, _mime)

_OLE = bytes.fromhex("d0cf11e0a1b11ae1")
_ZIP_OOXML = (
    ("word/", "application/vnd.openxmlformats-officedocument."
              "wordprocessingml.document"),
    ("xl/", "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"),
    ("ppt/", "application/vnd.openxmlformats-officedocument."
             "presentationml.presentation"),
)


def cisti_mime(mime):
    """Deklarirani MIME bez parametara (charset i sl.), mala slova."""
    cist = (mime or "").split(";")[0].strip().lower()
    return cist or None


def _iz_zipa(sadrzaj):
    try:
        with zipfile.ZipFile(io.BytesIO(sadrzaj)) as z:
            imena = z.namelist()
            if "mimetype" in imena:
                tip = z.read("mimetype").decode("utf-8", "replace").strip()
                if tip:
                    return tip.lower()
            for prefiks, mime in _ZIP_OOXML:
                if any(n.startswith(prefiks) for n in imena):
                    return mime
            if any(n.lower().endswith((".xhtml", ".opf")) for n in imena):
                return "application/epub+zip"
    except Exception:
        pass
    return "application/zip"


def prepoznaj_mime(sadrzaj, deklarirani=None, ext=""):
    """Stvarni MIME iz sadržaja; deklarirani/ekstenzija samo pričuva.

    Vraća None kad se tip ne može prepoznati (ne nagađa se).
    """
    s = sadrzaj or b""
    ext = (ext or "").lower().lstrip(".")
    if s.startswith(b"%PDF-"):
        return "application/pdf"
    if s.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if s.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if s.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if s[:4] == b"RIFF" and s[8:12] == b"WEBP":
        return "image/webp"
    if s.startswith(b"BM"):
        return "image/bmp"
    if s.startswith((b"II*\x00", b"MM\x00*")):
        return "image/tiff"
    if s.startswith(b"\x00\x00\x01\x00"):
        return "image/x-icon"
    if s.startswith(b"PK\x03\x04"):
        return _iz_zipa(s)
    if s.startswith(_OLE):
        # doc/xls/ppt dijele OLE magic; ekstenzija/deklarirani odlučuje.
        return EKSTENZIJA_MIME.get(ext) or cisti_mime(deklarirani) \
            or "application/msword"
    if s.startswith(b"{\\rtf"):
        return "application/rtf"
    if s.startswith(b"Rar!"):
        return "application/x-rar-compressed"
    if s.startswith(b"7z\xbc\xaf\x27\x1c"):
        return "application/x-7z-compressed"
    if s.startswith(b"\x1f\x8b"):
        return "application/gzip"
    pocetak = s[:2048].decode("utf-8", "replace").lstrip().lower()
    if pocetak.startswith(("<svg", "<?xml")) and "<svg" in pocetak:
        return "image/svg+xml"
    if pocetak.startswith(("<!doctype html", "<html")):
        return "text/html"
    if pocetak.startswith("<?xml"):
        return "application/xml"
    return cisti_mime(deklarirani) or EKSTENZIJA_MIME.get(ext)


def ekstenzija_za_mime(mime):
    podaci = POZNATI.get(cisti_mime(mime) or "")
    return podaci[0].split()[0] if podaci else ""
