"""Obrada jedne HTML stranice: dohvat, sirovi HTML na disk, metapodaci,
anonimizirani tekst, resursi/dokumenti i poveznice.

Pravila vlasnika:
- sirovi HTML uvijek na disk (content-addressed po SHA-256),
- dokumenti se preuzimaju bez obzira na razinu pobiranja,
- robots.txt + razmak po hostu + anonimizacija prije pohrane teksta.
"""
import re
from urllib.parse import urljoin, urlparse

from core.resource_handler import _upisi_chunkove, process_and_save_resource
from utils.anonimizator import anonimiziraj
from utils.dokumenti import dekodiraj_tekst, popravi_mojibake
from utils.dohvat import (dohvati, dohvati_s_fallbackom,
                          je_prolazna_dns_greska, sha256,
                          spremi_content_addressed)
from utils.html_tools import parse_html
from utils.http_tools import parse_http_date
from utils.aliasi import (aliasi_iz_pocetne, cisti_host,
                          je_kandidat_za_provjeru, normalizirani_host,
                          potvrdjen_alias)
from utils.url_tools import (is_actual_subdomain, is_internal_link,
                             je_datoteka, normalize_url)

_CHARSET = re.compile(rb"charset=[\"']?([\w-]+)", re.I)


class ProlaznaDnsGreska(Exception):
    """Prolazni DNS pad stranice: motor odgađa cijelu domenu na
    kraj reda (ADR 0122), stranica ostaje nepobrana za sljedeći
    pokušaj. Ostale greške dohvata završne su (ADR 0105)."""

    def __init__(self, page_id, page_url, greska):
        super().__init__(str(greska))
        self.page_id = page_id
        self.page_url = page_url
        self.greska = greska


def postavke_poddomene(ctx):
    """Postavke koje otkrivena poddomena nasljeđuje od roditeljske domene
    istog pobiranja (ADR 0039): prioritet, kategorija, tip domene i TLD.
    Vrste poslova postavljene su na razini pobiranja, pa poddomena dobiva
    iste vrste, razine i opsege kao domena."""
    return {
        "priority": ctx.get("priority") or 0,
        "category_id": ctx.get("category_id"),
        "domain_type": ctx.get("domain_type") or "free_hr",
        "tld": ctx.get("tld") or "hr",
    }


def _stvori_poddomenu(cur, ctx, host, statistika):
    """Otkrivena poddomena (i poddomena aliasa) ulazi u red istog
    pobiranja s naslijeđenim postavkama (ADR 0039/0040)."""
    host = normalizirani_host(host)
    seed = f"https://{host}"
    # Normalizacija bez www (ADR 0065): posao za isti host (s www ili
    # bez) ili za poznati alias ne stvara se dvaput u istom pobiranju.
    cur.execute(
        "SELECT id FROM crawling_domain WHERE crawling_id = %s "
        "AND normalized_host = %s AND alias_of_id IS NULL "
        "UNION SELECT crawling_domain_id FROM crawling_domain_alias "
        "WHERE crawling_id = %s AND alias_domain = %s LIMIT 1",
        (ctx["crawling_id"], host, ctx["crawling_id"], host))
    if cur.fetchone():
        return False
    naslijedjeno = postavke_poddomene(ctx)
    cur.execute(
        "INSERT INTO crawling_domain (domain_history_id, "
        "crawling_id, realurl, normalized_host, is_subdomain, "
        "domain_type, tld, status, source, priority, category_id) "
        "VALUES (%s,%s,%s,%s,TRUE,%s,%s,'queued','poddomena',%s,"
        "COALESCE(%s::int, (SELECT id FROM domain_category "
        "WHERE code='nepoznata'))) "
        "ON CONFLICT (crawling_id, normalized_host) "
        "WHERE alias_of_id IS NULL AND normalized_host IS NOT NULL "
        "DO NOTHING RETURNING id",
        (ctx["domain_history_id"], ctx["crawling_id"], seed, host,
         naslijedjeno["domain_type"], naslijedjeno["tld"],
         naslijedjeno["priority"], naslijedjeno["category_id"]))
    if not cur.fetchone():
        return False
    statistika["poddomene_u_red"] += 1
    return True


