"""Dodatne analize kao vrste poslova pobiranja (ADR 0100).

Četiri opcije na pobiranju, zadano isključene:
- semantika i licence (job_semantics): JSON-LD/microdata/RDFa
  tipovi, autor i datumi, licence, trajni identifikatori
  (DOI/Handle/URN/ORCID/ROR), jezične verzije, feedovi i API-ji;
- sigurnost i privatnost (job_security_privacy): pasivna analiza
  zaglavlja, kolačića (bez pohrane vrijednosti), trećih strana,
  miješanog sadržaja, SRI-ja, obrazaca i zastarjelih biblioteka;
  bez aktivnog traženja ranjivosti;
- graf poveznica (job_link_graph): čvor domena/poddomena, strelica
  poveznica iz external_link; nazivi samo u sustavu;
- održivost i performanse / Green Web (job_green_web, ADR 0126):
  težina naslovnice iz već pobranih resursa, procjena CO2 po
  Sustainable Web Design Modelu v4 (javna metodologija, procjena
  ne mjerenje), moderni formati (WebP/AVIF, WOFF2), kompresija
  (Brotli/Zstd/gzip) i zeleni hosting iz lokalnog skupa podataka
  ako postoji (bez API poziva po domeni, cilj 150.000 domena);
- spremnost za AI i strojno čitanje (job_ai_readiness, ADR 0124):
  upravljanje AI botovima (robots.txt pravila za AI crawlere,
  ai.txt, llms.txt), omjer sadržaja i šuma naslovnice,
  strukturirani podaci (Schema.org JSON-LD/microdata/RDFa,
  OpenGraph, Twitter Card) i jezik/višejezičnost (lang, hreflang,
  udio hrvatskog). Naslovnica se analizira lokalno; robots.txt,
  ai.txt i llms.txt dohvaćaju se pristojno (PRAPROD User-Agent,
  razmak 2 s po hostu, bez ponovnog pokušaja, ADR 0105).

Analiza je lokalna nad već pobranim HTML-om naslovnice, zaglavljima,
resursima i poveznicama, bez novog dohvata i bez arhiviranja
sadržaja (bez WARC-a). Trajni worker kao tehnologije (ADR 0033):
završene domene pobiranja s uključenom vrstom, pauzirano/nacrt se
ne obrađuje, završeno smije dovršiti (ADR 0022), FIFO po pobiranju.
Pokretanje: python scripts/dodatne_analize.py --trajni [--limit N]
Okruženje: DATABASE_URL.
"""
import argparse
import json
import os
import re
import time
import urllib.parse

DB = os.environ.get("DATABASE_URL",
                    "dbname=praprod_db user=praprod host=127.0.0.1")

VRSTE = {
    "semantika": ("job_semantics", "semantics_checked_at",
                  "semantics_error"),
    "sigurnost": ("job_security_privacy", "security_checked_at",
                  "security_error"),
    "graf": ("job_link_graph", "link_graph_checked_at",
             "link_graph_error"),
    "ai": ("job_ai_readiness", "ai_readiness_checked_at",
           "ai_readiness_error"),
    "odrzivost": ("job_green_web", "green_checked_at",
                  "green_error"),
}

# ---------------------------------------------------------- semantika
_LICENCE = (
    (r"creativecommons\.org/licenses/(by(?:-nc)?(?:-nd|-sa)?)/([\d.]+)",
     "cc-{0}-{1}"),
    (r"creativecommons\.org/publicdomain/zero/([\d.]+)", "cc0-{0}"),
    (r"gnu\.org/licenses/gpl-([\d.]+)", "gpl-{0}"),
    (r"gnu\.org/licenses/lgpl-([\d.]+)", "lgpl-{0}"),
    (r"apache\.org/licenses/LICENSE-([\d.]+)", "apache-{0}"),
    (r"opensource\.org/licenses/MIT", "mit"),
)
_IDENTIFIKATORI = (
    ("doi", re.compile(r"\b10\.\d{4,9}/[^\s\"'<>]+")),
    ("orcid", re.compile(r"orcid\.org/(\d{4}-\d{4}-\d{4}-\d{3}[\dX])")),
    ("ror", re.compile(r"ror\.org/(0[a-z0-9]{8})")),
    ("handle", re.compile(r"hdl\.handle\.net/([^\s\"'<>]+)")),
    ("urn", re.compile(r"\burn:nbn:[a-z]{2}:[^\s\"'<>]+", re.I)),
)


def _meta(html, ime):
    m = re.search(
        r'<meta[^>]+(?:name|property)=["\']' + re.escape(ime)
        + r'["\'][^>]+content=["\']([^"\']+)', html, re.I)
    if not m:
        m = re.search(
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:name|property)'
            r'=["\']' + re.escape(ime) + r'["\']', html, re.I)
    return m.group(1).strip() if m else None


def analiziraj_semantiku(html=""):
    """Čista analiza: [{code, category, value, evidence}]."""
    html = html or ""
    nalazi, vidjeni = [], set()

    def dodaj(code, category, value="", evidence=None):
        code = str(code).strip().lower()[:160]
        value = str(value or "").strip()[:500]
        if not code or (code, value) in vidjeni:
            return
        vidjeni.add((code, value))
        nalazi.append({"code": code, "category": category,
                       "value": value,
                       "evidence": (evidence or "")[:500] or None})

    # JSON-LD tipovi
    for blok in re.findall(
            r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>'
            r"(.*?)</script>", html, re.I | re.S):
        try:
            podaci = json.loads(blok)
        except ValueError:
            continue
        stavke = podaci if isinstance(podaci, list) else [podaci]
        for stavka in stavke:
            if not isinstance(stavka, dict):
                continue
            for pod in [stavka] + (stavka.get("@graph") or []):
                if not isinstance(pod, dict):
                    continue
                tipovi = pod.get("@type") or []
                if isinstance(tipovi, str):
                    tipovi = [tipovi]
                for tip in tipovi:
                    dodaj(f"schema:{tip}", "tip", tip, "JSON-LD @type")
                licenca = pod.get("license")
                if isinstance(licenca, str):
                    dodaj("licenca", "licenca", licenca, "JSON-LD license")
    # microdata i RDFa
    for tip in re.findall(r'itemtype=["\']https?://schema\.org/([\w]+)',
                          html, re.I):
        dodaj(f"schema:{tip}", "tip", tip, "microdata itemtype")
    for tip in re.findall(r'typeof=["\'](?:schema:)?([\w]+)["\']',
                          html, re.I):
        dodaj(f"schema:{tip}", "tip", tip, "RDFa typeof")
    # autor i datumi
    for ime, code in (("author", "autor"), ("article:author", "autor"),
                      ("article:published_time", "datum-objave"),
                      ("article:modified_time", "datum-izmjene"),
                      ("dc.creator", "autor"), ("dc.date", "datum-objave")):
        vrijednost = _meta(html, ime)
        if vrijednost:
            dodaj(code, "ostalo", vrijednost, f"meta {ime}")
    # licence
    for uzorak, oblik in _LICENCE:
        for m in re.finditer(uzorak, html, re.I):
            dodaj(oblik.format(*[g.lower() for g in m.groups()]),
                  "licenca", m.group(0), "poveznica na licencu")
    for href in re.findall(
            r'<a[^>]+rel=["\'][^"\']*license[^"\']*["\'][^>]+'
            r'href=["\']([^"\']+)', html, re.I):
        dodaj("licenca", "licenca", href, "rel=license")
    # trajni identifikatori
    for code, uzorak in _IDENTIFIKATORI:
        for m in uzorak.finditer(html):
            dodaj(code, "identifikator",
                  m.group(1) if m.groups() else m.group(0),
                  "trajni identifikator u HTML-u")
    # jezične verzije
    for lang in re.findall(
            r'<link[^>]+hreflang=["\']([\w-]+)["\']', html, re.I):
        dodaj(f"hreflang:{lang.lower()}", "jezik", lang.lower(),
              "link hreflang")
    jezik = re.search(r'<html[^>]+lang=["\']([\w-]+)', html, re.I)
    if jezik:
        dodaj(f"jezik:{jezik.group(1).lower()}", "jezik",
              jezik.group(1).lower(), "html lang")
    # feedovi i API-ji
    for tip, href in re.findall(
            r'<link[^>]+type=["\']application/(rss|atom)\+xml["\'][^>]+'
            r'href=["\']([^"\']+)', html, re.I):
        dodaj(f"feed:{tip.lower()}", "feed", href, "link alternate")
    for code, uzorak in (
            ("api:openapi", r"openapi\.json|swagger|/api-docs"),
            ("api:oai-pmh", r"oai-pmh|verb=Identify"),
            ("api:dcat", r"dcat:|catalog\.jsonld"),
            ("api:sparql", r"/sparql\b")):
        if re.search(uzorak, html, re.I):
            dodaj(code, "api", "", "oznaka API-ja u HTML-u")
    return nalazi


