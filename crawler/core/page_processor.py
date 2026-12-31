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
from utils.dohvat import dohvati, sha256, spremi_content_addressed
from utils.html_tools import parse_html
from utils.http_tools import parse_http_date
from utils.url_tools import (is_actual_subdomain, is_internal_link,
                             je_datoteka, normalize_url)

_CHARSET = re.compile(rb"charset=[\"']?([\w-]+)", re.I)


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
        odg = dohvati(page_url, ctx["user_agent"], ctx["settings"].timeout_s,
                      ctx["settings"].max_file_bytes)
    except Exception as e:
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
        cur.execute("UPDATE crawling_domain SET realurl = %s WHERE id = %s",
                    (final_url, cd_id))

    if "text/html" not in odg.content_type.lower() and odg.status == 200:
        # URL stranice zapravo je datoteka/dokument: spremi kao resurs
        cur.execute(
            "UPDATE page SET is_crawled = TRUE, robots_allowed = TRUE, "
            "status_code = %s, content_type = %s, final_url = %s, "
            "remarks = 'Moved to page_resource', timestamp = CURRENT_TIMESTAMP "
            "WHERE id = %s", (odg.status, odg.content_type, final_url, page_id))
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
    tekst = anonimiziraj(parsirano.text)
    naslov = anonimiziraj(parsirano.title) or None
    opis = anonimiziraj(parsirano.meta_description) or None
    izmijenjeno = parse_http_date(odg.headers)

    # Duplikat sadržaja u istom valu: zabilježi, ne širi stablo
    cur.execute(
        "SELECT id FROM page WHERE crawling_domain_id = %s "
        "AND page_hash_sha256 = %s AND is_crawled = TRUE AND id <> %s LIMIT 1",
        (cd_id, otisak, page_id))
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
         f"Duplicate content of page ID {duplikat[0]}" if duplikat else None,
         page_id))
    statistika["stranice"] += 1
    if odg.status == 200:
        statistika["stranice_ok"] += 1
    if duplikat or odg.status != 200:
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

    # Poveznice
    for href, tekst_poveznice in parsirano.links:
        if not href or href.strip().lower().startswith(
                ("javascript:", "mailto:", "tel:", "#")):
            continue
        puni = normalize_url(urljoin(final_url, href.strip()))
        parsed = urlparse(puni)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            continue

        if je_datoteka(puni):
            # Dokument/datoteka: uvijek preuzmi, bez obzira na razinu i domenu
            if puni not in vidjeni:
                vidjeni.add(puni)
                process_and_save_resource(
                    conn, cur, cd_id, page_id, puni, "a", ctx["etika"],
                    ctx["settings"], ctx["user_agent"], statistika)
                conn.commit()
            continue

        if is_internal_link(parsed.netloc, ctx["base_domain"], ctx["root_domain"]):
            if is_actual_subdomain(parsed.netloc, ctx["base_domain"],
                                   ctx["root_domain"]):
                seed = f"{parsed.scheme}://{parsed.netloc}"
                cur.execute(
                    "SELECT id FROM crawling_domain WHERE crawling_id = %s "
                    "AND realurl IN (%s, %s)",
                    (ctx["crawling_id"], seed, seed + "/"))
                if not cur.fetchone():
                    naslijedjeno = postavke_poddomene(ctx)
                    cur.execute(
                        "INSERT INTO crawling_domain (domain_history_id, "
                        "crawling_id, realurl, is_subdomain, domain_type, tld, "
                        "status, source, priority, category_id) VALUES "
                        "(%s,%s,%s,TRUE,%s,%s,'queued','poddomena',%s,"
                        "COALESCE(%s::int, (SELECT id FROM domain_category "
                        "WHERE code='nepoznata')))",
                        (ctx["domain_history_id"], ctx["crawling_id"], seed,
                         naslijedjeno["domain_type"], naslijedjeno["tld"],
                         naslijedjeno["priority"],
                         naslijedjeno["category_id"]))
                    statistika["poddomene_u_red"] += 1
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
