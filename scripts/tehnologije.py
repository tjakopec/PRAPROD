"""Identifikacija tehnologija po pobiranju (ADR 0033).

Trajni worker: domene pobiranja s uključenom vrstom „Tehnologije“
(job_technologies) čije je pobiranje domene završeno, a tehnologije još
nisu provjerene nakon tog završetka. Pauzirano i nacrt se ne obrađuju,
završeno pobiranje smije dovršiti obradu (ADR 0022). Nalazi idu u
domain_technology; zastarjeli nalazi brišu se pri ponovnoj analizi.

Detekcija je lokalna, samo naslovnica (ADR 0078): vlastita pravila
(meta generator, HTML, URL-ovi resursa naslovnice, zaglavlja) plus
otisci enthec/webappanalyzer (GPL-3.0, lokalno na ffosaiju u
/opt/praprod/tehnologije-otisci, ne u javnom repozitoriju). Nalazi
idu u sifrarnik technology i veznu tablicu
crawling_domain_technology sa signalima i tekstom dokaza (kljucni
sazetak lokalnog modela, deterministicki predlozak kao pricuva);
domain_technology ostaje kompatibilni prikaz.
Pokretanje: python scripts/tehnologije.py --trajni [--limit N]
Okruženje: DATABASE_URL.
"""
import argparse, hashlib, json, os, re, time, urllib.request

DB = os.environ.get("DATABASE_URL", "dbname=praprod_db user=praprod host=127.0.0.1")

# ime -> (kategorija, regex nad HTML-om i URL-ovima resursa)
UZORCI = {
    "WordPress": ("CMS", r"wp-content|wp-includes|wp-json"),
    "Drupal": ("CMS", r"sites/default/files|Drupal\.settings|/core/misc/drupal"),
    "Joomla": ("CMS", r"/media/jui/|Joomla!|/media/system/js/"),
    "TYPO3": ("CMS", r"typo3conf|typo3temp|TYPO3"),
    "Moodle": ("LMS", r"/theme/yui_combo|moodle|M\.cfg"),
    "DSpace": ("Repository", r"dspace|/server/api/core"),
    "EPrints": ("Repository", r"eprints|/cgi/export/"),
    "Open Journal Systems": ("Publishing", r"ojs|pkp_|/index\.php/[^/]+/article"),
    "React": ("JavaScript framework", r"data-reactroot|react(?:\.production)?(?:\.min)?\.js|_next/static"),
    "Next.js": ("JavaScript framework", r"__NEXT_DATA__|/_next/"),
    "Vue": ("JavaScript framework", r"data-v-[0-9a-f]{8}|vue(?:\.runtime)?(?:\.min)?\.js"),
    "Angular": ("JavaScript framework", r"ng-version|angular(?:\.min)?\.js"),
    "jQuery": ("JavaScript library", r"jquery[.-]"),
    "Bootstrap": ("UI framework", r"bootstrap(\.min)?\.(css|js)"),
    "Tailwind": ("UI framework", r"tailwind"),
    "Google Analytics": ("Analytics", r"googletagmanager|google-analytics|gtag/js"),
    "Matomo": ("Analytics", r"matomo|piwik"),
    "Cloudflare": ("CDN", r"cloudflare|cdn-cgi/"),
    "WebP": ("Image format", r"\.webp(\?|\"|')"),
    "AVIF": ("Image format", r"\.avif(\?|\"|')"),
}
GENERATORI = {
    "wordpress": "WordPress", "drupal": "Drupal", "joomla": "Joomla",
    "typo3": "TYPO3", "moodle": "Moodle", "dspace": "DSpace",
    "eprints": "EPrints", "open journal systems": "Open Journal Systems",
    "mediawiki": "MediaWiki", "wix": "Wix", "squarespace": "Squarespace",
}
KATEGORIJE_GENERATORA = {"MediaWiki": "Wiki", "Wix": "Website builder",
                         "Squarespace": "Website builder"}


