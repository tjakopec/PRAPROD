"""Obrada resursa i dokumenata stranice.

- Datoteke uvijek idu na disk (content-addressed po SHA-256).
- Dokumenti se preuzimaju bez obzira na razinu pobiranja i domenu.
- Deduplikacija unutar vala: isti URL resursa u istom valu preuzima se
  samo jednom; za svaku stranicu na kojoj se pojavljuje upisuje se red
  (pojavljivanje), ali bez ponovnog dohvata.
- Iz dokumenata se izvlači anonimizirani tekst u document_text i
  dijeli u text_chunk (embedding se puni u sljedećem koraku).
"""
import json
import mimetypes

from utils.anonimizator import anonimiziraj
from utils.dokumenti import chunkovi, izvuci_tekst
from utils.dohvat import dohvati, sha256, spremi_content_addressed
from utils.http_tools import parse_http_date
from utils.url_tools import ekstenzija, je_dokument

_MIME_EXT = {
    "application/pdf": "pdf", "text/css": "css",
    "application/javascript": "js", "text/javascript": "js",
    "image/png": "png", "image/jpeg": "jpg", "image/gif": "gif",
    "image/svg+xml": "svg", "image/webp": "webp", "image/x-icon": "ico",
    "font/woff2": "woff2", "font/woff": "woff",
    "application/msword": "doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.ms-excel": "xls",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.ms-powerpoint": "ppt",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
}


def _vrsta_resursa(oznaka, url):
    if je_dokument(url):
        return "document"
    return {"img": "image", "script": "script", "link": "stylesheet",
            "source": "media", "video": "media", "audio": "media"}.get(
                oznaka, "other")


def _ekstenzija(url, mime):
    ext = ekstenzija(url)
    if ext and len(ext) <= 8:
        return ext
    cisti = (mime or "").split(";")[0].strip().lower()
    if cisti in _MIME_EXT:
        return _MIME_EXT[cisti]
    pogodak = mimetypes.guess_extension(cisti) if cisti else None
    return pogodak.lstrip(".") if pogodak else "bin"


def _upisi_chunkove(cur, tekst, page_id=None, document_text_id=None):
    dijelovi = chunkovi(tekst)
    for i, dio in enumerate(dijelovi):
        cur.execute(
            "INSERT INTO text_chunk (page_id, document_text_id, chunk_index, "
            "chunk_text, char_count) VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT DO NOTHING",
            (page_id, document_text_id, i, dio, len(dio)))
    return len(dijelovi)


def _obradi_dokument(cur, resource_id, sadrzaj, ext, statistika):
    tekst, alat, verzija, stranice, status, greska = izvuci_tekst(sadrzaj, ext)
    anon = anonimiziraj(tekst) if tekst else None
    cur.execute(
        "INSERT INTO document_text (page_resource_id, extracted_text, tool, "
        "tool_version, page_count, char_count, text_hash_sha256, anonymized, "
        "status, error) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (page_resource_id, tool, tool_version) DO NOTHING "
        "RETURNING id",
        (resource_id, anon, alat, verzija, stranice,
         len(anon) if anon else 0,
         sha256(anon.encode("utf-8")) if anon else None,
         bool(anon), status, greska))
    red = cur.fetchone()
    if red and anon:
        statistika["chunkovi"] += _upisi_chunkove(
            cur, anon, document_text_id=red[0])
    if status == "done":
        statistika["dokumenti_tekst"] += 1


