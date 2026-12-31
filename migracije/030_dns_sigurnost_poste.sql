-- ADR 0099: DNS sigurnost pošte po domeni/poddomene pobiranja.
-- MX/SPF/DMARC/DNSSEC već postoje (vlasnikova shema); dodaju se
-- DKIM selektori, MTA-STS (zapis + policy), TLS-RPT, BIMI, CAA i
-- vrijeme mjerenja. Sirovi zapisi ostaju dokaz; tumačenje slabih
-- točaka radi tvrdnje/dns_posta_procjena.py. Idempotentno, bez
-- DROP-a podataka.
ALTER TABLE crawling_domain
    ADD COLUMN IF NOT EXISTS dkim_selectors TEXT[],
    ADD COLUMN IF NOT EXISTS mta_sts_record TEXT,
    ADD COLUMN IF NOT EXISTS mta_sts_policy TEXT,
    ADD COLUMN IF NOT EXISTS tls_rpt_record TEXT,
    ADD COLUMN IF NOT EXISTS bimi_record TEXT,
    ADD COLUMN IF NOT EXISTS caa_records TEXT[],
    ADD COLUMN IF NOT EXISTS mail_security_checked_at TIMESTAMPTZ;