def _generator(html):
    """(ime, verzija) iz <meta name="generator" content="WordPress 6.5">."""
    m = re.search(r'<meta[^>]+name=["\']generator["\'][^>]+content=["\']([^"\']+)',
                  html or "", re.I)
    if not m:
        m = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']generator',
                      html or "", re.I)
    if not m:
        return None, None
    sadrzaj = m.group(1).strip()
    verzija = None
    vm = re.search(r"(\d+(?:\.\d+){1,3})", sadrzaj)
    if vm:
        verzija = vm.group(1)
    nisko = sadrzaj.lower()
    for kljuc, ime in GENERATORI.items():
        if kljuc in nisko:
            return ime, verzija
    return None, verzija


def detektiraj(html="", resursi=(), zaglavlja=None, server=""):
    """Čista detekcija: vraća popis {name, category, version, confidence}."""
    html = html or ""
    tekst = html + "\n" + "\n".join(resursi or ())
    nalazi = {}
    ime, verzija = _generator(html)
    if ime:
        kategorija = KATEGORIJE_GENERATORA.get(
            ime, UZORCI.get(ime, ("CMS",))[0])
        nalazi[ime] = {"name": ime, "category": kategorija,
                       "version": verzija, "confidence": 100,
                       "signals": [{"field": "meta generator",
                                    "pattern": ime}]}
    for ime, (kategorija, uzorak) in UZORCI.items():
        if ime in nalazi:
            continue
        if re.search(uzorak, tekst, re.I):
            nalazi[ime] = {"name": ime, "category": kategorija,
                           "version": None, "confidence": 90,
                           "signals": [{"field": "html/resursi naslovnice",
                                        "pattern": uzorak}]}
    zaglavlja = zaglavlja or {}
    server_tekst = " ".join([server or ""] +
                            [str(v) for v in zaglavlja.values()])
    for ime, uzorak in (("Nginx", r"nginx"), ("Apache", r"apache"),
                        ("Microsoft IIS", r"microsoft-iis"),
                        ("LiteSpeed", r"litespeed"),
                        ("PHP", r"php/([\d.]+)")):
        m = re.search(uzorak, server_tekst, re.I)
        if m and ime not in nalazi:
            nalazi[ime] = {"name": ime, "category": "Web server",
                           "version": m.group(1) if m.groups() else None,
                           "confidence": 100,
                           "signals": [{"field": "zaglavlja odgovora",
                                        "pattern": uzorak}]}
    if any("cloudflare" in str(k).lower() or "cf-ray" == str(k).lower()
           for k in zaglavlja) and "Cloudflare" not in nalazi:
        nalazi["Cloudflare"] = {"name": "Cloudflare", "category": "CDN",
                                "version": None, "confidence": 100,
                                "signals": [{"field": "zaglavlja odgovora",
                                             "pattern": "cf-ray"}]}
    return sorted(nalazi.values(), key=lambda n: (n["category"], n["name"]))


# ---------------------------------------------------------------
# Otisci webappanalyzer (ADR 0078) i dokaz lokalnim modelom.
# Otisci su GPL-3.0 i zive lokalno na ffosaiju, ne u repozitoriju
# (ops/preuzmi-tehnologije-otiske.sh). Signali samo s naslovnice:
# html, scriptSrc (URL-ovi resursa), meta, headers, cookies, url.
# JS varijable i DOM selektori se ne vide bez preglednika.
OTISCI_DIR = os.environ.get("TEH_OTISCI_DIR",
                            "/opt/praprod/tehnologije-otisci")
DOKAZ_MODEL = os.environ.get("TEH_DOKAZ_MODEL", "qwen3.8:latest")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
_otisci_cache = None

