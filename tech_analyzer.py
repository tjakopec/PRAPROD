import os
import sys
import json
import re
import psycopg
import urllib.request

DB_CONFIG = os.environ.get("DATABASE_URL", "")  # iz okoline, nikad u kodu

# Službeni Wappalyzer repozitorij s otvorenim pravilima za detekciju (podijeljen po slovima radi optimizacije)
WAPPALYZER_BASE_URL = "https://raw.githubusercontent.com/wappalyzer/wappalyzer/master/src/technologies/"
CATEGORIES_URL = "https://raw.githubusercontent.com/wappalyzer/wappalyzer/master/src/categories.json"

def download_wappalyzer_rules():
    """Downloads the full, dynamic up-to-date technology signatures from Wappalyzer GitHub repository."""
    print("[*] Preuzimam najnovije kategorije i pravile detekcije s Wappalyzer GitHub-a...")
    
    try:
        categories = json.loads(urllib.request.urlopen(CATEGORIES_URL, timeout=30).read())
        
        # Prolazimo kroz abecedu jer Wappalyzer drži datoteke strukturirane kao a.json, b.json...
        full_technologies = {}
        alphabet = "abcdefghijklmnopqrstuvwxyz_"
        for char in alphabet:
            url = f"{WAPPALYZER_BASE_URL}{char}.json"
            try:
                with urllib.request.urlopen(url, timeout=30) as resp:
                    full_technologies.update(json.loads(resp.read()))
            except Exception:
                continue
                
        print(f"[+] Uspješno učitano {len(full_technologies)} globalnih tehnoloških otisaka.")
        return categories, full_technologies
    except Exception as e:
        # Izvor pravila nedostupan (repo je preseljen/privatan): lokalni
        # fallback uzorci, isti kao dnevni puls (scripts/snapshot.py).
        print(f"[-] Wappalyzer pravila nedostupna ({e}); lokalni fallback.")
        uzorci = {
            "WordPress": r"wp-content|wp-includes",
            "Drupal": r"sites/default/files|Drupal\.settings",
            "Joomla": r"/media/jui/|Joomla!",
            "React": r"data-reactroot|react", "Next.js": r"__NEXT_DATA__",
            "Vue": r"data-v-[0-9a-f]{8}|vue\.js", "Angular": r"ng-version",
            "jQuery": r"jquery[.-]",
            "Bootstrap": r"bootstrap(\.min)?\.(css|js)",
            "Tailwind": r"tailwind",
            "Google Analytics": r"googletagmanager|google-analytics",
            "Cloudflare": r"cloudflare", "WebP": r"\.webp",
            "AVIF": r"\.avif",
        }
        tehnologije = {ime: {"cats": [0], "html": [uz]}
                       for ime, uz in uzorci.items()}
        return {"0": {"name": "Lokalni fallback"}}, tehnologije


def parse_wappalyzer_pattern(pattern_str):
    """
    Wappalyzer u JSON-u koristi specifičan format: 'regex\\;version:\\1' ili samo 'regex'.
    Ova funkcija odvaja čisti regex uzorak od dodatnih metapodataka.
    """
    parts = pattern_str.split('\\;')
    regex_raw = parts[0]
    
    version_group = None
    confidence = 100
    
    for part in parts[1:]:
        if part.startswith('version:'):
            version_group = part.replace('version:', '')
        elif part.startswith('confidence:'):
            try:
                confidence = int(part.replace('confidence:', ''))
            except ValueError:
                pass
                
    return regex_raw, version_group, confidence


