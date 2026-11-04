import datetime
from urllib.parse import urlparse

import psycopg
import requests

from config.settings import DB_CONFIG, MAX_FILE_SIZE_BYTES
from utils.url_tools import normalize_url
from utils.http_tools import parse_http_date
from core.page_processor import crawl_single_page
from core.resource_handler import process_and_save_resource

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