KATEGORIJE_HR = {
    "CMS": "CMS", "Web servers": "Web poslužitelji",
    "Programming languages": "Programski jezici",
    "JavaScript frameworks": "JavaScript okviri",
    "JavaScript libraries": "JavaScript biblioteke",
    "UI frameworks": "UI okviri", "Analytics": "Analitika",
    "CDN": "CDN", "Security": "Sigurnost",
    "Ecommerce": "E-trgovina", "Blogs": "Blogovi",
    "LMS": "LMS", "Wiki": "Wiki",
    "Website builders": "Graditelji mrežnih mjesta",
    "Databases": "Baze podataka", "Caching": "Predmemorija",
    "Tag managers": "Upravitelji oznaka",
    "Advertising": "Oglašavanje", "Fonts": "Fontovi",
    "Video players": "Video reproduktori",
    "Maps": "Karte", "Search engines": "Tražilice",
    "Hosting": "Hosting", "PaaS": "PaaS",
    "Operating systems": "Operacijski sustavi",
    "Reverse proxies": "Obrnuti proxyji",
    "Load balancers": "Uravnoteživači opterećenja",
    "SSL/TLS certificate authorities": "Certifikacijska tijela",
    "Accessibility": "Pristupačnost",
    "Cookie compliance": "Privole za kolačiće",
    "Live chat": "Razgovor uživo", "Comments": "Komentari",
    "Web server": "Web poslužitelji",
    "JavaScript library": "JavaScript biblioteke",
    "JavaScript framework": "JavaScript okviri",
    "UI framework": "UI okviri", "Image format": "Formati slika",
    "Repository": "Repozitoriji", "Publishing": "Izdavaštvo",
    "Website builder": "Graditelji mrežnih mjesta",
    "Font scripts": "Fontovi", "Miscellaneous": "Razno",
    "Forums": "Forumi", "Social": "Društvene mreže",
    "Media": "Mediji", "Photos": "Fotografije",
}


def kod_tehnologije(ime):
    kod = re.sub(r"[^a-z0-9]+", "-", (ime or "").lower()).strip("-")
    return kod or "nepoznata"


def _uzorak(sirovi):
    """Wappalyzer uzorak: regex\\;confidence:80\\;version:\\\\1."""
    dijelovi = str(sirovi).split("\\;")
    regex, pouzdanost, verzija = dijelovi[0], 100, None
    for dio in dijelovi[1:]:
        if dio.startswith("confidence:"):
            try:
                pouzdanost = int(dio.split(":", 1)[1])
            except ValueError:
                pass
        elif dio.startswith("version:"):
            verzija = dio.split(":", 1)[1]
    return regex, pouzdanost, verzija


def _popis(vrijednost):
    if vrijednost is None:
        return []
    return vrijednost if isinstance(vrijednost, list) else [vrijednost]


def ucitaj_otiske(mapa=None):
    """(tehnologije, kategorije) iz lokalnih JSON otisaka; prazno
    ako mapa ne postoji (worker tada radi samo vlastita pravila)."""
    global _otisci_cache
    mapa = mapa or OTISCI_DIR
    if _otisci_cache is not None and mapa == OTISCI_DIR:
        return _otisci_cache
    tehnologije, kategorije = {}, {}
    try:
        with open(os.path.join(mapa, "categories.json"),
                  encoding="utf-8") as f:
            kategorije = json.load(f)
    except (OSError, ValueError):
        kategorije = {}
    try:
        datoteke = sorted(os.listdir(mapa))
    except OSError:
        datoteke = []
    for datoteka in datoteke:
        if not datoteka.endswith(".json") or datoteka == "categories.json":
            continue
        try:
            with open(os.path.join(mapa, datoteka), encoding="utf-8") as f:
                tehnologije.update(json.load(f))
        except (OSError, ValueError):
            continue
    if mapa == OTISCI_DIR:
        _otisci_cache = (tehnologije, kategorije)
    return tehnologije, kategorije