def analyze_domain_data(cursor, crawling_domain_id, categories, technologies):
    """Aggregates all database artifacts for a given domain and matches them against the global engine."""
    
    # 1. Prikupljanje svih mrežnih i HTML metapodataka iz baze podataka
    cursor.execute("""
        SELECT cd.realurl, cd.server_header, cd.response_headers_jsonb, cd.cookies_jsonb,
               (SELECT html_local_path FROM page WHERE crawling_domain_id = cd.id AND level = 1 LIMIT 1) as root_html_path
        FROM crawling_domain cd WHERE cd.id = %s;
    """, (crawling_domain_id,))
    domain_row = cursor.fetchone()
    
    if not domain_row:
        return
        
    real_url, server_header, response_headers, cookies, root_html_path = domain_row
    
    # Osiguravamo čiste rječnike i stringove za pretragu
    headers_dict = response_headers if isinstance(response_headers, dict) else (json.loads(response_headers or '{}'))
    cookies_list = cookies if isinstance(cookies, list) else (json.loads(cookies or '[]'))
    root_html = ""
    if root_html_path:
        try:
            with open(root_html_path, encoding="utf-8", errors="ignore") as f:
                root_html = f.read(2_000_000)
        except OSError:
            root_html = ""
    
    # Skupljamo sve jedinstvene URL-ove resursa (skripte, CSS, slike) povezane s ovom domenom
    cursor.execute("""
        SELECT DISTINCT resource_url FROM page_resource pr
        JOIN page p ON pr.page_id = p.id
        WHERE p.crawling_domain_id = %s;
    """, (crawling_domain_id,))
    resource_urls = [r[0] for r in cursor.fetchall()]

    detected_matches = []

    # 2. EVALUACIJSKI MATRICE: Provjera svake tehnologije iz Wappalyzer baze
    for tech_name, tech_data in technologies.items():
        matched = False
        tech_version = None
        max_confidence = 0
        
        # Određivanje primarne kategorije (npr. 1 = CMS, 23 = LMS)
        cat_ids = tech_data.get('cats', [0])
        cat_name = categories.get(str(cat_ids[0]), {}).get('name', 'Other')

        # A. Provjera kroz mrežna zaglavlja (Headers)
        if 'headers' in tech_data:
            for header_key, pattern_list in tech_data['headers'].items():
                header_value = headers_dict.get(header_key) or headers_dict.get(header_key.lower())
                if header_value:
                    if not isinstance(pattern_list, list):
                        pattern_list = [pattern_list]
                    for pattern in pattern_list:
                        reg_str, ver_grp, conf = parse_wappalyzer_pattern(pattern)
                        try:
                            match = re.search(reg_str, header_value, re.IGNORECASE)
                            if match:
                                matched = True
                                max_confidence = max(max_confidence, conf)
                                if ver_grp and match.groups():
                                    tech_version = match.group(1) if len(match.groups()) >= 1 else None
                        except re.error:
                            continue

        # B. Provjera kroz strukturu mapa i URL-ove resursa (Scripts / HTML links)
        if 'scripts' in tech_data or 'html' in tech_data:
            patterns = []
            if 'scripts' in tech_data:
                patterns += tech_data['scripts'] if isinstance(tech_data['scripts'], list) else [tech_data['scripts']]
            if 'html' in tech_data:
                patterns += tech_data['html'] if isinstance(tech_data['html'], list) else [tech_data['html']]
                
            for pattern in patterns:
                reg_str, ver_grp, conf = parse_wappalyzer_pattern(pattern)
                try:
                    compiled_reg = re.compile(reg_str, re.IGNORECASE)
                    # Testiramo uzorak nad svim sakupljenim URL-ovima resursa
                    for url in resource_urls:
                        match = compiled_reg.search(url)
                        if match:
                            matched = True
                            max_confidence = max(max_confidence, conf)
                            break
                    # Testiramo uzorak i nad samim sirovim HTML kodom početne stranice
                    if not matched and root_html:
                        match = compiled_reg.search(root_html)
                        if match:
                            matched = True
                            max_confidence = max(max_confidence, conf)
                except re.error:
                    continue

        # C. Provjera kroz imena kolačića (Cookies)
        if 'cookies' in tech_data:
            for cookie_key in tech_data['cookies'].keys():
                if any(c.get('name') == cookie_key for c in cookies_list):
                    matched = True
                    max_confidence = max(max_confidence, 100)

        # Ako je detektiran poklapanje, spremamo ga u listu za upis
        if matched:
            detected_matches.append({
                'name': tech_name,
                'category': cat_name,
                'version': tech_version,
                'confidence': max_confidence if max_confidence > 0 else 100
            })

    # 3. UPIS U BAZU PODATAKA: Pohranjujemo sve identificirane tehnologije
    for match in detected_matches:
        try:
            cursor.execute("""
                INSERT INTO domain_technology (crawling_domain_id, technology_name, category_name, version, confidence_score)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (crawling_domain_id, technology_name) DO UPDATE
                SET version = EXCLUDED.version, confidence_score = EXCLUDED.confidence_score;
            """, (crawling_domain_id, match['name'], match['category'], match['version'], match['confidence']))
        except Exception as e:
            print(f"  [-] Greška pri upisu tehnologije {match['name']}: {e}")
            
    print(f"[+] Domena ID {crawling_domain_id} uspješno analizirana. Detektirano tehnologija: {len(detected_matches)}")


def main():
    if len(sys.argv) < 2:
        print("Upotreba: python tech_analyzer.py <crawling_id_vala>")
        sys.exit(1)
        
    crawling_id_val = int(sys.argv[1])
    
    # Preuzimanje globalnih Wappalyzer potpisa
    categories, technologies = download_wappalyzer_rules()
    
    try:
        conn = psycopg.connect(DB_CONFIG)
        cursor = conn.cursor()
    except Exception as e:
        print(f"[-] Spajanje na PostgreSQL neuspješno: {e}")
        return

    # Dohvaćamo sve domene i poddomene koje su završile s pobiranjem unutar zadanog vala pobiranja
    cursor.execute("""
        SELECT id, realurl FROM crawling_domain 
        WHERE crawling_id = %s AND enddate IS NOT NULL;
    """, (crawling_id_val,))
    domains_to_analyze = cursor.fetchall()
    
    if not domains_to_analyze:
        print(f"[-] Nema završenih domena za val pobiranja ID {crawling_id_val}.")
        return
        
    print(f"\n[*] Pokrećem masovnu tehnološku analizu nad {len(domains_to_analyze)} domena...")
    
    for domain_id, url in domains_to_analyze:
        print(f" -> Analiziram: {url} (ID: {domain_id})")
        analyze_domain_data(cursor, domain_id, categories, technologies)
        conn.commit()

    print("\n[+] Čestitamo! Tehnološki otisak cijelog mrežnog vala je uspješno generiran i spremljen u bazu.")
    cursor.close()
    conn.close()

if __name__ == "__main__":
    main()