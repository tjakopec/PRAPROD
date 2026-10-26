import os
import sys
import hashlib
import mimetypes
import datetime
import json
import re
from urllib.parse import urljoin, urlparse
from email.utils import parsedate_to_datetime
import psycopg
import requests
from bs4 import BeautifulSoup

# =========================================================================
# KONFIGURACIJA CRAWLER-A
# =========================================================================
DB_CONFIG = "postgresql://user:pass@localhost:5432/baza"

SAVE_RESOURCES_LOCALLY = True  # True = sprema na disk, False = samo telemetrija
RESOURCE_STORAGE_DIR = "/home/ffos/praprod_data/resources"  # Lokalna mapa za pohranu resursa (ako je SAVE_RESOURCES_LOCALLY=True)
MAX_FILE_SIZE_BYTES = 100 * 1024 * 1024  # 100 MB limit


def compute_sha256(content):
    if isinstance(content, str):
        content = content.encode('utf-8')
    return hashlib.sha256(content).hexdigest()


def clean_html_text(soup):
    clean_soup = BeautifulSoup(soup.encode(), "html.parser")
    for element in clean_soup(["script", "style", "meta", "noscript", "header", "footer"]):
        element.decompose()
    return re.sub(r'\s+', ' ', clean_soup.get_text()).strip()


def normalize_url(url):
    url = url.split('#')[0].strip().rstrip('/')
    parsed = urlparse(url)
    if parsed.path == "" or parsed.path == "/":
        url = f"{parsed.scheme}://{parsed.netloc}"
    return url


def is_internal_link(link_domain, base_domain, root_domain):
    link_domain = link_domain.lower().strip()
    base_domain = base_domain.lower().strip().replace("www.", "")
    root_domain = root_domain.lower().strip().replace("www.", "")
    
    link_clean = link_domain.replace("www.", "")
    
    return link_clean == root_domain or link_clean.endswith("." + root_domain) or \
           link_clean == base_domain or link_clean.endswith("." + base_domain)


def is_actual_subdomain(link_domain, base_domain, root_domain):
    """
    Strogo utvrđuje radi li se o stvarnoj poddomeni (npr. naklada.ffos.hr)
    ili se radi o korijenskom aliasu (npr. ffos.hr, www.ffos.hr) koji se NE SMIJE izdvojiti.
    """
    link_clean = link_domain.lower().strip().replace("www.", "")
    base_clean = base_domain.lower().strip().replace("www.", "")
    root_clean = root_domain.lower().strip().replace("www.", "")
    
    if link_clean == root_clean or link_clean == base_clean:
        return False
        
    if link_clean.endswith("." + root_clean) or link_clean.endswith("." + base_clean):
        return True
        
    return False


def parse_http_date(headers_dict):
    last_mod = headers_dict.get("Last-Modified") or headers_dict.get("last-modified")
    if last_mod:
        try:
            return parsedate_to_datetime(last_mod)
        except Exception:
            return None
    return None