def _meta_vrijednosti(html):
    meta = {}
    for oznaka in re.findall(r"<meta[^>]+>", html or "", re.I):
        ime = re.search(r'name=["\']([^"\']+)', oznaka, re.I)
        sadrzaj = re.search(r'content=["\']([^"\']*)', oznaka, re.I)
        if ime and sadrzaj:
            meta[ime.group(1).lower()] = sadrzaj.group(1)
    return meta


_kompilirani = {}


def _literal(regex):
    """Najduzi doslovni niz u uzorku za brzi pred-filtar: ako ga
    nema u tekstu (malim slovima), regex sigurno ne pogada."""
    cist = re.sub(r"\\.", " ", regex)
    cist = re.sub(r"\[[^\]]*\]", " ", cist)
    kandidati = re.findall(r"[A-Za-z0-9][A-Za-z0-9._-]{3,}", cist)
    return max(kandidati, key=len).lower() if kandidati else None


def _provjeri(uzorci, tekst, polje, signali, tekst_low=None):
    """Vraca (pouzdanost, verzija) najboljeg pogotka ili None."""
    najbolji = None
    tekst_low = tekst_low if tekst_low is not None else (tekst or "").lower()
    for sirovi in _popis(uzorci):
        regex, pouzdanost, verzija_uzorak = _uzorak(sirovi)
        if not regex:
            continue
        zapis = _kompilirani.get(regex)
        if zapis is None:
            try:
                zapis = (re.compile(regex, re.I), _literal(regex))
            except re.error:
                zapis = (False, None)
            _kompilirani[regex] = zapis
        kompiliran, literal = zapis
        if not kompiliran:
            continue
        if literal and literal not in tekst_low:
            continue
        m = kompiliran.search(tekst or "")
        if not m:
            continue
        verzija = None
        if verzija_uzorak:
            vm = re.match(r"\\(\d+)", verzija_uzorak)
            if vm and int(vm.group(1)) <= (m.lastindex or 0):
                verzija = m.group(int(vm.group(1)))
        signali.append({"field": polje, "pattern": regex[:160]})
        if najbolji is None or pouzdanost > najbolji[0]:
            najbolji = (pouzdanost, verzija)
    return najbolji


