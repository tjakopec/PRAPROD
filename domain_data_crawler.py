import datetime
import json
import re
import socket
import sys
from urllib.parse import urlparse
import dns.exception
import dns.resolver
import psycopg
import requests
import whois

# Konfiguracija veze na bazu
DB_CONFIG = "dbname=praprod_db user=tomislav host=127.0.0.1 port=5432"


def get_tld_and_type(domain_name):
    domain_name = domain_name.lower().strip()
    if domain_name.endswith(".com.hr"):
        return "com.hr", "com_hr"
    elif domain_name.endswith(".from.hr"):
        return "from.hr", "from_hr"
    elif domain_name.endswith(".hr"):
        return "hr", "free_hr"
    return "unknown", "unknown"


def resolve_dns_ips(domain_name):
    """Resolves basic IPv4 and IPv6 addresses using standard socket."""
    ipv4 = None
    ipv6 = None
    try:
        addr_info = socket.getaddrinfo(domain_name, None)
        for item in addr_info:
            family = item[0]
            ip_address = item[4][0]
            if family == socket.AF_INET and not ipv4:
                ipv4 = ip_address
            elif family == socket.AF_INET6 and not ipv6:
                ipv6 = ip_address
    except Exception:
        pass
    return ipv4, ipv6


def fetch_deep_dns_records(domain_name):
    """
    Performs deep DNS scanning using dnspython.
    Harvests NS, MX, TXT, SPF, DMARC, DNSSEC, and all resolved IPs.
    """
    print(f"[*] Pokrećem dubinsko DNS skeniranje za: {domain_name}")
    
    records = {
        "ns_records": [], "mx_records": [], "txt_records": [],
        "spf_record": None, "dmarc_record": None, "dnssec_enabled": False,
        "resolved_ips": []
    }
    
    resolver = dns.resolver.Resolver()
    resolver.timeout = 3.0
    resolver.lifetime = 3.0

    # 1. Dohvat NS zapisa (Name Servers)
    try:
        ns_answers = resolver.resolve(domain_name, 'NS')
        records["ns_records"] = [str(r.target).rstrip('.') for r in ns_answers]
    except Exception:
        pass

    # 2. Dohvat MX zapisa (Mail Servers)
    try:
        mx_answers = resolver.resolve(domain_name, 'MX')
        # Sortiramo po prioritetu mail poslužitelja
        sorted_mx = sorted(mx_answers, key=lambda r: r.preference)
        records["mx_records"] = [f"{r.preference} {str(r.exchange).rstrip('.')}" for r in sorted_mx]
    except Exception:
        pass

    # 3. Dohvat TXT zapisa i ekstrakcija SPF-a
    try:
        txt_answers = resolver.resolve(domain_name, 'TXT')
        for r in txt_answers:
            # TXT zapisi dolaze u dijelovima (strings), spajamo ih u jedan niz
            txt_string = "".join([str(part, encoding='utf-8') if isinstance(part, bytes) else str(part) for part in r.strings])
            records["txt_records"].append(txt_string)
            
            # Provjera je li TXT zapis zapravo SPF
            if txt_string.lower().startswith("v=spf1"):
                records["spf_record"] = txt_string
    except Exception:
        pass

    # 4. Dohvat DMARC sigurnosnog zapisa (uvijek se nalazi na poddomeni _dmarc.)
    try:
        dmarc_answers = resolver.resolve(f"_dmarc.{domain_name}", 'TXT')
        for r in dmarc_answers:
            dmarc_string = "".join([str(part, encoding='utf-8') if isinstance(part, bytes) else str(part) for part in r.strings])
            if dmarc_string.lower().startswith("v=dmarc1"):
                records["dmarc_record"] = dmarc_string
                break
    except Exception:
        pass

    # 5. Provjera DNSSEC statusa (Tražimo DS ili RRSIG zapise na domeni)
    try:
        resolver.resolve(domain_name, 'DNSKEY')
        records["dnssec_enabled"] = True
    except Exception:
        try:
            resolver.resolve(domain_name, 'RRSIG')
            records["dnssec_enabled"] = True
        except Exception:
            records["dnssec_enabled"] = False

    # 6. Prikupljanje SVIH IP adresa (Kombinacija A i AAAA zapisa)
    try:
        a_answers = resolver.resolve(domain_name, 'A')
        for r in a_answers:
            records["resolved_ips"].append(str(r))
    except Exception:
        pass
        
    try:
        aaaa_answers = resolver.resolve(domain_name, 'AAAA')
        for r in aaaa_answers:
            records["resolved_ips"].append(str(r))
    except Exception:
        pass

    # Ispis u terminal radi kontrole rada
    print(f"  -> NS zapisi: {records['ns_records']}")
    print(f"  -> MX zapisi: {records['mx_records']}")
    print(f"  -> SPF: {records['spf_record']}")
    print(f"  -> DMARC: {records['dmarc_record']}")
    print(f"  -> DNSSEC aktivan: {records['dnssec_enabled']}")
    print(f"  -> Sve IP adrese: {records['resolved_ips']}")
    
    return records