def process_and_save_resource(conn, cursor, crawling_id, page_id, resource_url, tag_name, session, user_agent, forced_modified_at=None):
    cursor.execute("""
        SELECT content_hash_sha256, mime_type, file_size_bytes, local_path, status_code, response_headers_jsonb, content_modified_at
        FROM page_resource 
        WHERE resource_url = %s LIMIT 1;
    """, (resource_url,))
    existing_url_record = cursor.fetchone()

    res_type = 'image' if tag_name == 'img' else ('script' if tag_name == 'script' else ('stylesheet' if tag_name == 'link' else 'other'))

    if existing_url_record:
        hash_val, mime, size, l_path, status, headers, db_modified_at = existing_url_record
        headers_json = json.dumps(headers) if isinstance(headers, dict) else headers
        
        f_type = mimetypes.guess_extension(mime.split(';')[0].strip().lower()) if mime else None
        f_type = f_type.lstrip('.') if f_type else 'unknown'

        cursor.execute("""
            INSERT INTO page_resource (page_id, resource_url, resource_type, file_type, file_size_bytes, mime_type, content_length_bytes, content_hash_sha256, local_path, status_code, response_headers_jsonb, content_modified_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
        """, (page_id, resource_url, res_type, f_type, size, mime, size, hash_val, l_path, status, headers_json, db_modified_at))
        return

    headers = {"User-Agent": user_agent}
    try:
        res_response = session.get(resource_url, headers=headers, timeout=10, stream=True)
        status_code = res_response.status_code
        response_headers_dict = dict(res_response.headers)
        response_headers_json = json.dumps(response_headers_dict)
        
        content = b""
        if status_code == 200:
            content = res_response.content
            
        raw_mime = response_headers_dict.get("Content-Type", "")
        clean_mime = raw_mime.split(';')[0].strip().lower() if raw_mime else "application/octet-stream"
        
        content_len = len(content) or int(response_headers_dict.get("Content-Length", 0))
        content_hash = compute_sha256(content) if content else None
        content_modified_at = parse_http_date(response_headers_dict) or forced_modified_at

        # =========================================================================
        # REFORMA LOGIKE: LINEARNI, STROGO IZOLIRANI MEHANIZAM ZA FILE_TYPE
        # =========================================================================
        MIME_FALLBACK_MAP = {
            'application/javascript': 'js',
            'application/x-javascript': 'js',
            'text/javascript': 'js',
            'text/css': 'css',
            'image/svg+xml': 'svg',
            'image/webp': 'webp',
            'image/png': 'png',
            'image/jpeg': 'jpg',
            'image/gif': 'gif'
        }

        # Korak 1: Provjera kroz naš statički map rječnik
        if clean_mime in MIME_FALLBACK_MAP:
            file_type = MIME_FALLBACK_MAP[clean_mime]
            
        # Korak 2: Ako rječnik nema, pitaj ugrađeni OS modul
        else:
            guessed_ext = mimetypes.guess_extension(clean_mime)
            if guessed_ext:
                file_type = guessed_ext.lstrip('.')
            else:
                # Korak 3: Zadnja linija obrane - čupanje iz same staze URL-a (reže query parametre poput ?ver=)
                parsed_path = urlparse(resource_url).path
                extracted_ext = parsed_path.split('.')[-1].lower() if '.' in parsed_path else 'unknown'
                
                # Očišćena ekstenzija (samo slova i brojke)
                cleaned_ext = re.sub(r'[^a-z0-9]', '', extracted_ext)
                if len(cleaned_ext) > 8 or not cleaned_ext:
                    file_type = 'unknown'
                else:
                    file_type = cleaned_ext
        # =========================================================================

        # Priprema putanja za pohranu
        target_dir = os.path.join(RESOURCE_STORAGE_DIR, str(crawling_id), str(page_id))
        file_name = f"{content_hash}.{file_type}" if file_type != 'unknown' else content_hash
        calculated_local_path = os.path.join(target_dir, file_name)

        if content_hash:
            cursor.execute("SELECT local_path FROM page_resource WHERE content_hash_sha256 = %s LIMIT 1;", (content_hash,))
            existing_hash_record = cursor.fetchone()
            if existing_hash_record:
                cursor.execute("""
                    INSERT INTO page_resource (page_id, resource_url, resource_type, file_type, file_size_bytes, mime_type, content_length_bytes, content_hash_sha256, local_path, status_code, response_headers_jsonb, content_modified_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
                """, (page_id, resource_url, res_type, file_type, content_len, raw_mime, content_len, content_hash, existing_hash_record[0], status_code, response_headers_json, content_modified_at))
                return

        final_local_path = None
        if SAVE_RESOURCES_LOCALLY and status_code == 200 and content:
            os.makedirs(target_dir, exist_ok=True)
            with open(calculated_local_path, "wb") as f:
                f.write(content)
            final_local_path = calculated_local_path

        cursor.execute("""
            INSERT INTO page_resource (page_id, resource_url, resource_type, file_type, file_size_bytes, mime_type, content_length_bytes, content_hash_sha256, local_path, status_code, response_headers_jsonb, content_modified_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
        """, (page_id, resource_url, res_type, file_type, content_len, raw_mime, content_len, content_hash, final_local_path, status_code, response_headers_json, content_modified_at))
        
    except Exception as e:
        cursor.execute("""
            INSERT INTO page_resource (page_id, resource_url, resource_type, status_code, remarks)
            VALUES (%s, %s, %s, 999, %s);
        """, (page_id, resource_url, res_type, f"Failed: {str(e)[:100]}"))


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


