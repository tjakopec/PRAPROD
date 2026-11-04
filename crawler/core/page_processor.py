import datetime
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

from core.resource_handler import process_and_save_resource
from utils.url_tools import normalize_url, is_internal_link, is_actual_subdomain
from utils.hashing import compute_sha256
from utils.html_tools import clean_html_text
from utils.http_tools import parse_http_date

def crawl_single_page(conn, cursor, crawling_domain_id, crawling_id, domain_history_id, page_record_id, current_url, parent_level, base_domain, root_domain, session, user_agent, max_level):
    headers = {"User-Agent": user_agent}
    try:
        response = session.get(current_url, headers=headers, timeout=10)
        status_code = response.status_code
        content_type = response.headers.get("Content-Type", "")
        html_content = response.text
        response_headers_dict = dict(response.headers)
    except Exception as e:
        print(f"[-] Neuspješan dohvat za {current_url}: {e}")
        cursor.execute("UPDATE page SET is_crawled = TRUE, status_code = 999 WHERE id = %s;", (page_record_id,))
        conn.commit()
        return

    soup = BeautifulSoup(html_content, "html.parser")

    # SLOJ 2: CANONICAL VALIDACIJA
    canonical_tag = soup.find("link", rel="canonical")
    if canonical_tag and canonical_tag.get("href"):
        canonical_url = normalize_url(urljoin(current_url, canonical_tag["href"]))
        if canonical_url != current_url:
            print(f"  [CANONICAL] Preskačem rekurziju. URL je alias za primarni izvor: {canonical_url}")
            cursor.execute("""
                UPDATE page 
                SET is_crawled = TRUE, status_code = 301, content_type = %s, remarks = %s, timestamp = CURRENT_TIMESTAMP
                WHERE id = %s;
            """, (content_type, f"SEO Canonical alias to {canonical_url}", page_record_id))
            conn.commit()
            return

    # SLOJ 1: SHA-256 STOP-FILTER
    page_hash = compute_sha256(html_content)
    cursor.execute("""
        SELECT id, url FROM page 
        WHERE crawling_domain_id = %s AND page_hash_sha256 = %s AND is_crawled = TRUE LIMIT 1;
    """, (crawling_domain_id, page_hash))
    duplicate_content_record = cursor.fetchone()

    if duplicate_content_record:
        dup_id, dup_url = duplicate_content_record
        print(f"  [STOP-FILTER] Sadržaj je 100% identičan već obrađenoj stranici ID {dup_id} ({dup_url}). Zaustavljam stablo.")
        cursor.execute("""
            UPDATE page 
            SET is_crawled = TRUE, status_code = %s, content_type = %s, page_hash_sha256 = %s, remarks = %s, timestamp = CURRENT_TIMESTAMP
            WHERE id = %s;
        """, (status_code, content_type, page_hash, f"Duplicate content of page ID {dup_id}", page_record_id))
        conn.commit()
        return

    text_raw = soup.get_text()
    text_clean = clean_html_text(soup)
    text_hash = compute_sha256(text_clean)
    
    dom_count = len(soup.find_all())
    inline_js = sum(len(s.string or "") for s in soup.find_all("script") if not s.get("src"))
    inline_css = sum(len(style.string or "") for style in soup.find_all("style") if not style.get("src"))

    content_modified_at = parse_http_date(response_headers_dict)
    if not content_modified_at:
        meta_tag = soup.find("meta", property="article:modified_time") or \
                   soup.find("meta", property="article:published_time") or \
                   soup.find("meta", attrs={"name": "dcterms.modified"})
        if meta_tag and meta_tag.get("content"):
            try:
                content_modified_at = datetime.datetime.fromisoformat(meta_tag["content"].replace("Z", "+00:00"))
            except Exception:
                pass

    cursor.execute("""
        UPDATE page 
        SET is_crawled = TRUE, status_code = %s, content_type = %s, textcontent = %s, textcontent_clean = %s, 
            html_dom_element_count = %s, page_hash_sha256 = %s, text_hash_sha256 = %s, inline_js_bytes = %s, inline_css_bytes = %s,
            timestamp = CURRENT_TIMESTAMP, content_modified_at = %s
        WHERE id = %s;
    """, (status_code, content_type, text_raw, text_clean, dom_count, page_hash, text_hash, inline_js, inline_css, content_modified_at, page_record_id))
    conn.commit()

    # Obrada statičkih resursa
    resource_tags = []
    for img in soup.find_all("img", src=True): resource_tags.append((img["src"], "img"))
    for script in soup.find_all("script", src=True): resource_tags.append((script["src"], "script"))
    for link in soup.find_all("link", rel=lambda x: x and 'stylesheet' in x, href=True): resource_tags.append((link["href"], "link"))
    
    for res_url_raw, tag in resource_tags:
        if res_url_raw.strip().lower().startswith("data:"):
            truncated = res_url_raw.strip()[:100] + "... [Base64]"
            cursor.execute("INSERT INTO page_resource (page_id, resource_url, resource_type, status_code, remarks) VALUES (%s, %s, %s, 888, 'Skipped: Inline Base64');", (page_record_id, truncated, 'image'))
            continue
            
        full_res_url = urljoin(current_url, res_url_raw)
        if len(full_res_url) > 4000:
            cursor.execute("INSERT INTO page_resource (page_id, resource_url, resource_type, status_code, remarks) VALUES (%s, %s, %s, 777, 'Skipped: Too Long URL');", (page_record_id, full_res_url, 'other'))
            continue
            
        process_and_save_resource(conn, cursor, crawling_domain_id, page_record_id, full_res_url, tag, session, user_agent)
    conn.commit()

    # Ekstrakcija linkova
    for a_tag in soup.find_all("a", href=True):
        href_raw = a_tag["href"]
        full_link_url = normalize_url(urljoin(current_url, href_raw))
        link_text = a_tag.get_text().strip() or None
        
        parsed_link = urlparse(full_link_url)
        link_domain = parsed_link.netloc.lower().strip()
        
        if parsed_link.scheme not in ["http", "https"]:
            continue

        if is_internal_link(link_domain, base_domain, root_domain):
            if is_actual_subdomain(link_domain, base_domain, root_domain):
                subdomain_seed_url = f"{parsed_link.scheme}://{link_domain}"
                
                cursor.execute("""
                    SELECT id FROM crawling_domain 
                    WHERE crawling_id = %s AND (realurl = %s OR realurl = %s);
                """, (crawling_id, subdomain_seed_url, subdomain_seed_url + "/"))
                
                if not cursor.fetchone():
                    cursor.execute("""
                        INSERT INTO crawling_domain (domain_history_id, crawling_id, realurl, startdate, enddate, is_subdomain, domain_type, tld)
                        VALUES (%s, %s, %s, NULL, NULL, TRUE, 'free_hr', 'hr');
                    """, (domain_history_id, crawling_id, subdomain_seed_url))
                    print(f"  [PODDOMENA] Otkrivena stvarna poddomena i poslana u red: {subdomain_seed_url}")
                continue

            if parent_level >= max_level:
                continue
                
            cursor.execute("SELECT id FROM page WHERE crawling_domain_id = %s AND url = %s LIMIT 1;", (crawling_domain_id, full_link_url))
            if not cursor.fetchone():
                cursor.execute("""
                    INSERT INTO page (crawling_domain_id, url, parent_id, level, is_crawled)
                    VALUES (%s, %s, %s, %s, FALSE);
                """, (crawling_domain_id, full_link_url, page_record_id, parent_level + 1))
        else:
            is_sub = link_domain.endswith(root_domain) or link_domain.endswith(base_domain)
            try:
                cursor.execute("""
                    INSERT INTO external_link (page_id, external_domain, external_url, link_text, is_subdomain, content_modified_at)
                    VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING;
                """, (page_record_id, link_domain, full_link_url, link_text, is_sub, content_modified_at))
            except Exception:
                pass
    conn.commit()