def detektiraj_otisci(html="", resursi=(), zaglavlja=None, kolacici=None,
                      url="", otisci=None):
    """Detekcija po otiscima webappanalyzer, samo signali naslovnice."""
    tehnologije, kategorije = otisci or ucitaj_otiske()
    if not tehnologije:
        return []
    zaglavlja = {str(k).lower(): str(v)
                 for k, v in (zaglavlja or {}).items()}
    kolacici = kolacici or {}
    if isinstance(kolacici, dict):
        imena_kolacica = " ".join(str(k) for k in kolacici)
    else:
        imena_kolacica = " ".join(str(k) for k in _popis(kolacici))
    meta = _meta_vrijednosti(html)
    skripte = "\n".join(resursi or ())
    html_low = (html or "").lower()
    skripte_low = skripte.lower()
    url_low = (url or "").lower()
    nalazi = {}
    for ime, opis in tehnologije.items():
        signali, pouzdanosti, verzija = [], [], None
        provjere = [
            (opis.get("html"), html, "html naslovnice", html_low),
            (opis.get("scriptSrc"), skripte, "URL resursa naslovnice",
             skripte_low),
            (opis.get("url"), url, "URL naslovnice", url_low),
        ]
        for uzorci, tekst, polje, tekst_low in provjere:
            pogodak = _provjeri(uzorci, tekst, polje, signali, tekst_low)
            if pogodak:
                pouzdanosti.append(pogodak[0])
                verzija = verzija or pogodak[1]
        for polje, rjecnik, oznaka in (
                ("meta", meta, "meta oznaka naslovnice"),
                ("headers", zaglavlja, "zaglavlja odgovora"),
                ("cookies", None, "kolačići")):
            pravila = opis.get(polje)
            if not isinstance(pravila, dict):
                continue
            for kljuc, uzorci in pravila.items():
                if polje == "cookies":
                    tekst = imena_kolacica
                    if kljuc.lower() not in imena_kolacica.lower():
                        continue
                else:
                    tekst = (rjecnik or {}).get(str(kljuc).lower())
                    if tekst is None:
                        continue
                pogodak = _provjeri(uzorci or [""], tekst,
                                    f"{oznaka}: {kljuc}", signali)
                if pogodak:
                    pouzdanosti.append(pogodak[0])
                    verzija = verzija or pogodak[1]
        if not signali:
            continue
        kategorija_en = "Ostalo"
        for kat_id in _popis(opis.get("cats")):
            kat = kategorije.get(str(kat_id)) or {}
            if kat.get("name"):
                kategorija_en = kat["name"]
                break
        nalazi[ime] = {
            "name": ime, "category": kategorija_en,
            "category_hr": KATEGORIJE_HR.get(kategorija_en, kategorija_en),
            "version": verzija,
            "confidence": min(100, max(pouzdanosti or [100])),
            "signals": signali[:8], "website": opis.get("website"),
            "description": opis.get("description"),
            "source": "webappanalyzer",
            "implies": [str(x).split("\\;")[0]
                        for x in _popis(opis.get("implies"))],
        }
    # implies: npr. WordPress -> PHP/MySQL samo kao naznaka, niza
    # pouzdanost i signal da je zakljuceno, ne izravno videno.
    for ime in list(nalazi):
        for cilj in nalazi[ime].get("implies") or []:
            if cilj in nalazi or cilj not in tehnologije:
                continue
            opis = tehnologije[cilj]
            kategorija_en = "Ostalo"
            for kat_id in _popis(opis.get("cats")):
                kat = kategorije.get(str(kat_id)) or {}
                if kat.get("name"):
                    kategorija_en = kat["name"]
                    break
            nalazi[cilj] = {
                "name": cilj, "category": kategorija_en,
                "category_hr": KATEGORIJE_HR.get(kategorija_en,
                                                  kategorija_en),
                "version": None, "confidence": 50,
                "signals": [{"field": "zaključeno iz druge tehnologije",
                             "pattern": ime}],
                "website": opis.get("website"),
                "description": opis.get("description"),
                "source": "webappanalyzer-implies", "implies": [],
            }
    return sorted(nalazi.values(), key=lambda n: (n["category"], n["name"]))


def spoji_nalaze(*popisi):
    """Spaja vlastitu detekciju i otiske; signali se zbrajaju."""
    spojeni = {}
    for popis in popisi:
        for n in popis or ():
            postojeci = spojeni.get(n["name"])
            if postojeci is None:
                n = dict(n)
                n.setdefault("category_hr",
                             KATEGORIJE_HR.get(n["category"], n["category"]))
                n.setdefault("signals", [])
                n.setdefault("source", "vlastita-detekcija")
                spojeni[n["name"]] = n
                continue
            postojeci["signals"] = (postojeci.get("signals") or []) + \
                [s for s in (n.get("signals") or [])
                 if s not in (postojeci.get("signals") or [])]
            postojeci["confidence"] = max(
                postojeci.get("confidence") or 0, n.get("confidence") or 0)
            postojeci["version"] = postojeci.get("version") or n.get("version")
            if n.get("source") == "webappanalyzer":
                postojeci["source"] = "webappanalyzer"
                postojeci["category"] = n["category"]
                postojeci["category_hr"] = n.get("category_hr")
                postojeci["website"] = n.get("website")
                postojeci["description"] = n.get("description")
    return sorted(spojeni.values(),
                  key=lambda n: (n["category"], n["name"]))


def sazetak_dokaza(nalaz):
    """Deterministicki kljucni sazetak dokaza (pricuva bez modela)."""
    polja = []
    for signal in nalaz.get("signals") or []:
        if signal.get("field") not in polja:
            polja.append(signal["field"])
    verzija = f" {nalaz['version']}" if nalaz.get("version") else ""
    gdje = ", ".join(polja) if polja else "naslovnica"
    return (f"{nalaz['name']}{verzija} prepoznata na naslovnici "
            f"({gdje}); pouzdanost {nalaz.get('confidence') or 100} %.")