def run_page_crawler(crawling_domain_id):
    try:
        conn = psycopg.connect(DB_CONFIG)
        cursor = conn.cursor()
    except Exception as e:
        print(f"[-] Veza na bazu neuspješna: {e}")
        return

    select_query = """
        SELECT cd.id, cd.realurl, d.domainname, c.user_agent, c.levels_crawling, cd.crawling_id, cd.domain_history_id
        FROM crawling_domain cd
        JOIN domain_history dh ON cd.domain_history_id = dh.id
        JOIN domains d ON dh.domain_id = d.id
        JOIN crawling c ON cd.crawling_id = c.id
        WHERE cd.id = %s AND cd.realurl IS NOT NULL AND cd.enddate IS NULL AND c.is_active = TRUE;
    """
    cursor.execute(select_query, (crawling_domain_id,))
    row = cursor.fetchone()
    
    if not row:
        print(f"[-] Zapis {crawling_domain_id} ne zadovoljava uvjete.")
        cursor.close()
        conn.close()
        return
        
    cd_id, real_url, root_domain, user_agent, max_level, crawling_id, domain_history_id = row
    real_url = normalize_url(real_url)
    base_domain = urlparse(real_url).netloc
    
    print(f"[+] Pokrećem izolirano BFS skeniranje za domenu: {base_domain} (Krovna domena: {root_domain})")

    cursor.execute("SELECT id FROM page WHERE crawling_domain_id = %s LIMIT 1;", (cd_id,))
    if not cursor.fetchone():
        cursor.execute("INSERT INTO page (crawling_domain_id, url, parent_id, level, is_crawled) VALUES (%s, %s, NULL, 1, FALSE);", (cd_id, real_url))
        conn.commit()

    with requests.Session() as session:
        headers = {"User-Agent": user_agent}
        
        while True:
            cursor.execute("""
                SELECT id, url, level FROM page 
                WHERE crawling_domain_id = %s AND is_crawled = FALSE 
                ORDER BY level ASC, id ASC LIMIT 1 FOR UPDATE SKIP LOCKED;
            """, (cd_id,))
            target_page = cursor.fetchone()
            
            if not target_page:
                print(f"\n[+] Uspjeh! Sve unutrašnje podstranice za domenu {base_domain} su u potpunosti obrađene.")
                break
                
            page_id, page_url, current_level = target_page
            
            try:
                head_resp = session.head(page_url, headers=headers, timeout=5, allow_redirects=True)
                content_type = head_resp.headers.get("Content-Type", "").lower()
                content_length = int(head_resp.headers.get("Content-Length", 0))
                response_headers_dict = dict(head_resp.headers)
                
                if head_resp.status_code in [404, 405, 501]:
                    raise requests.exceptions.RequestException
            except requests.exceptions.RequestException:
                try:
                    get_stream = session.get(page_url, headers=headers, timeout=5, stream=True)
                    content_type = get_stream.headers.get("Content-Type", "").lower()
                    content_length = int(get_stream.headers.get("Content-Length", 0))
                    response_headers_dict = dict(get_stream.headers)
                    get_stream.close()
                except Exception:
                    cursor.execute("UPDATE page SET is_crawled = TRUE, status_code = 999 WHERE id = %s;", (page_id,))
                    conn.commit()
                    continue

            file_modified_at = parse_http_date(response_headers_dict)

            if "text/html" in content_type:
                crawl_single_page(conn, cursor, cd_id, crawling_id, domain_history_id, page_id, page_url, current_level, base_domain, root_domain, session, user_agent, max_level)
            else:
                print(f"  [DATOTEKA] Detektiran binarni resurs: {page_url} ({content_length / 1024 / 1024:.2f} MB)")
                
                if content_length > MAX_FILE_SIZE_BYTES:
                    cursor.execute("UPDATE page SET is_crawled = TRUE, content_type = %s, remarks = 'Skipped: Exceeds 100MB' WHERE id = %s;", (content_type, page_id))
                else:
                    process_and_save_resource(conn, cursor, cd_id, page_id, page_url, 'a', session, user_agent, forced_modified_at=file_modified_at)
                    cursor.execute("UPDATE page SET is_crawled = TRUE, content_type = %s, remarks = 'Moved to page_resource', content_modified_at = %s WHERE id = %s;", (content_type, file_modified_at, page_id))
                
                conn.commit()

        end_time = datetime.datetime.now(datetime.timezone.utc)
        cursor.execute("UPDATE crawling_domain SET enddate = %s WHERE id = %s;", (end_time, cd_id))
        conn.commit()
        print(f"\n[+] Val pobiranja za crawling_domain_id {cd_id} je uspješno zatvoren.")

    cursor.close()
    conn.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Upotreba: python page_crawler.py <crawling_domain_id>")
        sys.exit(1)
    run_page_crawler(int(sys.argv[1]))