def process_and_save_resource(conn, cur, crawling_domain_id, page_id,
                              resource_url, oznaka, etika, settings,
                              user_agent, statistika):
    """Preuzima (ili deduplicira) resurs i upisuje pojavljivanje na stranici."""
    dokument = je_dokument(resource_url)
    vrsta = _vrsta_resursa(oznaka, resource_url)

    # Deduplikacija unutar vala: već preuzet isti URL u ovom valu?
    cur.execute(
        "SELECT id, resource_type, file_type, file_size_bytes, mime_type, "
        "content_hash_sha256, local_path, status_code, response_headers_jsonb, "
        "content_modified_at, is_document FROM page_resource "
        "WHERE crawling_domain_id = %s AND resource_url = %s "
        "AND local_path IS NOT NULL ORDER BY id LIMIT 1",
        (crawling_domain_id, resource_url))
    postojeci = cur.fetchone()
    if postojeci:
        cur.execute(
            "INSERT INTO page_resource (page_id, crawling_domain_id, resource_url, "
            "resource_type, file_type, file_size_bytes, mime_type, "
            "content_length_bytes, content_hash_sha256, local_path, status_code, "
            "response_headers_jsonb, content_modified_at, is_document, downloaded_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, CURRENT_TIMESTAMP) "
            "ON CONFLICT (page_id, resource_url) DO NOTHING",
            (page_id, crawling_domain_id, resource_url, postojeci[1],
             postojeci[2], postojeci[3], postojeci[4], postojeci[3],
             postojeci[5], postojeci[6], postojeci[7],
             json.dumps(postojeci[8]) if isinstance(postojeci[8], dict)
             else postojeci[8],
             postojeci[9], postojeci[10]))
        statistika["resursi_dedup"] += 1
        return

    if not etika.smije_pobirati(resource_url):
        cur.execute(
            "INSERT INTO page_resource (page_id, crawling_domain_id, resource_url, "
            "resource_type, file_type, is_document, remarks) "
            "VALUES (%s,%s,%s,%s,%s,%s,'Blocked by robots.txt') "
            "ON CONFLICT (page_id, resource_url) DO NOTHING",
            (page_id, crawling_domain_id, resource_url, vrsta,
             ekstenzija(resource_url) or None, dokument))
        statistika["robots_blokirano"] += 1
        return

    etika.cekaj_red(resource_url)
    try:
        odg = dohvati(resource_url, user_agent, settings.timeout_s,
                      settings.max_file_bytes)
    except Exception as e:
        cur.execute(
            "INSERT INTO page_resource (page_id, crawling_domain_id, resource_url, "
            "resource_type, file_type, is_document, status_code, remarks) "
            "VALUES (%s,%s,%s,%s,%s,%s,999,%s) "
            "ON CONFLICT (page_id, resource_url) DO NOTHING",
            (page_id, crawling_domain_id, resource_url, vrsta,
             ekstenzija(resource_url) or None, dokument,
             f"Failed: {str(e)[:200]}"))
        statistika["greske"] += 1
        return

    mime = odg.content_type
    ext = _ekstenzija(odg.final_url or resource_url, mime)
    if not dokument and je_dokument("x." + ext):
        dokument = True
        vrsta = "document"
    putanja = otisak = None
    novo = False
    napomena = None
    if odg.prevelik:
        napomena = f"Skipped: Exceeds {settings.max_file_bytes} bytes"
    elif odg.status == 200 and odg.sadrzaj:
        putanja, otisak, novo = spremi_content_addressed(
            settings.data_dir, "resursi", odg.sadrzaj, ext)
        if novo:
            statistika["disk_novi_bajtovi"] += len(odg.sadrzaj)

    cur.execute(
        "INSERT INTO page_resource (page_id, crawling_domain_id, resource_url, "
        "resource_type, file_type, file_size_bytes, mime_type, "
        "content_length_bytes, content_hash_sha256, local_path, status_code, "
        "response_headers_jsonb, content_modified_at, is_document, remarks, "
        "downloaded_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, "
        "CURRENT_TIMESTAMP) ON CONFLICT (page_id, resource_url) DO NOTHING "
        "RETURNING id",
        (page_id, crawling_domain_id, resource_url, vrsta, ext,
         len(odg.sadrzaj) if not odg.prevelik else None, mime,
         len(odg.sadrzaj) if not odg.prevelik else None, otisak, putanja,
         odg.status, json.dumps(odg.headers), parse_http_date(odg.headers),
         dokument, napomena))
    red = cur.fetchone()
    statistika["resursi"] += 1
    if dokument:
        statistika["dokumenti"] += 1
        if red and odg.status == 200 and odg.sadrzaj and not odg.prevelik:
            _obradi_dokument(cur, red[0], odg.sadrzaj, ext, statistika)