# ------------------------------------------------- sigurnost/privatnost
TRECE_STRANE = (
    ("google-analytics", "analitika", r"google-analytics|googletagmanager"),
    ("google-ads", "oglasi", r"googlesyndication|doubleclick"),
    ("google-fonts", "fontovi", r"fonts\.googleapis|fonts\.gstatic"),
    ("google-maps", "karte", r"maps\.googleapis|maps\.google\."),
    ("youtube", "video", r"youtube\.com/embed|youtube-nocookie"),
    ("vimeo", "video", r"player\.vimeo\.com"),
    ("facebook", "drustvena-mreza", r"connect\.facebook\.net|facebook\.com/plugins"),
    ("instagram", "drustvena-mreza", r"instagram\.com/embed"),
    ("x-twitter", "drustvena-mreza", r"platform\.twitter\.com|widgets\.twimg"),
    ("matomo", "analitika", r"matomo|piwik"),
    ("hotjar", "analitika", r"static\.hotjar\.com"),
    ("cloudflare", "cdn", r"cloudflare|cdn-cgi/"),
    ("recaptcha", "zastita", r"google\.com/recaptcha|gstatic\.com/recaptcha"),
    ("turnstile", "zastita", r"challenges\.cloudflare\.com"),
)
_ZASTARJELE = (
    ("jquery", re.compile(r"jquery[-.](1\.\d+|2\.\d+)", re.I)),
    ("angularjs", re.compile(r"angular(?:\.min)?\.js.*1\.[0-7]\.", re.I)),
    ("bootstrap", re.compile(r"bootstrap[-.](3\.\d+)", re.I)),
)


def _host(url):
    return (urllib.parse.urlparse(url).hostname or "").lower()


def analiziraj_sigurnost(html="", zaglavlja=None, resursi=(),
                         realurl=""):
    """Čista pasivna analiza: (nalazi, trece_strane).

    nalazi: [{code, value, evidence}]; trece_strane:
    [{code, category, host, count}]. Vrijednosti kolačića nikad se
    ne vraćaju ni pohranjuju, samo naziv kolačića.
    """
    html = html or ""
    zag = {str(k).lower(): str(v) for k, v in (zaglavlja or {}).items()}
    nalazi, vidjeni = [], set()

    def dodaj(code, value="", evidence=None):
        value = str(value or "").strip()[:500]
        if (code, value) in vidjeni:
            return
        vidjeni.add((code, value))
        nalazi.append({"code": code, "value": value,
                       "evidence": (evidence or "")[:500] or None})

    if "strict-transport-security" not in zag:
        dodaj("bez-hsts", evidence="zaglavlje Strict-Transport-Security")
    if "content-security-policy" not in zag:
        dodaj("bez-csp", evidence="zaglavlje Content-Security-Policy")
    if "x-content-type-options" not in zag:
        dodaj("bez-x-content-type-options",
              evidence="zaglavlje X-Content-Type-Options")
    if "referrer-policy" not in zag:
        dodaj("bez-referrer-policy", evidence="zaglavlje Referrer-Policy")
    if "permissions-policy" not in zag:
        dodaj("bez-permissions-policy",
              evidence="zaglavlje Permissions-Policy")
    csp = zag.get("content-security-policy", "")
    if "x-frame-options" not in zag and "frame-ancestors" not in csp:
        dodaj("bez-zastite-okvira",
              evidence="X-Frame-Options / frame-ancestors")
    # kolačići: samo naziv i oznake iz Set-Cookie, nikad vrijednost
    set_cookie = zag.get("set-cookie", "")
    for dio in re.split(r", (?=[\w!#$%&'*+\-.^`|~]+=)", set_cookie):
        m = re.match(r"\s*([\w!#$%&'*+\-.^`|~]+)=", dio)
        if not m:
            continue
        naziv, nisko = m.group(1), dio.lower()
        if "secure" not in nisko:
            dodaj("kolacic-bez-secure", naziv, "Set-Cookie bez Secure")
        if "httponly" not in nisko:
            dodaj("kolacic-bez-httponly", naziv, "Set-Cookie bez HttpOnly")
        if "samesite" not in nisko:
            dodaj("kolacic-bez-samesite", naziv, "Set-Cookie bez SameSite")
    vlastiti = _host(realurl)
    je_https = (realurl or "").lower().startswith("https://")
    trece = {}
    for url in resursi or ():
        host = _host(url)
        if je_https and url.lower().startswith("http://"):
            dodaj("mijesani-sadrzaj", url, "HTTP resurs na HTTPS stranici")
        if host and vlastiti and host != vlastiti \
                and not host.endswith("." + vlastiti):
            for code, kategorija, uzorak in TRECE_STRANE:
                if re.search(uzorak, url, re.I):
                    kljuc = (code, host)
                    stavka = trece.setdefault(
                        kljuc, {"code": code, "category": kategorija,
                                "host": host, "count": 0})
                    stavka["count"] += 1
    for oznaka in re.findall(
            r"<(?:script|link)\b[^>]*>", html, re.I):
        src = re.search(r'(?:src|href)=["\']([^"\']+)', oznaka, re.I)
        if not src:
            continue
        url, host = src.group(1), _host(src.group(1))
        if host and vlastiti and host != vlastiti \
                and not host.endswith("." + vlastiti) \
                and "integrity=" not in oznaka.lower():
            dodaj("bez-sri", url, "vanjski resurs bez integrity atributa")
    for obrazac in re.findall(r"<form\b[^>]*>.*?</form>", html,
                              re.I | re.S):
        if 'type="password"' in obrazac.lower() \
                or "type='password'" in obrazac.lower():
            akcija = re.search(r'action=["\']([^"\']+)', obrazac, re.I)
            if akcija and akcija.group(1).lower().startswith("http://"):
                dodaj("obrazac-prijava-http", akcija.group(1),
                      "obrazac s lozinkom na HTTP adresu")
    for ime, uzorak in _ZASTARJELE:
        m = uzorak.search(html) or next(
            (uzorak.search(u) for u in resursi or () if uzorak.search(u)),
            None)
        if m:
            dodaj("zastarjela-biblioteka", f"{ime} {m.group(1)}",
                  "stara verzija u HTML-u/resursima")
    if not re.search(r"kolač|cookie|privatnost|privacy", html, re.I):
        dodaj("bez-obavijesti-kolacica",
              evidence="nema oznake obavijesti na naslovnici")
    return nalazi, sorted(trece.values(),
                          key=lambda t: (t["code"], t["host"]))


