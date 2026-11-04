import os
import json
import mimetypes
import re
from urllib.parse import urlparse

from config.settings import RESOURCE_STORAGE_DIR, SAVE_RESOURCES_LOCALLY
from utils.hashing import compute_sha256
from utils.http_tools import parse_http_date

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