def _spoji_alias_poslove(cur, ctx, alias):
    """Spajanje poslova aliasa u istom pobiranju (ADR 0065): ako uz
    ovaj posao postoji i posao za alias (ili za cilj aliasa), drugi
    se označava alias_of_id i preskače — ista domena ne pobire se
    dvaput, bez obzira ima li www ili nema. Čuvar je gotov posao,
    inače ovaj (tekući), inače najstariji."""
    cur.execute(
        "SELECT id, status FROM crawling_domain WHERE crawling_id = %s "
        "AND alias_of_id IS NULL AND id <> %s AND normalized_host IN "
        "(%s, %s, %s) ORDER BY CASE status WHEN 'done' THEN 0 "
        "WHEN 'running' THEN 1 ELSE 2 END, id",
        (ctx["crawling_id"], ctx["crawling_domain_id"],
         normalizirani_host(alias), normalizirani_host(ctx["root_domain"]),
         normalizirani_host(ctx["base_domain"])))
    drugi = cur.fetchall()
    if not drugi:
        return False
    cur.execute("SELECT status FROM crawling_domain WHERE id = %s",
                (ctx["crawling_domain_id"],))
    moj_status = cur.fetchone()[0]
    # Gotov drugi posao je čuvar; ovaj tekući se spaja u njega.
    if drugi[0][1] == "done" and moj_status != "done":
        cuvar, gubitnici = drugi[0][0], [(ctx["crawling_domain_id"], moj_status)]
        gubitnici += drugi[1:]
        ctx["alias_spojen"] = True
    else:
        cuvar, gubitnici = ctx["crawling_domain_id"], drugi
    for posao_id, status in gubitnici:
        cur.execute(
            "UPDATE crawling_domain SET alias_of_id = %s, "
            "status = CASE WHEN status = 'done' THEN 'done' "
            "ELSE 'skipped' END, locked_by = NULL, locked_at = NULL, "
            "remarks = %s WHERE id = %s",
            (cuvar, f"Alias of crawling_domain {cuvar} ({alias})",
             posao_id))
    return True


def _zabiljezi_alias(cur, ctx, alias, izvor, canonical_url, statistika):
    """Zabilježi alias domene i promoviraj već viđene vanjske
    poveznice na njegove poddomene u poslove istog pobiranja."""
    if alias in ctx.setdefault("aliasi", set()):
        return False
    ctx["aliasi"].add(alias)
    cur.execute(
        "INSERT INTO crawling_domain_alias (crawling_id, "
        "crawling_domain_id, alias_domain, izvor, canonical_url) "
        "VALUES (%s,%s,%s,%s,%s) ON CONFLICT (crawling_id, alias_domain) "
        "DO NOTHING",
        (ctx["crawling_id"], ctx["crawling_domain_id"], alias, izvor,
         canonical_url))
    statistika["aliasi"] = statistika.get("aliasi", 0) + 1
    _spoji_alias_poslove(cur, ctx, alias)
    cur.execute(
        "SELECT DISTINCT el.external_domain FROM external_link el "
        "JOIN page pg ON pg.id = el.page_id "
        "WHERE pg.crawling_domain_id = %s AND el.external_domain LIKE %s",
        (ctx["crawling_domain_id"], "%." + alias))
    for (host,) in cur.fetchall():
        host = cisti_host(host)
        if host != alias and host.endswith("." + alias):
            _stvori_poddomenu(cur, ctx, host, statistika)
    return True