# ------------------------------------------------------- graf poveznica
_DRUSTVENE = ("facebook.com", "instagram.com", "x.com", "twitter.com",
              "linkedin.com", "youtube.com", "tiktok.com")
_REPOZITORIJI = ("github.com", "gitlab.com", "bitbucket.org",
                 "zenodo.org", "figshare.com")
_OTVORENI = ("data.gov.hr", "data.europa.eu", "opendata")


def klasificiraj_poveznicu(target_host, source_host=""):
    """Relacija poveznice iz šifrarnika link_relation."""
    host = (target_host or "").lower().removeprefix("www.")
    if any(host == d or host.endswith("." + d) for d in _DRUSTVENE):
        return "drustvena-mreza"
    if any(host == d or host.endswith("." + d) for d in _REPOZITORIJI):
        return "repozitorij"
    if any(d in host for d in _OTVORENI):
        return "otvoreni-podaci"
    izvor = (source_host or "").lower().removeprefix("www.")
    korijen = ".".join(izvor.split(".")[-2:]) if izvor else ""
    if korijen and host.endswith("." + korijen):
        return "poddomena"
    return "vanjska"


def agregiraj_bridove(poveznice, source_host=""):
    """[(external_domain, broj)] -> bridovi grafa s relacijom."""
    bridovi = {}
    for host, broj in poveznice or ():
        host = (host or "").lower().removeprefix("www.")
        if not host:
            continue
        relacija = klasificiraj_poveznicu(host, source_host)
        kljuc = (host, relacija)
        bridovi[kljuc] = bridovi.get(kljuc, 0) + int(broj or 0)
    return [{"target_host": h, "relation": r, "link_count": n,
             "is_external": r != "poddomena"}
            for (h, r), n in sorted(bridovi.items())]


# --------------------------------- spremnost za AI (ADR 0124)
# Poznati AI crawleri (trening, pretraživanje i korisnički agenti).
AI_BOTOVI = (
    "GPTBot", "ChatGPT-User", "OAI-SearchBot", "ClaudeBot",
    "Claude-User", "Claude-SearchBot", "anthropic-ai", "CCBot",
    "Google-Extended", "Applebot-Extended", "Bytespider",
    "PerplexityBot", "Perplexity-User", "Meta-ExternalAgent",
    "FacebookBot", "Amazonbot", "cohere-ai", "Diffbot",
    "ImagesiftBot", "Omgilibot", "YouBot", "AI2Bot", "Timpibot",
    "DuckAssistBot", "MistralAI-User", "DeepSeekBot",
)


def parsiraj_robots(tekst):
    """robots.txt -> {agent (malim slovima): [pravila]}.

    Pravilo je (vrsta, putanja), vrsta 'disallow'/'allow'.
    Komentari i ostale direktive (sitemap, crawl-delay) preskaču se.
    """
    grupe, agenti, ima_pravila = {}, [], False
    for redak in (tekst or "").splitlines():
        redak = redak.split("#", 1)[0].strip()
        if not redak or ":" not in redak:
            continue
        kljuc, vrijednost = (d.strip() for d in redak.split(":", 1))
        kljuc = kljuc.lower()
        if kljuc == "user-agent":
            if ima_pravila:
                # Pravila zatvaraju grupu; sljedeći agent nova je grupa.
                agenti, ima_pravila = [], False
            agenti.append(vrijednost.lower())
            grupe.setdefault(vrijednost.lower(), [])
        elif kljuc in ("disallow", "allow") and agenti:
            ima_pravila = True
            for agent in agenti:
                grupe[agent].append((kljuc, vrijednost))
        elif kljuc not in ("sitemap", "crawl-delay", "host"):
            agenti, ima_pravila = [], False
    return grupe


def _bot_blokiran(pravila):
    """Blokiran je korijen: Disallow: / bez Allow: / istog dosega."""
    zabrane = [p for v, p in pravila if v == "disallow"]
    dopustenja = [p for v, p in pravila if v == "allow"]
    if "/" in dopustenja:
        return False
    return "/" in zabrane


def analiziraj_botove(robots_tekst=None, robots_status=None,
                      ai_status=None, llms_status=None,
                      llms_velicina=None):
    """Čista analiza upravljanja botovima: [{code, value, evidence}].

    Status je HTTP status dohvata datoteke (None = nije dohvaćeno).
    """
    nalazi = []

    def dodaj(code, value="", evidence=None):
        nalazi.append({"code": code, "value": str(value)[:500],
                       "evidence": (evidence or "")[:500] or None})

    if robots_tekst is None:
        dodaj("robots-nema", robots_status or "",
              f"robots.txt HTTP {robots_status}")
    else:
        grupe = parsiraj_robots(robots_tekst)
        spomenuti = 0
        for bot in AI_BOTOVI:
            pravila = grupe.get(bot.lower())
            if pravila is None:
                continue
            spomenuti += 1
            if _bot_blokiran(pravila):
                dodaj("ai-bot-blokiran", bot,
                      f"User-agent: {bot} / Disallow: /")
            else:
                dodaj("ai-bot-dopusten", bot,
                      f"zasebna grupa za {bot} bez Disallow: /")
        opca = grupe.get("*") or []
        if spomenuti == 0 and _bot_blokiran(opca):
            # Opća zabrana korijena blokira i sve AI botove.
            for bot in AI_BOTOVI:
                dodaj("ai-bot-blokiran", bot,
                      "User-agent: * / Disallow: /")
        elif spomenuti == 0:
            dodaj("robots-bez-ai-pravila", "",
                  "nijedan poznati AI crawler nije spomenut")
    if llms_status == 200:
        dodaj("llms-txt", llms_velicina or "",
              "llms.txt HTTP 200"
              + (f", {llms_velicina} B" if llms_velicina else ""))
    elif llms_status is not None:
        dodaj("llms-txt-nema", llms_status,
              f"llms.txt HTTP {llms_status}")
    if ai_status == 200:
        dodaj("ai-txt", "", "ai.txt HTTP 200")
    return nalazi