def _potpis_signala(nalaz):
    sirovo = json.dumps(
        {"name": nalaz["name"], "version": nalaz.get("version"),
         "signals": nalaz.get("signals") or []},
        sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(sirovo.encode("utf-8")).hexdigest()




def _model_dokazi(nalazi, timeout=90):
    """Lokalni model pise kljucni sazetak dokaza po tehnologiji,
    strogo iz signala. Vraca {ime: tekst} ili {} na gresku."""
    if not nalazi or not DOKAZ_MODEL:
        return {}
    ulaz = [{"name": n["name"], "version": n.get("version"),
             "confidence": n.get("confidence"),
             "signals": n.get("signals") or []} for n in nalazi]
    poruka = (
        "Za svaku tehnologiju napisi jednu kratku recenicu na "
        "hrvatskom: zasto i kako je prepoznata na naslovnici "
        "posluzitelja, samo iz danih signala, bez izmisljanja. "
        "Vrati samo JSON objekt {ime: recenica}.\n"
        + json.dumps(ulaz, ensure_ascii=False))
    tijelo = json.dumps({
        "model": DOKAZ_MODEL, "stream": False, "format": "json",
        "think": False,
        "options": {"temperature": 0, "num_predict": 2000},
        "messages": [{"role": "user", "content": poruka}],
    }).encode("utf-8")
    zahtjev = urllib.request.Request(
        OLLAMA_URL.rstrip("/") + "/api/chat", data=tijelo,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(zahtjev, timeout=timeout) as odgovor:
            podaci = json.loads(odgovor.read().decode("utf-8"))
        tekst = (podaci.get("message") or {}).get("content") or ""
        rez = json.loads(tekst)
        return {str(k): str(v).strip()[:600]
                for k, v in rez.items() if str(v).strip()}
    except Exception:
        # Model nije dao dokaz: predložak dokaza, bez pauze/retryja.
        return {}


def dokazi_za_nalaze(conn, nalazi):
    """{ime: (tekst_dokaza, model)}; isti signali dijele dokaz iz
    baze, novi pise lokalni model, pricuva je predlozak."""
    dokazi, za_model = {}, []
    for n in nalazi:
        potpis = _potpis_signala(n)
        n["_potpis"] = potpis
        red = None
        try:
            red = conn.execute(
                "SELECT cdt.evidence_text, cdt.evidence_model "
                "FROM crawling_domain_technology cdt "
                "JOIN technology t ON t.id = cdt.technology_id "
                "WHERE t.name = %s AND cdt.evidence_text IS NOT NULL "
                "AND cdt.signals_jsonb = %s::jsonb LIMIT 1",
                (n["name"], json.dumps(n.get("signals") or []))).fetchone()
        except Exception:
            red = None
        kljuc = (n["name"], json.dumps(n.get("signals") or []),
                 n.get("version"))
        if red and red["evidence_text"]:
            dokazi[kljuc] = (red["evidence_text"],
                             red["evidence_model"])
        else:
            za_model.append(n)
    if za_model:
        model_rez = _model_dokazi(za_model)
        for n in za_model:
            kljuc = (n["name"], json.dumps(n.get("signals") or []),
                     n.get("version"))
            tekst = model_rez.get(n["name"])
            if tekst:
                dokazi[kljuc] = (tekst, DOKAZ_MODEL)
            else:
                dokazi[kljuc] = (sazetak_dokaza(n), None)
    return dokazi


def upisi_tehnologiju(conn, nalaz):
    """Upsert u sifrarnik technology; vraca id."""
    red = conn.execute(
        """INSERT INTO technology
           (code, name, category_code, category_hr, category_en,
            website, description_en, source)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
           ON CONFLICT (code) DO UPDATE SET
               name = EXCLUDED.name,
               category_code = EXCLUDED.category_code,
               category_hr = EXCLUDED.category_hr,
               category_en = EXCLUDED.category_en,
               website = COALESCE(EXCLUDED.website, technology.website),
               description_en = COALESCE(EXCLUDED.description_en,
                                         technology.description_en),
               updated_at = CURRENT_TIMESTAMP
           RETURNING id""",
        (kod_tehnologije(nalaz["name"]), nalaz["name"],
         kod_tehnologije(nalaz.get("category") or ""),
         nalaz.get("category_hr") or nalaz.get("category"),
         nalaz.get("category"), nalaz.get("website"),
         nalaz.get("description"),
         nalaz.get("source") or "vlastita-detekcija")).fetchone()
    return red["id"]



def mete(conn, limit=0):
    """Završene domene pobiranja s uključenim tehnologijama, neprovjerene
    nakon završetka domene. Pauzirano/nacrt se ne obrađuje."""
    sql = """SELECT cd.id AS crawling_domain_id, cd.crawling_id,
                    cd.realurl, cd.cookies_jsonb,
                    cd.server_header, cd.response_headers_jsonb
             FROM crawling_domain cd
             JOIN crawling c ON c.id = cd.crawling_id
                  AND c.job_technologies
                  AND c.status NOT IN ('paused','draft')
             WHERE cd.status = 'done'
               AND (cd.technologies_checked_at IS NULL
                    OR cd.technologies_checked_at < cd.enddate)
             ORDER BY cd.crawling_id, cd.id"""
    if limit:
        sql += f" LIMIT {int(limit)}"
    return conn.execute(sql).fetchall()


def pobiranje_obradivo(conn, crawling_id):
    red = conn.execute(
        "SELECT status, job_technologies FROM crawling WHERE id = %s",
        (crawling_id,)).fetchone()
    return bool(red and red["job_technologies"]
                and red["status"] not in ("paused", "draft"))


def pripremi_nalaze(conn, meta):
    cd_id = meta["crawling_domain_id"]
    stranica = conn.execute(
        """SELECT id, html_local_path FROM page
           WHERE crawling_domain_id = %s AND status_code = 200
             AND html_local_path IS NOT NULL
           ORDER BY level, id LIMIT 1""", (cd_id,)).fetchone()
    html = ""
    if stranica and stranica["html_local_path"]:
        try:
            with open(stranica["html_local_path"], encoding="utf-8",
                      errors="ignore") as f:
                html = f.read(2_000_000)
        except OSError:
            html = ""
    # samo naslovnica: resursi te stranice, ne cijele domene
    resursi = []
    if stranica:
        resursi = [r["resource_url"] for r in conn.execute(
            "SELECT DISTINCT resource_url FROM page_resource "
            "WHERE page_id = %s", (stranica["id"],)).fetchall()]
    zaglavlja = meta.get("response_headers_jsonb") or {}
    if isinstance(zaglavlja, str):
        try:
            zaglavlja = json.loads(zaglavlja)
        except ValueError:
            zaglavlja = {}
    kolacici = meta.get("cookies_jsonb") or {}
    if isinstance(kolacici, str):
        try:
            kolacici = json.loads(kolacici)
        except ValueError:
            kolacici = {}
    nalazi = spoji_nalaze(
        detektiraj(html, resursi, zaglavlja,
                   meta.get("server_header") or ""),
        detektiraj_otisci(html, resursi, zaglavlja, kolacici,
                          meta.get("realurl") or ""))
    return nalazi


def upisi_nalaze(conn, meta, nalazi, dokazi):
    cd_id = meta["crawling_domain_id"]
    conn.execute("DELETE FROM domain_technology "
                 "WHERE crawling_domain_id = %s", (cd_id,))
    conn.execute("DELETE FROM crawling_domain_technology "
                 "WHERE crawling_domain_id = %s", (cd_id,))
    for n in nalazi:
        tehnologija_id = upisi_tehnologiju(conn, n)
        kljuc = (n["name"], json.dumps(n.get("signals") or []),
                 n.get("version"))
        dokaz, model = dokazi.get(kljuc, (sazetak_dokaza(n), None))
        conn.execute(
            """INSERT INTO crawling_domain_technology
               (crawling_domain_id, technology_id, version,
                confidence_score, signals_jsonb, evidence_text,
                evidence_model, tool_source)
               VALUES (%s,%s,%s,%s,%s::jsonb,%s,%s,%s)
               ON CONFLICT (crawling_domain_id, technology_id)
               DO UPDATE SET version = EXCLUDED.version,
                   confidence_score = EXCLUDED.confidence_score,
                   signals_jsonb = EXCLUDED.signals_jsonb,
                   evidence_text = EXCLUDED.evidence_text,
                   evidence_model = EXCLUDED.evidence_model,
                   tool_source = EXCLUDED.tool_source,
                   detected_at = CURRENT_TIMESTAMP""",
            (cd_id, tehnologija_id, n.get("version"),
             n.get("confidence") or 100,
             json.dumps(n.get("signals") or []), dokaz, model,
             n.get("source") or "vlastita-detekcija"))
        conn.execute(
            """INSERT INTO domain_technology
               (crawling_domain_id, technology_name, category_name,
                version, confidence_score)
               VALUES (%s,%s,%s,%s,%s)
               ON CONFLICT (crawling_domain_id, technology_name)
               DO UPDATE SET category_name = EXCLUDED.category_name,
                   version = EXCLUDED.version,
                   confidence_score = EXCLUDED.confidence_score,
                   detected_at = CURRENT_TIMESTAMP""",
            (cd_id, n["name"], n["category"], n.get("version"),
             n.get("confidence") or 100))
    conn.execute("UPDATE crawling_domain SET "
                 "technologies_checked_at = CURRENT_TIMESTAMP, "
                 "technologies_error = NULL WHERE id = %s", (cd_id,))
    return nalazi


def obradi_batch(limit=50):
    import psycopg
    from psycopg.rows import dict_row
    obradjeno = 0
    with psycopg.connect(DB, row_factory=dict_row) as conn:
        for meta in mete(conn, limit):
            if not pobiranje_obradivo(conn, meta["crawling_id"]):
                continue
            try:
                nalazi = pripremi_nalaze(conn, meta)
                dokazi = dokazi_za_nalaze(conn, nalazi)
                upisi_nalaze(conn, meta, nalazi, dokazi)
                conn.commit()
            except Exception as e:
                # Završna greška ovog pobiranja (ADR 0105): zapiši i
                # idi dalje, bez ponovnog pokušaja u sljedećem ciklusu.
                conn.rollback()
                try:
                    conn.execute(
                        "UPDATE crawling_domain SET "
                        "technologies_checked_at = CURRENT_TIMESTAMP, "
                        "technologies_error = %s WHERE id = %s",
                        (str(e)[:500], meta["crawling_domain_id"]))
                    conn.commit()
                except Exception:
                    conn.rollback()
                print(f"domena {meta['crawling_domain_id']}: "
                      f"greška tehnologija zapisana: {e}", flush=True)
                continue
            obradjeno += 1
            print(f"domena {meta['crawling_domain_id']}: "
                  f"{[n['name'] for n in nalazi]}", flush=True)
    return obradjeno


def analiziraj_domena(conn, meta):
    nalazi = pripremi_nalaze(conn, meta)
    return upisi_nalaze(conn, meta, nalazi,
                        dokazi_za_nalaze(conn, nalazi))


def run_trajan(limit=50, poll_s=30, max_ciklusa=None, spavaj=time.sleep,
               obradi=None):
    """Trajni worker (ADR 0033): pun batch odmah nastavlja, inače spava."""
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
    ap = argparse.ArgumentParser(description="Tehnologije po pobiranju")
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