def _provjeri_kandidata_aliasa(conn, cur, ctx, host, statistika):
    """Korijenska .hr poveznica (www.ffos.hr): dohvati je jednom po
    pobiranju i potvrdi alias konačnim URL-om, canonicalom ili
    hashom sadržaja početne stranice (ADR 0040)."""
    provjereni = ctx.setdefault("alias_kandidati_provjereni", set())
    if host in provjereni:
        return host in ctx.get("aliasi", set())
    provjereni.add(host)
    url = f"https://www.{host}/"
    if not ctx["etika"].smije_pobirati(url):
        return False
    ctx["etika"].cekaj_red(url)
    try:
        odg = dohvati(url, ctx["user_agent"], ctx["settings"].timeout_s,
                      ctx["settings"].max_file_bytes)
    except Exception:
        return False
    canonical = ""
    if odg.sadrzaj and "text/html" in odg.content_type.lower():
        canonical = parse_html(
            _dekodiraj(odg.sadrzaj, odg.content_type)).canonical
        if canonical:
            canonical = normalize_url(urljoin(odg.final_url or url, canonical))
    if potvrdjen_alias(ctx["root_domain"], ctx["base_domain"],
                       odg.final_url, canonical,
                       sha256(odg.sadrzaj) if odg.sadrzaj else None,
                       ctx.get("otisak_pocetne")):
        _zabiljezi_alias(cur, ctx, host, "preusmjeravanje",
                         canonical or odg.final_url, statistika)
        conn.commit()
        return True
    return False


def _dekodiraj(sadrzaj: bytes, content_type: str) -> str:
    m = re.search(r"charset=([\w-]+)", content_type or "", re.I)
    if not m:
        m2 = _CHARSET.search(sadrzaj[:4096])
        kodiranje = m2.group(1).decode("ascii", "ignore") if m2 else "utf-8"
    else:
        kodiranje = m.group(1)
    try:
        tekst = sadrzaj.decode(kodiranje)
    except (LookupError, UnicodeDecodeError):
        # deklarirani charset laze (cesto utf-8 nad cp1250/iso-8859-2)
        tekst = dekodiraj_tekst(sadrzaj)
    return popravi_mojibake(tekst)[0]


def _napomena_stranice(odg, duplikat):
    """Napomena uz stranicu: duplikat, bot zaštita ili fallback
    preglednikom (ADR 0090) — nalaz se zabilježi i ide se dalje."""
    dijelovi = []
    if duplikat:
        dijelovi.append(f"Duplicate content of page ID {duplikat[0]}")
    if getattr(odg, "bot_zastita", False):
        dijelovi.append(
            "Bot zaštita (JS provjera, npr. Cloudflare challenge): "
            "stranica nije pobrana; nije pravo pristupa — vlasnik "
            "mrežnog mjesta može dopustiti PRAPROD crawler")
    elif getattr(odg, "nacin", "http") == "preglednik":
        dijelovi.append(
            "Bot zaštita: dohvaćeno pravim preglednikom (fallback, "
            "ADR 0090)")
    return "; ".join(dijelovi) or None