_BOILERPLATE_OZNAKE = ("script", "style", "nav", "footer", "header",
                       "aside", "form", "noscript", "svg", "iframe",
                       "button", "select")


def _tekst_iz_html(html):
    """Vidljivi tekst: bez skripti/stilova, oznake u razmake."""
    html = re.sub(r"<!--.*?-->", " ", html or "", flags=re.S)
    for oznaka in ("script", "style", "noscript", "svg"):
        html = re.sub(rf"<{oznaka}\b[^>]*>.*?</{oznaka}>", " ", html,
                      flags=re.I | re.S)
    tekst = re.sub(r"<[^>]+>", " ", html)
    tekst = (tekst.replace("&nbsp;", " ").replace("&amp;", "&")
             .replace("&lt;", "<").replace("&gt;", ">")
             .replace("&quot;", '"').replace("&#39;", "'"))
    return re.sub(r"\s+", " ", tekst).strip()


def omjer_sadrzaja(html=""):
    """(udio sadržaja %, znakova sadržaja, znakova ukupno).

    Sadržaj je tekst <main>/<article> ako postoji, inače tekst
    tijela bez navigacije, zaglavlja, podnožja, bočnih stupaca i
    obrazaca. Bez teksta vraća (None, 0, 0).
    """
    html = html or ""
    ukupno = len(_tekst_iz_html(html))
    if not ukupno:
        return None, 0, 0
    glavni = re.findall(r"<(?:main|article)\b[^>]*>(.*?)</(?:main|article)>",
                        html, re.I | re.S)
    if glavni:
        sadrzaj = sum(len(_tekst_iz_html(dio)) for dio in glavni)
    else:
        tijelo = html
        for oznaka in _BOILERPLATE_OZNAKE:
            tijelo = re.sub(rf"<{oznaka}\b[^>]*>.*?</{oznaka}>", " ",
                            tijelo, flags=re.I | re.S)
        sadrzaj = len(_tekst_iz_html(tijelo))
    sadrzaj = min(sadrzaj, ukupno)
    return round(100.0 * sadrzaj / ukupno, 1), sadrzaj, ukupno


_OG_OBVEZNI = ("og:title", "og:type", "og:image", "og:url",
               "og:description")


def analiziraj_strukturu(html=""):
    """Strukturirani podaci naslovnice: [{code, value, evidence}]."""
    html = html or ""
    nalazi = []

    def dodaj(code, value="", evidence=None):
        nalazi.append({"code": code, "value": str(value)[:500],
                       "evidence": (evidence or "")[:500] or None})

    tipovi, neispravni = [], 0
    for blok in re.findall(
            r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>'
            r"(.*?)</script>", html, re.I | re.S):
        try:
            podaci = json.loads(blok)
        except ValueError:
            neispravni += 1
            continue
        stavke = podaci if isinstance(podaci, list) else [podaci]
        for stavka in stavke:
            if not isinstance(stavka, dict):
                continue
            for pod in [stavka] + (stavka.get("@graph") or []):
                if not isinstance(pod, dict):
                    continue
                t = pod.get("@type") or []
                tipovi += [t] if isinstance(t, str) else list(t)
    if tipovi:
        dodaj("json-ld", ", ".join(sorted(set(tipovi))),
              "JSON-LD @type")
    if neispravni:
        dodaj("json-ld-neispravan", neispravni,
              "JSON-LD blok se ne parsira")
    micro = sorted(set(re.findall(
        r'itemtype=["\']https?://schema\.org/([\w]+)', html, re.I)))
    rdfa = sorted(set(re.findall(
        r'typeof=["\'](?:schema:)?([\w]+)["\']', html, re.I)))
    if micro or rdfa:
        dodaj("microdata-rdfa", ", ".join(micro + rdfa),
              "microdata itemtype / RDFa typeof")
    if not tipovi and not micro and not rdfa and not neispravni:
        dodaj("bez-strukturiranih-podataka", "",
              "nema JSON-LD, microdata ni RDFa")
    og = {ime for ime in _OG_OBVEZNI if _meta(html, ime)}
    if len(og) == len(_OG_OBVEZNI):
        dodaj("og-potpun", "", "svih 5 og: oznaka")
    elif og:
        dodaj("og-djelomican",
              ", ".join(i for i in _OG_OBVEZNI if i not in og),
              "nedostaju og: oznake")
    else:
        dodaj("bez-og", "", "nema og: oznaka")
    kartica = _meta(html, "twitter:card")
    if kartica:
        dodaj("twitter-card", kartica, "meta twitter:card")
    return nalazi


_STOP_HR = frozenset(
    "i u na je se za od do s a o po iz koji koja koje su nije bit će "
    "kao ali ili pa te ne da li više također ovaj ova ovo".split())
_STOP_EN = frozenset(
    "the and of to in is are for with on as by an be this that from "
    "or it at our your we you".split())
_DIJAKRITICI = "čćžšđČĆŽŠĐ"


def otkrij_jezik(tekst):
    """(jezik 'hr'/'en'/'nepoznat', udio hrvatskog %).

    Rečenice se razvrstavaju po stop-riječima i dijakriticima;
    udio je postotak znakova rečenica razvrstanih kao hrvatske
    među razvrstanima. Bez dovoljno teksta ('nepoznat', None).
    """
    tekst = tekst or ""
    if len(tekst) < 200:
        return "nepoznat", None
    hr_znakova = en_znakova = 0
    for recenica in re.split(r"[.!?\n]+", tekst):
        rijeci = re.findall(r"[a-zčćžšđ]+", recenica.lower())
        if len(rijeci) < 3:
            continue
        hr = sum(1 for r in rijeci if r in _STOP_HR)
        hr += 2 * sum(1 for r in rijeci
                      if any(z in _DIJAKRITICI for z in r))
        en = sum(1 for r in rijeci if r in _STOP_EN)
        if hr > en:
            hr_znakova += len(recenica)
        elif en > hr:
            en_znakova += len(recenica)
    ukupno = hr_znakova + en_znakova
    if not ukupno:
        return "nepoznat", None
    udio = round(100.0 * hr_znakova / ukupno, 1)
    jezik = "hr" if udio >= 50 else "en"
    return jezik, udio


