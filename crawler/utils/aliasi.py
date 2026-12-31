"""Aliasi domene (ADR 0040).

Mnoge .hr domene imaju alias: npr. pobiranje kreće od ffos.unios.hr,
a poddomene žive pod ffos.hr koji preusmjerava na ffos.unios.hr.
Alias se otkriva automatski:
- konačni URL početne stranice nakon preusmjeravanja vodi na drugi host,
- canonical poveznica početne stranice vodi na drugi host,
- poveznica na korijensku .hr domenu (www.ffos.hr) čiji konačni URL,
  canonical ili hash sadržaja vodi na domenu pobiranja.
Poddomene aliasa ulaze u isto pobiranje; isti sadržaj se ne pobire
dvaput (konačni URL + hash sadržaja, vidi page_processor).
"""
from urllib.parse import urlparse


def normalizirani_host(url_ili_host):
    """Normalizirani host za deduplikaciju poslova (ADR 0065): mala
    slova, bez sheme/putanje/porta i bez www — netko ima www, netko
    nema, a radi se o istoj domeni (www.ffos.hr == ffos.hr)."""
    host = (url_ili_host or "").strip().lower()
    if "://" in host:
        host = urlparse(host).netloc
    host = host.split("/")[0].split("?")[0].split("#")[0]
    host = host.split("@")[-1]
    return cisti_host(host)


def cisti_host(host):
    host = (host or "").lower().strip().strip(".")
    host = host.split(":")[0]
    return host[4:] if host.startswith("www.") else host


def _je_alias_kandidat(kandidat, root_domain, base_domain):
    """Kandidat smije biti alias samo ako je .hr domena različita od
    domene pobiranja, nije njezina poddomena ni njezin roditelj
    (roditelj bi u pobiranje povukao cijelu nadređenu obitelj)."""
    kandidat = cisti_host(kandidat)
    root = cisti_host(root_domain)
    base = cisti_host(base_domain)
    if not kandidat or not kandidat.endswith(".hr"):
        return False
    if kandidat in (root, base):
        return False
    if kandidat.endswith("." + root) or kandidat.endswith("." + base):
        return False
    if root.endswith("." + kandidat) or base.endswith("." + kandidat):
        return False
    return True


def aliasi_iz_pocetne(root_domain, base_domain, final_url, canonical_url):
    """Aliasi otkriveni iz konačnog URL-a i canonical poveznice
    početne stranice: {alias_domena: izvor}."""
    pronadjeni = {}
    for url, izvor in ((final_url, "preusmjeravanje"),
                       (canonical_url, "canonical")):
        if not url:
            continue
        host = cisti_host(urlparse(url).netloc)
        if _je_alias_kandidat(host, root_domain, base_domain):
            pronadjeni.setdefault(host, izvor)
    return pronadjeni


def je_kandidat_za_provjeru(host, root_domain, base_domain, poznati):
    """Vanjska poveznica vrijedna provjere aliasa: korijenska .hr
    domena (dvije oznake, npr. ffos.hr) koja još nije poznata."""
    host = cisti_host(host)
    if host in poznati or len(host.split(".")) != 2:
        return False
    return _je_alias_kandidat(host, root_domain, base_domain)


def potvrdjen_alias(root_domain, base_domain, final_url, canonical_url,
                    otisak, otisak_pocetne):
    """Kandidat je alias ako njegov konačni URL ili canonical vodi na
    domenu pobiranja, ili je sadržaj jednak početnoj stranici."""
    ciljevi = {cisti_host(root_domain), cisti_host(base_domain)}
    for url in (final_url, canonical_url):
        if url and cisti_host(urlparse(url).netloc) in ciljevi:
            return True
    return bool(otisak and otisak_pocetne and otisak == otisak_pocetne)


def je_poddomena_aliasa(host, aliasi):
    host = cisti_host(host)
    return any(host != alias and host.endswith("." + alias)
               for alias in aliasi)


def je_alias_ili_poddomena(host, aliasi):
    host = cisti_host(host)
    return host in aliasi or je_poddomena_aliasa(host, aliasi)
