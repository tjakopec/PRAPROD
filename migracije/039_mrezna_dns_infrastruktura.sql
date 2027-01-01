-- ADR 0125: Mrežna i DNS infrastruktura kao vrsta posla pobiranja.
-- Zadano isključena; vlasnik je uključuje u postavkama pobiranja.
-- Objedinjuje dosadašnju DNS sigurnost pošte (ADR 0099: DNSSEC,
-- SPF, DKIM, DMARC, MTA-STS, TLS-RPT, BIMI, CAA) s IPv6
-- spremnošću, ASN/pružateljem i ovisnošću o oblaku te HTTP/2 i
-- HTTP/3 (QUIC) podrškom. Javno samo agregati (udjeli i
-- koncentracija po ASN-u/pružatelju bez naziva domena).
-- Idempotentno.
ALTER TABLE crawling
    ADD COLUMN IF NOT EXISTS job_network_dns BOOLEAN NOT NULL
        DEFAULT FALSE;

ALTER TABLE crawling_domain
    ADD COLUMN IF NOT EXISTS network_dns_checked_at
        TIMESTAMP WITH TIME ZONE,
    ADD COLUMN IF NOT EXISTS network_dns_error TEXT;

-- Jedan zapis mjerenja po domeni pobiranja.
-- status: ok, bez-ip (nema A/AAAA), greska (završna, ADR 0105).
-- ipv6_reachable NULL znači da se dostupnost nije mogla
-- provjeriti (npr. stroj bez IPv6 izlaza), ne da ne radi.
-- http3_method: alt-svc / https-zapis / oboje; dokaz je najava
-- HTTP/3, ne puni QUIC dohvat.
CREATE TABLE IF NOT EXISTS domain_network_dns (
    id BIGSERIAL PRIMARY KEY,
    crawling_domain_id BIGINT NOT NULL UNIQUE
        REFERENCES crawling_domain(id) ON DELETE CASCADE,
    status VARCHAR(20) NOT NULL DEFAULT 'ok',
    host TEXT,
    ipv4_addresses TEXT[] NOT NULL DEFAULT '{}',
    ipv6_addresses TEXT[] NOT NULL DEFAULT '{}',
    ipv6_reachable BOOLEAN,
    ipv6_note TEXT,
    asn INTEGER,
    asn_name TEXT,
    asn_country VARCHAR(2),
    ip_prefix TEXT,
    cloud_system_id INTEGER REFERENCES cloud_system(id),
    dnssec_enabled BOOLEAN,
    spf_record TEXT,
    dkim_selectors TEXT[] NOT NULL DEFAULT '{}',
    dmarc_record TEXT,
    mta_sts_record TEXT,
    tls_rpt_record TEXT,
    bimi_record TEXT,
    caa_records TEXT[] NOT NULL DEFAULT '{}',
    ns_records TEXT[] NOT NULL DEFAULT '{}',
    mx_records TEXT[] NOT NULL DEFAULT '{}',
    http2 BOOLEAN,
    http3 BOOLEAN,
    http3_method TEXT,
    alpn_protocol TEXT,
    alt_svc TEXT,
    note TEXT,
    error TEXT,
    checked_at TIMESTAMP WITH TIME ZONE NOT NULL
        DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_domain_network_dns_asn
    ON domain_network_dns (asn);
CREATE INDEX IF NOT EXISTS idx_domain_network_dns_cloud
    ON domain_network_dns (cloud_system_id);

GRANT SELECT, INSERT, UPDATE, DELETE ON domain_network_dns
    TO praprod;
GRANT USAGE, SELECT ON SEQUENCE domain_network_dns_id_seq
    TO praprod;