def analiziraj_jezik(html=""):
    """Jezik i višejezičnost naslovnice: [{code, value, value_num}]."""
    html = html or ""
    nalazi = []

    def dodaj(code, value="", value_num=None, evidence=None):
        nalazi.append({"code": code, "value": str(value)[:500],
                       "value_num": value_num,
                       "evidence": (evidence or "")[:500] or None})

    tekst = _tekst_iz_html(html)
    jezik, udio_hr = otkrij_jezik(tekst)
    if jezik != "nepoznat":
        dodaj("jezik-sadrzaja", jezik, udio_hr,
              f"udio hrvatskog {udio_hr} %")
    lang_m = re.search(r'<html[^>]+lang=["\']([\w-]+)', html, re.I)
    lang = lang_m.group(1).lower() if lang_m else None
    if lang:
        dodaj("lang-atribut", lang, evidence="html lang")
        if jezik != "nepoznat" and not lang.startswith(jezik):
            dodaj("lang-nesklad", f"{lang} / {jezik}",
                  evidence="lang atribut vs otkriveni jezik")
    else:
        dodaj("lang-nedostaje", "", evidence="nema html lang")
    hreflang = sorted(set(
        h.lower() for h in re.findall(
            r'<link[^>]+hreflang=["\']([\w-]+)["\']', html, re.I)))
    if hreflang:
        dodaj("hreflang", ", ".join(hreflang),
              evidence="link hreflang")
    elif udio_hr is not None and 20 <= udio_hr <= 80:
        dodaj("visejezicno-bez-hreflang", "", udio_hr,
              f"udio hrvatskog {udio_hr} % bez hreflang oznaka")
    return nalazi


def analiziraj_ai(html="", robots_tekst=None, robots_status=None,
                  ai_status=None, llms_status=None,
                  llms_velicina=None):
    """Svi nalazi spremnosti za AI jedne domene."""
    nalazi = analiziraj_botove(robots_tekst, robots_status,
                               ai_status, llms_status, llms_velicina)
    for n in nalazi:
        n.setdefault("value_num", None)
    meta_robots = (_meta(html, "robots") or "").lower()
    if "noai" in meta_robots or "noimageai" in meta_robots:
        nalazi.append({"code": "meta-robots-noai",
                       "value": meta_robots, "value_num": None,
                       "evidence": "meta robots"})
    udio, sadrzaj, ukupno = omjer_sadrzaja(html)
    if udio is not None:
        nalazi.append({
            "code": "omjer-sadrzaja", "value": f"{udio} %",
            "value_num": udio,
            "evidence": f"sadržaj {sadrzaj} od {ukupno} znakova"})
        if udio < 30:
            nalazi.append({
                "code": "boilerplate-visok", "value": f"{udio} %",
                "value_num": udio,
                "evidence": "sadržaj ispod 30 % vidljivog teksta"})
    for n in analiziraj_strukturu(html) + analiziraj_jezik(html):
        n.setdefault("value_num", None)
        nalazi.append(n)
    return nalazi


AI_USER_AGENT = ("PRAPROD/1.0 (+https://praprod.ffos.hr; "
                 "istrazivacko pobiranje .hr domene)")


