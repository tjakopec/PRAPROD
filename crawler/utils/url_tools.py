"""Normalizacija URL-ova i klasifikacija poveznica/dokumenata."""
import os
from urllib.parse import urlparse, urlunparse

# Ekstenzije dokumenata: preuzimaju se uvijek, bez obzira na razinu pobiranja
# (odluka vlasnika) i bez obzira na to jesu li na istoj domeni.
DOKUMENT_EKSTENZIJE = {
    "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx",
    "odt", "ods", "odp", "rtf", "txt", "csv", "epub",
}
# Ostale datoteke na koje <a> može pokazivati: također se preuzimaju kao resurs.
DATOTEKA_EKSTENZIJE = DOKUMENT_EKSTENZIJE | {
    "zip", "rar", "7z", "tar", "gz",
    "jpg", "jpeg", "png", "gif", "svg", "webp", "ico",
    "mp3", "mp4", "wav", "ogg", "webm", "avi", "mov",
    "css", "js", "json", "xml",
}


def ekstenzija(url: str) -> str:
    putanja = urlparse(url).path
    _, ext = os.path.splitext(putanja)
    return ext.lstrip(".").lower()


def je_dokument(url: str) -> bool:
    return ekstenzija(url) in DOKUMENT_EKSTENZIJE


def je_datoteka(url: str) -> bool:
    return ekstenzija(url) in DATOTEKA_EKSTENZIJE


def normalize_url(url: str) -> str:
    url = url.strip().split("#")[0]
    p = urlparse(url)
    scheme = (p.scheme or "https").lower()
    host = (p.hostname or "").lower()
    port = p.port
    netloc = host
    if port and not ((scheme == "https" and port == 443) or
                     (scheme == "http" and port == 80)):
        netloc = f"{host}:{port}"
    path = p.path or "/"
    if len(path) > 1:
        path = path.rstrip("/") or "/"
    return urlunparse((scheme, netloc, path, "", p.query, ""))


def _cisti(host: str) -> str:
    host = (host or "").lower().strip()
    return host[4:] if host.startswith("www.") else host


def is_internal_link(link_domain, base_domain, root_domain, aliasi=()):
    """Interno: isti host kao početna stranica, (pod)domena korijenske
    domene ili alias domene i njegove poddomene (ADR 0040)."""
    link = _cisti(link_domain)
    base = _cisti(base_domain)
    root = _cisti(root_domain)
    if (link == base or link.endswith("." + base) or
            link == root or link.endswith("." + root)):
        return True
    return any(link == alias or link.endswith("." + alias)
               for alias in aliasi)


def is_actual_subdomain(link_domain, base_domain, root_domain, aliasi=()):
    """Stvarna poddomena (npr. knjiznica.ffos.hr) ide u red kao zasebna domena;
    korijenski alias (ffos.hr, www.ffos.hr) i host početne stranice ne."""
    link = _cisti(link_domain)
    base = _cisti(base_domain)
    root = _cisti(root_domain)
    if link == root or link == base:
        return False
    if link in aliasi:
        return False  # sam alias je ista domena, ne poddomena
    # poddomena hosta početne stranice (npr. www.ffos.unios.hr -> x.ffos.unios.hr)
    # također je zasebna domena, osim ako je sama početna stranica tamo;
    # isto vrijedi za poddomene aliasa (naklada.ffos.hr)
    return (link.endswith("." + root) or link.endswith("." + base) or
            any(link.endswith("." + alias) for alias in aliasi))