def crawl_single_page(conn, cur, ctx, page_id, page_url, level, statistika):
    """ctx: dict s crawling_domain_id, crawling_id, domain_history_id,
    base_domain, root_domain, max_level, etika, settings, user_agent."""
    cd_id = ctx["crawling_domain_id"]
    if not ctx["etika"].smije_pobirati(page_url):
        cur.execute(
            "UPDATE page SET is_crawled = TRUE, robots_allowed = FALSE, "
            "remarks = 'Blocked by robots.txt', timestamp = CURRENT_TIMESTAMP "
            "WHERE id = %s", (page_id,))
        conn.commit()
        statistika["robots_blokirano"] += 1
        return

    ctx["etika"].cekaj_red(page_url)
    try:
        # Bot zaštita (403 Cloudflare challenge): fallback pravim
        # preglednikom s poštenim User-Agentom (ADR 0090).
        odg = dohvati_s_fallbackom(
            page_url, ctx["user_agent"], ctx["settings"].timeout_s,
            ctx["settings"].max_file_bytes)
    except Exception as e:
        if je_prolazna_dns_greska(e):
            # ADR 0122: prolazni DNS pad ne završava stranicu ni
            # domenu; motor domenu odgađa na kraj reda (najviše
            # 3 pokušaja u 15 minuta), pa se poddomene ne gube.
            statistika["greske"] += 1
            raise ProlaznaDnsGreska(page_id, page_url, e) from e
        cur.execute(
            "UPDATE page SET is_crawled = TRUE, robots_allowed = TRUE, "
            "status_code = 999, remarks = %s, timestamp = CURRENT_TIMESTAMP "
            "WHERE id = %s", (f"Failed: {str(e)[:200]}", page_id))
        conn.commit()
        statistika["greske"] += 1
        return

    final_url = normalize_url(odg.final_url or page_url)
    # Konačni URL nakon preusmjeravanja određuje host početne stranice vala
    if level == 1:
        ctx["base_domain"] = urlparse(final_url).netloc
        # Konačni host normaliziran bez www; ako takav posao već
        # postoji u pobiranju, spajanje rješava _zabiljezi_alias pa
        # se normalized_host ne prepisuje u duplikat (ADR 0065).
        cur.execute(
            "SELECT id FROM crawling_domain WHERE crawling_id = %s "
            "AND id <> %s AND alias_of_id IS NULL "
            "AND normalized_host = %s LIMIT 1",
            (ctx["crawling_id"], cd_id, normalizirani_host(final_url)))
        if cur.fetchone():
            cur.execute(
                "UPDATE crawling_domain SET realurl = %s WHERE id = %s",
                (final_url, cd_id))
        else:
            cur.execute(
                "UPDATE crawling_domain SET realurl = %s, "
                "normalized_host = %s WHERE id = %s",
                (final_url, normalizirani_host(final_url), cd_id))

    if "text/html" not in odg.content_type.lower() and odg.status == 200:
        # URL stranice zapravo je datoteka/dokument: spremi kao resurs
        cur.execute(
            "UPDATE page SET is_crawled = TRUE, robots_allowed = TRUE, "
            "status_code = %s, content_type = %s, final_url = %s, "
            "remarks = 'Moved to page_resource', timestamp = CURRENT_TIMESTAMP "
            "WHERE id = %s", (odg.status, odg.content_type, final_url, page_id))
        if not (ctx.get("last_level_subdomains_only")
                and level >= ctx["max_level"]):
            process_and_save_resource(
                conn, cur, cd_id, page_id, page_url, "a", ctx["etika"],
                ctx["settings"], ctx["user_agent"], statistika)
        conn.commit()
        statistika["stranice"] += 1
        return

    html = _dekodiraj(odg.sadrzaj, odg.content_type)
    putanja, otisak, novo = (None, sha256(odg.sadrzaj), False)
    if odg.sadrzaj:
        putanja, otisak, novo = spremi_content_addressed(
            ctx["settings"].data_dir, "html", odg.sadrzaj, "html")
        if novo:
            statistika["disk_novi_bajtovi"] += len(odg.sadrzaj)

    parsirano = parse_html(html)
    if level == 1:
        ctx["otisak_pocetne"] = otisak
        canonical = (normalize_url(urljoin(final_url, parsirano.canonical))
                     if parsirano.canonical else "")
        for alias, izvor in aliasi_iz_pocetne(
                ctx["root_domain"], ctx["base_domain"], final_url,
                canonical).items():
            _zabiljezi_alias(cur, ctx, alias, izvor,
                             canonical or final_url, statistika)
        if ctx.get("alias_spojen"):
            # Ovaj posao je alias već gotovog posla: ne širi stablo.
            cur.execute(
                "UPDATE page SET is_crawled = TRUE, robots_allowed = TRUE, "
                "status_code = %s, content_type = %s, final_url = %s, "
                "page_hash_sha256 = %s, remarks = %s, "
                "timestamp = CURRENT_TIMESTAMP WHERE id = %s",
                (odg.status, odg.content_type, final_url, otisak,
                 "Alias duplicate, merged (ADR 0065)", page_id))
            conn.commit()
            statistika["stranice"] += 1
            return
    tekst = anonimiziraj(parsirano.text)
    naslov = anonimiziraj(parsirano.title) or None
    opis = anonimiziraj(parsirano.meta_description) or None
    izmijenjeno = parse_http_date(odg.headers)

    # Duplikat sadržaja u istom pobiranju (i preko aliasa/poddomene):
    # isti hash ili isti konačni URL ne pobire se dvaput (ADR 0040)
    cur.execute(
        "SELECT pg.id FROM page pg JOIN crawling_domain cd "
        "ON cd.id = pg.crawling_domain_id WHERE cd.crawling_id = %s "
        "AND (pg.page_hash_sha256 = %s OR pg.final_url = %s) "
        "AND pg.is_crawled = TRUE AND pg.id <> %s LIMIT 1",
        (ctx["crawling_id"], otisak, final_url, page_id))
    duplikat = cur.fetchone()

    cur.execute(
        "UPDATE page SET is_crawled = TRUE, robots_allowed = TRUE, "
        "status_code = %s, content_type = %s, final_url = %s, title = %s, "
        "meta_description = %s, lang = %s, textcontent = %s, "
        "textcontent_clean = %s, gdpr_anonymized = TRUE, "
        "html_dom_element_count = %s, page_hash_sha256 = %s, "
        "text_hash_sha256 = %s, inline_js_bytes = %s, inline_css_bytes = %s, "
        "html_local_path = %s, html_bytes = %s, content_modified_at = %s, "
        "remarks = %s, timestamp = CURRENT_TIMESTAMP WHERE id = %s",
        (odg.status, odg.content_type, final_url, naslov, opis,
         parsirano.lang or None, tekst, tekst, parsirano.dom_count, otisak,
         sha256(tekst.encode("utf-8")) if tekst else None,
         parsirano.inline_js_bytes, parsirano.inline_css_bytes, putanja,
         len(odg.sadrzaj), izmijenjeno,
         _napomena_stranice(odg, duplikat),
         page_id))
    statistika["stranice"] += 1
    if odg.status == 200:
        statistika["stranice_ok"] += 1
    if duplikat or odg.status != 200:
        conn.commit()
        return

    if ctx.get("last_level_subdomains_only") and level >= ctx["max_level"]:
        # Zadnja razina samo trazenje poddomena (ADR 0130): stranica
        # se dohvaca i poveznice parsiraju samo za otkrivanje novih
        # poddomena; bez chunkova, resursa, dokumenata i poslova po
        # stranici na toj razini. Iskljucena opcija = kao do sada.
        for href, _tekst_poveznice in parsirano.links:
            if not href or href.strip().lower().startswith(
                    ("javascript:", "mailto:", "tel:", "#")):
                continue
            puni = normalize_url(urljoin(final_url, href.strip()))
            parsed = urlparse(puni)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                continue
            if je_datoteka(puni):
                continue
            aliasi = ctx.get("aliasi", set())
            if not is_internal_link(parsed.netloc, ctx["base_domain"],
                                    ctx["root_domain"], aliasi):
                kandidat = cisti_host(parsed.netloc)
                if je_kandidat_za_provjeru(kandidat, ctx["root_domain"],
                                           ctx["base_domain"], aliasi):
                    _provjeri_kandidata_aliasa(conn, cur, ctx, kandidat,
                                               statistika)
                    aliasi = ctx.get("aliasi", set())
            if is_internal_link(parsed.netloc, ctx["base_domain"],
                                ctx["root_domain"], aliasi) and \
                    is_actual_subdomain(parsed.netloc, ctx["base_domain"],
                                        ctx["root_domain"], aliasi):
                _stvori_poddomenu(cur, ctx, cisti_host(parsed.netloc),
                                  statistika)
        conn.commit()
        return

    if tekst:
        statistika["chunkovi"] += _upisi_chunkove(cur, tekst, page_id=page_id)
    conn.commit()  # stranica je vidljiva odmah, resursi idu jedan po jedan

    # Resursi stranice (slike, skripte, stilovi...) uvijek na disk
    vidjeni = set()
    for sirovi_url, oznaka in parsirano.resources:
        if not sirovi_url or sirovi_url.strip().lower().startswith(
                ("data:", "javascript:", "mailto:", "tel:")):
            continue
        puni = normalize_url(urljoin(final_url, sirovi_url.strip()))
        if urlparse(puni).scheme not in ("http", "https") or puni in vidjeni:
            continue
        vidjeni.add(puni)
        process_and_save_resource(
            conn, cur, cd_id, page_id, puni, oznaka, ctx["etika"],
            ctx["settings"], ctx["user_agent"], statistika)
        conn.commit()

    # Poveznice: svaka poveznica na stranici bilježi se u page_link
    # (ADR 0113) s brojem pojavljivanja, pa panel Poveznice pokazuje
    # duplikate jednom uz broj. Ponovna obrada iste stranice kreće
    # od nule da se pojavljivanja ne udvostruče.
    cur.execute("DELETE FROM page_link WHERE page_id = %s", (page_id,))
    for href, tekst_poveznice in parsirano.links:
        if not href or href.strip().lower().startswith(
                ("javascript:", "mailto:", "tel:", "#")):
            continue
        puni = normalize_url(urljoin(final_url, href.strip()))
        parsed = urlparse(puni)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            continue
        cur.execute(
            "INSERT INTO page_link (page_id, target_url, target_host, "
            "link_text, occurrences) VALUES (%s,%s,%s,%s,1) "
            "ON CONFLICT (page_id, target_url) DO UPDATE SET "
            "occurrences = page_link.occurrences + 1, "
            "link_text = COALESCE(page_link.link_text, "
            "EXCLUDED.link_text)",
            (page_id, puni, parsed.netloc.lower(),
             anonimiziraj(tekst_poveznice) or None))

        if je_datoteka(puni):
            # Dokument/datoteka: uvijek preuzmi, bez obzira na razinu i domenu
            if puni not in vidjeni:
                vidjeni.add(puni)
                process_and_save_resource(
                    conn, cur, cd_id, page_id, puni, "a", ctx["etika"],
                    ctx["settings"], ctx["user_agent"], statistika)
                conn.commit()
            continue

        aliasi = ctx.get("aliasi", set())
        if not is_internal_link(parsed.netloc, ctx["base_domain"],
                                ctx["root_domain"], aliasi):
            kandidat = cisti_host(parsed.netloc)
            if je_kandidat_za_provjeru(kandidat, ctx["root_domain"],
                                       ctx["base_domain"], aliasi):
                _provjeri_kandidata_aliasa(conn, cur, ctx, kandidat,
                                           statistika)
                aliasi = ctx.get("aliasi", set())
        if is_internal_link(parsed.netloc, ctx["base_domain"],
                            ctx["root_domain"], aliasi):
            if is_actual_subdomain(parsed.netloc, ctx["base_domain"],
                                   ctx["root_domain"], aliasi):
                _stvori_poddomenu(cur, ctx, cisti_host(parsed.netloc),
                                  statistika)
                continue
            if level >= ctx["max_level"]:
                continue  # stranice izvan razine se ne pobiraju (dokumenti da)
            cur.execute(
                "INSERT INTO page (crawling_domain_id, url, parent_id, level, "
                "is_crawled) VALUES (%s,%s,%s,%s,FALSE) "
                "ON CONFLICT (crawling_domain_id, url) DO NOTHING",
                (cd_id, puni, page_id, level + 1))
        else:
            cur.execute(
                "INSERT INTO external_link (page_id, external_domain, "
                "external_url, link_text, is_subdomain, content_modified_at) "
                "VALUES (%s,%s,%s,%s,FALSE,%s) "
                "ON CONFLICT (page_id, external_url) DO NOTHING",
                (page_id, parsed.netloc.lower(), puni,
                 anonimiziraj(tekst_poveznice) or None, izmijenjeno))
            statistika["vanjske_poveznice"] += 1
    conn.commit()
