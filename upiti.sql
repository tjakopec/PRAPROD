select * from crawling_domain;

select * from page where url like '%docx';


select url, count(url) from page group by url having count(url)>1;

select * from external_link;

select distinct file_type , mime_type from page_resource;

select count(*) from page where is_crawled =false;



-- =========================================================================
-- JEDNOSTAVAN RESET SUSTAVA PRIJE PONOVNOG POKRETANJA SKRIPTU
-- =========================================================================

-- 1. Čišćenje svih analitičkih tablica koje ovise o tablici 'page'
TRUNCATE 
    page_resource, 
    external_link, 
    page_lighthouse_result, 
    page_technical_metrics, 
    page_seo_content_analysis, 
    page_visual_gestalt_analysis, 
    page_network_http_telemetry, 
    page_ssl_cert_details, 
    page_digital_continuity_security 
CASCADE;

-- 2. Brisanje svih indeksiranih stranica iz tablice 'page'
-- (CASCADE će osigurati da se obrišu i rekurzivne podstranice s parent_id vezama)
TRUNCATE page CASCADE;

-- 3. Resetiranje stanja u crawling_domain isključivo za val 'Pobiranje 2026' (crawling_id = 2)
-- Vraćamo na NULL kako bi historical_crawler.py ponovno prepoznao domenu kao novu metu
UPDATE crawling_domain
SET 
    startdate = NULL,
    enddate = NULL,
    realurl = NULL,
    remarks = NULL,
    status_code = NULL,
    status_reason = NULL,
    response_time_ms = NULL,
    detected_encoding = NULL,
    content_length_bytes = NULL,
    redirect_chain = NULL,
    server_header = NULL,
    content_type_header = NULL,
    response_headers_jsonb = NULL,
    cookies_jsonb = NULL,
    ipv4_address = NULL,
    ipv6_address = NULL,
    whois_server = NULL,
    registrar_url = NULL,
    whois_updated_at = NULL,
    whois_expiration_at = NULL,
    registrant_name = NULL,
    registrant_address = NULL,
    name_servers = NULL,
    whois_full_dump_jsonb = NULL,
    ns_records = NULL,
    mx_records = NULL,
    txt_records = NULL,
    spf_record = NULL,
    dmarc_record = NULL,
    dnssec_enabled = FALSE,
    resolved_ips = NULL
WHERE crawling_id = 2;


 SELECT cd.id, cd.realurl, d.domainname, c.user_agent, c.levels_crawling, cd.crawling_id, cd.domain_history_id
        FROM crawling_domain cd
        JOIN domain_history dh ON cd.domain_history_id = dh.id
        JOIN domains d ON dh.domain_id = d.id
        JOIN crawling c ON cd.crawling_id = c.id
        WHERE cd.id = 2 AND cd.realurl IS NOT NULL AND cd.enddate IS NULL AND c.is_active = TRUE;