def dohvati_datoteku(url, timeout_s=10):
    """(HTTP status, tekst) jedne datoteke; greška je status None.

    Bez ponovnog pokušaja (ADR 0105); tekst se reže na 512 KB.
    """
    import urllib.error
    import urllib.request
    zahtjev = urllib.request.Request(
        url, headers={"User-Agent": AI_USER_AGENT})
    try:
        with urllib.request.urlopen(zahtjev, timeout=timeout_s) as odg:
            return odg.status, odg.read(512 * 1024).decode(
                "utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception:
        return None, None


def _obradi_ai(conn, meta, dohvat=None, razmak_s=2.0,
               spavaj=time.sleep):
    """Spremnost za AI: lokalni HTML + robots/ai/llms dohvat."""
    cd_id = meta["crawling_domain_id"]
    html, _resursi = _naslovnica(conn, cd_id)
    dohvat = dohvat or dohvati_datoteku
    baza = ""
    realurl = meta.get("realurl") or ""
    if realurl:
        dijelovi = urllib.parse.urlparse(realurl)
        if dijelovi.scheme and dijelovi.netloc:
            baza = f"{dijelovi.scheme}://{dijelovi.netloc}"
    robots_tekst = robots_status = ai_status = None
    llms_status = llms_velicina = None
    if baza:
        robots_status, robots_tekst = dohvat(baza + "/robots.txt")
        if razmak_s:
            spavaj(razmak_s)
        ai_status, _ai_tekst = dohvat(baza + "/ai.txt")
        if razmak_s:
            spavaj(razmak_s)
        llms_status, llms_tekst = dohvat(baza + "/llms.txt")
        if llms_tekst:
            llms_velicina = len(llms_tekst.encode("utf-8"))
    nalazi = analiziraj_ai(html, robots_tekst, robots_status,
                           ai_status, llms_status, llms_velicina)
    conn.execute("DELETE FROM domain_ai_finding "
                 "WHERE crawling_domain_id = %s", (cd_id,))
    for n in nalazi:
        tip_id = _sifrarnik_id(
            conn, "ai_finding_type", n["code"],
            ("name_hr", "name_en"), (n["code"], n["code"]))
        conn.execute(
            """INSERT INTO domain_ai_finding
               (crawling_domain_id, finding_type_id, value,
                value_num, evidence)
               VALUES (%s,%s,%s,%s,%s)
               ON CONFLICT (crawling_domain_id, finding_type_id, value)
               DO UPDATE SET value_num = EXCLUDED.value_num,
                   evidence = EXCLUDED.evidence,
                   detected_at = CURRENT_TIMESTAMP""",
            (cd_id, tip_id, n["value"], n.get("value_num"),
             n["evidence"]))


# --------------------------------- održivost / Green Web (ADR 0126)
# Sustainable Web Design Model v4 (javna metodologija): energija
# 0,300 kWh/GB (podatkovni centri 0,067 + mreža 0,072 + uređaji
# 0,161; operativno i utjelovljeno), intenzitet mreže 494 g
# CO2e/kWh, prvi posjet bez predmemorije. Zeleni hosting poništava
# samo operativni dio podatkovnih centara (0,055 kWh/GB), pa je
# stopa 0,245 kWh/GB. Ocjena A+ do F prema pragovima modela
# (g CO2e po posjeti). Procjena, ne mjerenje.
SWD_INACICA = "SWD v4"
SWD_KWH_PO_GB = 0.300
SWD_KWH_PO_GB_ZELENI = 0.245
SWD_G_CO2_PO_KWH = 494
SWD_PRAGOVI = (("A+", 0.040), ("A", 0.079), ("B", 0.145),
               ("C", 0.209), ("D", 0.278), ("E", 0.359))


def co2_procjena(bajtovi, zeleni_hosting=False):
    """(g CO2e po posjeti, ocjena A+..F) po SWD v4."""
    stopa = SWD_KWH_PO_GB_ZELENI if zeleni_hosting else SWD_KWH_PO_GB
    grama = (bajtovi or 0) / 1e9 * stopa * SWD_G_CO2_PO_KWH
    ocjena = "F"
    for slovo, prag in SWD_PRAGOVI:
        if grama <= prag:
            ocjena = slovo
            break
    return round(grama, 3), ocjena


def _kategorija_resursa(resurs):
    vrsta = (resurs.get("resource_type") or "").lower()
    mime = (resurs.get("mime_type") or "").lower()
    datoteka = (resurs.get("file_type") or "").lower().lstrip(".")
    if vrsta == "script" or "javascript" in mime or datoteka in (
            "js", "mjs"):
        return "js"
    if vrsta == "stylesheet" or mime == "text/css" or datoteka == "css":
        return "css"
    if vrsta == "image" or mime.startswith("image/") or datoteka in (
            "png", "jpg", "jpeg", "gif", "webp", "avif", "svg",
            "ico", "bmp"):
        return "slike"
    if vrsta == "font" or "font" in mime or datoteka in (
            "woff", "woff2", "ttf", "otf", "eot"):
        return "fontovi"
    return "ostalo"


def _je_moderna_slika(resurs):
    mime = (resurs.get("mime_type") or "").lower()
    datoteka = (resurs.get("file_type") or "").lower().lstrip(".")
    return mime in ("image/webp", "image/avif") or datoteka in (
        "webp", "avif")


def _je_woff2(resurs):
    mime = (resurs.get("mime_type") or "").lower()
    datoteka = (resurs.get("file_type") or "").lower().lstrip(".")
    return "woff2" in mime or datoteka == "woff2"


def _kompresija(encoding):
    e = (encoding or "").lower()
    if "br" in e.split(","):
        return "brotli"
    if "zstd" in e:
        return "zstd"
    if "gzip" in e or "deflate" in e:
        return "gzip"
    if e.strip() in ("", "identity"):
        return "bez"
    return "nepoznata"


def analiziraj_odrzivost(html_bajtovi=0, html_encoding=None,
                         resursi=(), zeleni_hosting=None,
                         pruzatelj=""):
    """Čista analiza održivosti naslovnice: [{code, value, ...}].

    resursi: [{resource_type, file_type, mime_type, bytes,
    encoding}]. zeleni_hosting True/False/None (nepoznato se ne
    prikazuje kao fosilni hosting).
    """
    nalazi = []

    def dodaj(code, value="", value_num=None, evidence=None):
        nalazi.append({"code": code, "value": str(value)[:500],
                       "value_num": value_num,
                       "evidence": (evidence or "")[:500] or None})

    po_kategoriji = {"html": [1, int(html_bajtovi or 0)],
                     "js": [0, 0], "css": [0, 0], "slike": [0, 0],
                     "fontovi": [0, 0], "ostalo": [0, 0]}
    slike = moderne = slike_b = moderne_b = 0
    fontovi = woff2 = fontovi_b = woff2_b = 0
    kompresije = {}
    # HTML je tekstualni resurs za kompresiju.
    kompresije[_kompresija(html_encoding)] = 1
    for resurs in resursi or ():
        bajtovi = int(resurs.get("bytes") or 0)
        kategorija = _kategorija_resursa(resurs)
        po_kategoriji[kategorija][0] += 1
        po_kategoriji[kategorija][1] += bajtovi
        if kategorija == "slike":
            slike += 1
            slike_b += bajtovi
            if _je_moderna_slika(resurs):
                moderne += 1
                moderne_b += bajtovi
        if kategorija == "fontovi":
            fontovi += 1
            fontovi_b += bajtovi
            if _je_woff2(resurs):
                woff2 += 1
                woff2_b += bajtovi
        mime = (resurs.get("mime_type") or "").lower()
        if kategorija in ("js", "css") or mime.startswith("text/") \
                or "json" in mime or "svg" in mime or "xml" in mime:
            vrsta_k = _kompresija(resurs.get("encoding"))
            kompresije[vrsta_k] = kompresije.get(vrsta_k, 0) + 1
    ukupno_b = sum(v[1] for v in po_kategoriji.values())
    zahtjeva = sum(v[0] for v in po_kategoriji.values())
    dodaj("tezina-stranice", f"{ukupno_b / 1e6:.2f} MB", ukupno_b,
          "HTML + resursi naslovnice iz pobiranja, prvi posjet")
    dodaj("broj-zahtjeva", zahtjeva, zahtjeva,
          "HTML + resursi naslovnice")
    for kategorija in ("html", "js", "css", "slike", "fontovi",
                       "ostalo"):
        broj, bajtovi = po_kategoriji[kategorija]
        if broj:
            dodaj(f"resursi-{kategorija}",
                  f"{broj} / {bajtovi / 1e6:.2f} MB", bajtovi,
                  f"{kategorija}: {broj} resursa")
    grama, ocjena = co2_procjena(ukupno_b, bool(zeleni_hosting))
    dodaj("co2-procjena", f"{grama} g CO2e", grama,
          f"{SWD_INACICA}: {ukupno_b / 1e9:.4f} GB x "
          f"{SWD_KWH_PO_GB_ZELENI if zeleni_hosting else SWD_KWH_PO_GB}"
          f" kWh/GB x {SWD_G_CO2_PO_KWH} g/kWh; procjena, ne mjerenje")
    dodaj("ocjena-ugljika", ocjena,
          evidence=f"{SWD_INACICA} digital carbon rating")
    if ocjena == "F":
        dodaj("tezina-velika", f"{ukupno_b / 1e6:.2f} MB", ukupno_b,
              "teže od polovice weba po SWD v4 (ocjena F)")
    if slike:
        udio = round(100.0 * moderne_b / slike_b, 1) if slike_b else 0.0
        dodaj("slike-moderni-formati",
              f"{moderne}/{slike} slika, {udio} % bajtova", udio,
              "WebP/AVIF udio slika naslovnice")
        if moderne == 0:
            dodaj("slike-bez-modernog-formata", slike, slike,
                  "nijedna slika nije WebP/AVIF")
    if fontovi:
        udio = round(100.0 * woff2_b / fontovi_b, 1) if fontovi_b else 0.0
        dodaj("fontovi-woff2",
              f"{woff2}/{fontovi} fontova, {udio} % bajtova", udio,
              "WOFF2 udio fontova naslovnice")
    for vrsta_k in ("brotli", "zstd", "gzip", "bez", "nepoznata"):
        if kompresije.get(vrsta_k):
            dodaj(f"kompresija-{vrsta_k}", kompresije[vrsta_k],
                  kompresije[vrsta_k],
                  "tekstualni resursi po Content-Encoding")
    if kompresije.get("bez") and not (
            kompresije.get("brotli") or kompresije.get("zstd")
            or kompresije.get("gzip")):
        dodaj("kompresija-nema", kompresije["bez"], kompresije["bez"],
              "nijedan tekstualni resurs nije komprimiran")
    if zeleni_hosting:
        dodaj("zeleni-hosting", pruzatelj or "",
              evidence="lokalni Green Web Foundation skup, ASN")
    elif zeleni_hosting is False:
        dodaj("zeleni-hosting-nije-potvrdjen", pruzatelj or "",
              evidence="pružatelj nije u lokalnom zelenom skupu")
    else:
        dodaj("zeleni-hosting-nepoznat", pruzatelj or "",
              evidence="nema lokalnog Green Web skupa podataka")
    return nalazi


def zeleni_pruzatelji(putanja=None):
    """{ASN: pružatelj} iz lokalnog CSV skupa; bez skupa prazno.

    Skup se ne dohvaća samostalno (ADR 0105) i nema API poziva po
    domeni (150.000 domena); čovjek ga stavlja na stroj.
    """
    putanja = putanja or os.environ.get(
        "GREEN_WEB_DATASET", "/opt/praprod/green-web/providers.csv")
    pruzatelji = {}
    try:
        with open(putanja, encoding="utf-8", errors="ignore") as f:
            for redak in f:
                dijelovi = [d.strip() for d in redak.split(",")]
                if len(dijelovi) >= 2 and dijelovi[0].isdigit():
                    pruzatelji[int(dijelovi[0])] = dijelovi[1]
    except OSError:
        pass
    return pruzatelji


def _obradi_odrzivost(conn, meta):
    cd_id = meta["crawling_domain_id"]
    stranica = conn.execute(
        """SELECT id, html_local_path FROM page
           WHERE crawling_domain_id = %s AND status_code = 200
             AND html_local_path IS NOT NULL
           ORDER BY level, id LIMIT 1""", (cd_id,)).fetchone()
    html_bajtovi, resursi = 0, []
    if stranica:
        try:
            html_bajtovi = os.path.getsize(stranica["html_local_path"])
        except OSError:
            html_bajtovi = 0
        for r in conn.execute(
                """SELECT resource_type, file_type,
                          coalesce(detected_mime_type, mime_type)
                              AS mime_type,
                          coalesce(file_size_bytes,
                                   content_length_bytes, 0) AS bytes,
                          response_headers_jsonb
                   FROM page_resource WHERE page_id = %s
                     AND (status_code IS NULL OR status_code = 200)""",
                (stranica["id"],)).fetchall():
            zag = r["response_headers_jsonb"] or {}
            if isinstance(zag, str):
                try:
                    zag = json.loads(zag)
                except ValueError:
                    zag = {}
            zag = {str(k).lower(): v for k, v in zag.items()}
            resursi.append({
                "resource_type": r["resource_type"],
                "file_type": r["file_type"],
                "mime_type": r["mime_type"], "bytes": r["bytes"],
                "encoding": zag.get("content-encoding")})
    zaglavlja = meta.get("response_headers_jsonb") or {}
    if isinstance(zaglavlja, str):
        try:
            zaglavlja = json.loads(zaglavlja)
        except ValueError:
            zaglavlja = {}
    zaglavlja = {str(k).lower(): v for k, v in zaglavlja.items()}
    # ASN iz Mrežne/DNS vrste ako je mjerena; zeleni skup lokalno.
    zeleni, pruzatelj = None, ""
    skup = zeleni_pruzatelji()
    if skup:
        red = conn.execute(
            "SELECT asn, asn_name FROM domain_network_dns "
            "WHERE crawling_domain_id = %s", (cd_id,)).fetchone()
        if red and red["asn"]:
            pruzatelj = skup.get(int(red["asn"])) or red["asn_name"] or ""
            zeleni = int(red["asn"]) in skup
    nalazi = analiziraj_odrzivost(
        html_bajtovi, zaglavlja.get("content-encoding"), resursi,
        zeleni, pruzatelj)
    conn.execute("DELETE FROM domain_green_finding "
                 "WHERE crawling_domain_id = %s", (cd_id,))
    for n in nalazi:
        tip_id = _sifrarnik_id(
            conn, "green_finding_type", n["code"],
            ("name_hr", "name_en"), (n["code"], n["code"]))
        conn.execute(
            """INSERT INTO domain_green_finding
               (crawling_domain_id, finding_type_id, value,
                value_num, evidence)
               VALUES (%s,%s,%s,%s,%s)
               ON CONFLICT (crawling_domain_id, finding_type_id, value)
               DO UPDATE SET value_num = EXCLUDED.value_num,
                   evidence = EXCLUDED.evidence,
                   detected_at = CURRENT_TIMESTAMP""",
            (cd_id, tip_id, n["value"], n.get("value_num"),
             n["evidence"]))



# ------------------------------------------------------------- worker
def mete(conn, vrsta, limit=0):
    stupac, provjereno, _greska = VRSTE[vrsta]
    sql = f"""SELECT cd.id AS crawling_domain_id, cd.crawling_id,
                    cd.realurl, cd.response_headers_jsonb
             FROM crawling_domain cd
             JOIN crawling c ON c.id = cd.crawling_id
                  AND c.{stupac}
                  AND c.status NOT IN ('paused','draft')
             WHERE cd.status = 'done'
               AND (cd.{provjereno} IS NULL
                    OR cd.{provjereno} < cd.enddate)
             ORDER BY cd.crawling_id, cd.id"""
    if limit:
        sql += f" LIMIT {int(limit)}"
    return conn.execute(sql).fetchall()


def _naslovnica(conn, cd_id):
    stranica = conn.execute(
        """SELECT id, html_local_path FROM page
           WHERE crawling_domain_id = %s AND status_code = 200
             AND html_local_path IS NOT NULL
           ORDER BY level, id LIMIT 1""", (cd_id,)).fetchone()
    html, resursi = "", []
    if stranica:
        try:
            with open(stranica["html_local_path"], encoding="utf-8",
                      errors="ignore") as f:
                html = f.read(2_000_000)
        except OSError:
            html = ""
        resursi = [r["resource_url"] for r in conn.execute(
            "SELECT DISTINCT resource_url FROM page_resource "
            "WHERE page_id = %s", (stranica["id"],)).fetchall()]
    return html, resursi


def _sifrarnik_id(conn, tablica, code, stupci, vrijednosti):
    """Upsert u šifrarnik; ručno dopunjeni opis se ne prepisuje."""
    postavljanja = ", ".join(
        f"{s} = COALESCE({tablica}.{s}, EXCLUDED.{s})" for s in stupci)
    red = conn.execute(
        f"INSERT INTO {tablica} (code, {', '.join(stupci)}) "
        f"VALUES (%s, {', '.join(['%s'] * len(stupci))}) "
        f"ON CONFLICT (code) DO UPDATE SET {postavljanja}, "
        "last_seen_at = CURRENT_TIMESTAMP RETURNING id",
        (code, *vrijednosti)).fetchone()
    return red["id"]


def _obradi_semantiku(conn, meta):
    cd_id = meta["crawling_domain_id"]
    html, _resursi = _naslovnica(conn, cd_id)
    conn.execute("DELETE FROM domain_semantic_finding "
                 "WHERE crawling_domain_id = %s", (cd_id,))
    for n in analiziraj_semantiku(html):
        tip_id = _sifrarnik_id(
            conn, "semantic_type", n["code"],
            ("category", "name_hr", "name_en"),
            (n["category"], n["code"], n["code"]))
        conn.execute(
            """INSERT INTO domain_semantic_finding
               (crawling_domain_id, semantic_type_id, value, evidence)
               VALUES (%s,%s,%s,%s)
               ON CONFLICT (crawling_domain_id, semantic_type_id, value)
               DO UPDATE SET evidence = EXCLUDED.evidence,
                   detected_at = CURRENT_TIMESTAMP""",
            (cd_id, tip_id, n["value"], n["evidence"]))


def _obradi_sigurnost(conn, meta):
    cd_id = meta["crawling_domain_id"]
    html, resursi = _naslovnica(conn, cd_id)
    zaglavlja = meta.get("response_headers_jsonb") or {}
    if isinstance(zaglavlja, str):
        try:
            zaglavlja = json.loads(zaglavlja)
        except ValueError:
            zaglavlja = {}
    nalazi, trece = analiziraj_sigurnost(
        html, zaglavlja, resursi, meta.get("realurl") or "")
    conn.execute("DELETE FROM domain_security_finding "
                 "WHERE crawling_domain_id = %s", (cd_id,))
    conn.execute("DELETE FROM domain_third_party "
                 "WHERE crawling_domain_id = %s", (cd_id,))
    for n in nalazi:
        tip_id = _sifrarnik_id(
            conn, "security_finding_type", n["code"],
            ("name_hr", "name_en"), (n["code"], n["code"]))
        conn.execute(
            """INSERT INTO domain_security_finding
               (crawling_domain_id, finding_type_id, value, evidence)
               VALUES (%s,%s,%s,%s)
               ON CONFLICT (crawling_domain_id, finding_type_id, value)
               DO UPDATE SET evidence = EXCLUDED.evidence,
                   detected_at = CURRENT_TIMESTAMP""",
            (cd_id, tip_id, n["value"], n["evidence"]))
    for t in trece:
        servis_id = _sifrarnik_id(
            conn, "third_party_service", t["code"],
            ("name_hr", "name_en", "category"),
            (t["code"], t["code"], t["category"]))
        conn.execute(
            """INSERT INTO domain_third_party
               (crawling_domain_id, service_id, host, resource_count)
               VALUES (%s,%s,%s,%s)
               ON CONFLICT (crawling_domain_id, service_id, host)
               DO UPDATE SET resource_count = EXCLUDED.resource_count,
                   detected_at = CURRENT_TIMESTAMP""",
            (cd_id, servis_id, t["host"], t["count"]))


def _obradi_graf(conn, meta):
    cd_id = meta["crawling_domain_id"]
    poveznice = [(r["external_domain"], r["broj"]) for r in conn.execute(
        """SELECT el.external_domain, count(*) AS broj
           FROM external_link el JOIN page p ON p.id = el.page_id
           WHERE p.crawling_domain_id = %s
           GROUP BY el.external_domain""", (cd_id,)).fetchall()]
    # ciljna domena istog pobiranja po hostu (bez www)
    ciljevi = {}
    for r in conn.execute(
            """SELECT cd.id, d.domainname, cd.realurl
               FROM crawling_domain cd
               JOIN domain_history dh ON dh.id = cd.domain_history_id
               JOIN domains d ON d.id = dh.domain_id
               WHERE cd.crawling_id = %s""",
            (meta["crawling_id"],)).fetchall():
        for host in (r["domainname"], _host(r["realurl"] or "")):
            if host:
                ciljevi[host.lower().removeprefix("www.")] = r["id"]
    conn.execute("DELETE FROM domain_link_edge "
                 "WHERE source_domain_id = %s", (cd_id,))
    for b in agregiraj_bridove(poveznice, _host(meta.get("realurl") or "")):
        relacija_id = _sifrarnik_id(
            conn, "link_relation", b["relation"],
            ("name_hr", "name_en"), (b["relation"], b["relation"]))
        conn.execute(
            """INSERT INTO domain_link_edge
               (crawling_id, source_domain_id, target_host,
                target_domain_id, relation_id, link_count, is_external)
               VALUES (%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (source_domain_id, target_host, relation_id)
               DO UPDATE SET link_count = EXCLUDED.link_count,
                   target_domain_id = EXCLUDED.target_domain_id,
                   detected_at = CURRENT_TIMESTAMP""",
            (meta["crawling_id"], cd_id, b["target_host"],
             ciljevi.get(b["target_host"]), relacija_id,
             b["link_count"], b["is_external"]))


_OBRADJIVACI = {"semantika": _obradi_semantiku,
                "sigurnost": _obradi_sigurnost,
                "graf": _obradi_graf,
                "ai": _obradi_ai,
                "odrzivost": _obradi_odrzivost}


def obradi_batch(limit=50):
    import psycopg
    from psycopg.rows import dict_row
    obradjeno = 0
    with psycopg.connect(DB, row_factory=dict_row) as conn:
        for vrsta, (_stupac, provjereno, stupac_greske) in VRSTE.items():
            for meta in mete(conn, vrsta, limit):
                try:
                    _OBRADJIVACI[vrsta](conn, meta)
                    conn.execute(
                        f"UPDATE crawling_domain SET {provjereno} = "
                        f"CURRENT_TIMESTAMP, {stupac_greske} = NULL "
                        "WHERE id = %s",
                        (meta["crawling_domain_id"],))
                    conn.commit()
                    obradjeno += 1
                except Exception as e:
                    # Završna greška ovog pobiranja (ADR 0105).
                    conn.rollback()
                    try:
                        conn.execute(
                            f"UPDATE crawling_domain SET {provjereno} = "
                            f"CURRENT_TIMESTAMP, {stupac_greske} = %s "
                            "WHERE id = %s",
                            (str(e)[:500],
                             meta["crawling_domain_id"]))
                        conn.commit()
                    except Exception:
                        conn.rollback()
                    print(f"{vrsta} domena "
                          f"{meta['crawling_domain_id']}: "
                          f"greška zapisana: {e}", flush=True)
    return obradjeno


def run_trajan(limit=50, poll_s=30, max_ciklusa=None, spavaj=time.sleep,
               obradi=None):
    obradi = obradi or (lambda: obradi_batch(limit))
    ukupno = ciklusi = 0
    while max_ciklusa is None or ciklusi < max_ciklusa:
        ciklusi += 1
        obradjeno = obradi() or 0
        ukupno += obradjeno
        if limit and obradjeno >= limit:
            continue
        if max_ciklusa is None or ciklusi < max_ciklusa:
            spavaj(poll_s)
    return ukupno


def main():
    ap = argparse.ArgumentParser(description="Dodatne analize pobiranja")
    ap.add_argument("--limit", type=int, default=50)
    ap.add_argument("--trajni", action="store_true")
    ap.add_argument("--poll-seconds", type=int, default=30)
    args = ap.parse_args()
    if args.trajni:
        run_trajan(limit=args.limit, poll_s=args.poll_seconds)
    else:
        print(f"obrađeno domena: {obradi_batch(args.limit)}")


if __name__ == "__main__":
    main()