def fetch_whois_data(domain_name):
    """Queries WHOIS and returns structured elements for the database along with the full dump."""
    try:
        w = whois.whois(domain_name)
        whois_json_text = json.dumps(w, default=str, indent=4, ensure_ascii=False)

        reg_date = None
        if isinstance(w.creation_date, list):
            reg_date = w.creation_date[0]
        elif isinstance(w.creation_date, datetime.date):
            reg_date = w.creation_date

        org = str(w.get("registrant_name", "")).lower() or str(w.get("org", "")).lower()
        if any(x in org for x in ["d.o.o.", "j.d.o.o.", "obrt", "d.d.", "fakultet", "sveučilište", "skola", "škola"]):
            reg_type = "pravna osoba"
        elif any(x in org for x in ["udruga", "savez", "klub"]):
            reg_type = "udruga"
        else:
            reg_type = "fizička osoba"

        ns_list = w.name_servers if isinstance(w.name_servers, list) else ([w.name_servers] if w.name_servers else [])

        return {
            "registered_at_carnet": reg_date,
            "registrant_type": reg_type,
            "whois_server": w.whois_server,
            "registrar_url": w.registrar_url,
            "updated_date": w.updated_date[0] if isinstance(w.updated_date, list) else w.updated_date,
            "expiration_date": w.expiration_date[0] if isinstance(w.expiration_date, list) else w.expiration_date,
            "registrant_name": w.registrant_name,
            "registrant_address": w.registrant_address,
            "name_servers": ns_list,
            "full_dump": whois_json_text
        }
    except Exception as e:
        print(f"[-] WHOIS dohvat neuspješan za {domain_name}: {e}")
        return None


def run_targeted_crawler(crawling_domain_id):
    try:
        conn = psycopg.connect(DB_CONFIG)
        cursor = conn.cursor()
        print(f"[+] Uspješna veza na bazu podataka. Pokrećem obradu za ID: {crawling_domain_id}")
    except Exception as e:
        print(f"[-] Veza na bazu neuspješna: {e}")
        return

    select_query = """
        SELECT cd.id, d.domainname, c.user_agent, c.name
        FROM crawling_domain cd
        JOIN domain_history dh ON cd.domain_history_id = dh.id
        JOIN domains d ON dh.domain_id = d.id
        JOIN crawling c ON cd.crawling_id = c.id
        WHERE cd.id = %s 
          AND cd.startdate IS NULL
          AND c.is_active = TRUE
        FOR UPDATE SKIP LOCKED;
    """

    cursor.execute(select_query, (crawling_domain_id,))
    row = cursor.fetchone()

    if not row:
        print(f"[*] Zapis s ID-jem {crawling_domain_id} ne postoji ili se već obrađuje.")
        cursor.close()
        conn.close()
        return

    cd_id, domain_name, db_user_agent, crawl_name = row

    # Zaključavanje reda upisivanjem vremena početka rada
    start_time = datetime.datetime.now(datetime.timezone.utc)
    cursor.execute("UPDATE crawling_domain SET startdate = %s WHERE id = %s;", (start_time, cd_id))
    conn.commit()

    # Parsiranje TLD-a
    tld, domain_type_inferred = get_tld_and_type(domain_name)
    domain_type = domain_type_inferred

    # 1. DOHVAT BAZNIH IP ADRESA (Preko socketa za specifična INET polja)
    ipv4_address, ipv6_address = resolve_dns_ips(domain_name)

    # 2. DOHVAT DUBOKIH DNS ZAPISA (Preko dnspython za nova rekvizitna polja)
    dns_data = fetch_deep_dns_records(domain_name)

    # Inicijalizacija HTTP telemetrije
    http_metrics = {
        "real_url": None, "status_code": None, "status_reason": None,
        "response_time_ms": None, "detected_encoding": None, "content_length_bytes": None,
        "redirect_chain": [], "server_header": None, "content_type_header": None,
        "response_headers_json": "{}", "cookies_json": "[]", "remarks": None
    }

    target_url = f"http://{domain_name}"
    headers = {"User-Agent": db_user_agent}

    print(f"[*] Pokrećem HTTP mrežni zahtjev prema: {target_url}")
    try:
        response = requests.get(target_url, headers=headers, timeout=10, allow_redirects=True)
        
        resp_time = round(response.elapsed.total_seconds() * 1000, 2)
        content_len = len(response.content)
        
        chain = []
        if response.history:
            for index, resp in enumerate(response.history, 1):
                chain.append(f"Skok {index}: {resp.status_code} -> {resp.url}")
        
        cookie_list = []
        for cookie in response.cookies:
            cookie_list.append({
                "name": cookie.name, "value": cookie.value, 
                "domain": cookie.domain, "expires": cookie.expires
            })

        http_metrics.update({
            "real_url": response.url, "status_code": response.status_code, "status_reason": response.reason,
            "response_time_ms": resp_time, "detected_encoding": response.encoding, "content_length_bytes": content_len,
            "redirect_chain": chain, "server_header": response.headers.get("Server"), "content_type_header": response.headers.get("Content-Type"),
            "response_headers_json": json.dumps(dict(response.headers)), "cookies_json": json.dumps(cookie_list),
            "remarks": f"Status Code: {response.status_code}"
        })
    except requests.exceptions.Timeout:
        http_metrics["remarks"] = "Network Timeout"
    except requests.exceptions.ConnectionError:
        http_metrics["remarks"] = "Connection Error / DNS Failed"
    except Exception as e:
        http_metrics["remarks"] = f"Greška: {str(e)[:200]}"

    # 3. DOHVAT WHOIS PODATAKA
    w_data = fetch_whois_data(domain_name)

    # Vrijeme završetka
    end_time = datetime.datetime.now(datetime.timezone.utc)

    # SVEOBUHVATNI SQL UPDATE ZA SVA POLJA (UKLJUČUJUĆI NOVA DNS PROŠIRENJA)
    update_query = """
        UPDATE crawling_domain 
        SET 
            realurl = %s, remarks = %s, domain_type = %s, tld = %s,
            status_code = %s, status_reason = %s, response_time_ms = %s, detected_encoding = %s,
            content_length_bytes = %s, redirect_chain = %s, server_header = %s, content_type_header = %s,
            response_headers_jsonb = %s, cookies_jsonb = %s,
            
            ipv4_address = %s, ipv6_address = %s,
            
            registered_at_carnet = %s, registrant_type = %s, whois_server = %s, registrar_url = %s,
            whois_updated_at = %s, whois_expiration_at = %s, registrant_name = %s, registrant_address = %s,
            name_servers = %s, whois_full_dump_jsonb = %s,
            
            ns_records = %s, mx_records = %s, txt_records = %s,
            spf_record = %s, dmarc_record = %s, dnssec_enabled = %s,
            resolved_ips = %s
        WHERE id = %s;
    """

    try:
        cursor.execute(update_query, (
            http_metrics["real_url"], http_metrics["remarks"], domain_type, tld,
            http_metrics["status_code"], http_metrics["status_reason"], http_metrics["response_time_ms"], http_metrics["detected_encoding"],
            http_metrics["content_length_bytes"], http_metrics["redirect_chain"], http_metrics["server_header"], http_metrics["content_type_header"],
            http_metrics["response_headers_json"], http_metrics["cookies_json"],
            
            ipv4_address, ipv6_address,
            
            w_data["registered_at_carnet"] if w_data else None,
            w_data["registrant_type"] if w_data else domain_type,
            w_data["whois_server"] if w_data else None,
            w_data["registrar_url"] if w_data else None,
            w_data["updated_date"] if w_data else None,
            w_data["expiration_date"] if w_data else None,
            w_data["registrant_name"] if w_data else None,
            w_data["registrant_address"] if w_data else None,
            w_data["name_servers"] if w_data else [],
            w_data["full_dump"] if w_data else "{}",
            
            dns_data["ns_records"], dns_data["mx_records"], dns_data["txt_records"],
            dns_data["spf_record"], dns_data["dmarc_record"], dns_data["dnssec_enabled"],
            dns_data["resolved_ips"],
            
            cd_id
        ))
        conn.commit()
        print(f"[+] Savršeno! Sva proširena mrežna i DNS polja upisana su za ID: {cd_id}.")
    except Exception as e:
        conn.rollback()
        print(f"[-] Neuspješan upis u bazu podataka: {e}")
    finally:
        cursor.close()
        conn.close()
        print("[+] Veza zatvorena.")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("[-] Greška: Niste proslijedili ID.")
        sys.exit(1)
    run_targeted_crawler(int(sys.argv[1]))