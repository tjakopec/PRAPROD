-- ADR 0109: Skeniranje portova kao vrsta posla pobiranja.
-- Zadano isključena; vlasnik je uključuje u postavkama pobiranja.
-- Skenira se svih 65535 TCP i UDP portova polite tempom (nmap -T2),
-- domena/poddomena zasebno samo ako ima različit IP u istom
-- pobiranju. Ako poslužitelj/vatrozid zabranjuje čitanje portova
-- (filtered, odbijanje, blokada), to se zapisuje kao podatak, ne
-- kao greška koja se ponavlja (ADR 0105): zapiše se i ide se
-- dalje, novo pobiranje donosi novu provjeru. Šifrarnik portova
-- (broj + opis iz standardnih javnih/IANA opisa) hr/en, nepoznat
-- otvoreni port upisuje se automatski kao „čeka opis“.
-- Javno samo agregati, bez naziva domena i IP adresa.
-- Idempotentno.
ALTER TABLE crawling
    ADD COLUMN IF NOT EXISTS job_port_scan BOOLEAN NOT NULL
        DEFAULT FALSE;

ALTER TABLE crawling_domain
    ADD COLUMN IF NOT EXISTS ports_checked_at
        TIMESTAMP WITH TIME ZONE,
    ADD COLUMN IF NOT EXISTS ports_error TEXT;

-- Šifrarnik portova: code je „broj/protokol“ (npr. 443/tcp),
-- category je protokol (generički prikaz šifrarnika, ADR 0100).
CREATE TABLE IF NOT EXISTS port_type (
    id BIGSERIAL PRIMARY KEY,
    code VARCHAR(20) NOT NULL UNIQUE,
    port_number INT NOT NULL CHECK (port_number BETWEEN 1 AND 65535),
    protocol VARCHAR(3) NOT NULL CHECK (protocol IN ('tcp','udp')),
    category VARCHAR(10) NOT NULL DEFAULT 'tcp',
    name_hr TEXT,
    name_en TEXT,
    description_hr TEXT,
    description_en TEXT,
    description_status VARCHAR(20) NOT NULL DEFAULT 'ceka-opis'
        CHECK (description_status IN ('potpun','ceka-opis')),
    first_seen_at TIMESTAMP WITH TIME ZONE NOT NULL
        DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMP WITH TIME ZONE NOT NULL
        DEFAULT CURRENT_TIMESTAMP,
    sort_order INT NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (port_number, protocol)
);

-- Jedan zapis skeniranja po domeni pobiranja: IP, ishod i sažetak
-- stanja portova. status: running (u tijeku), ok, filtered
-- (vatrozid zabranjuje čitanje), bez-ip, privatna-ip, kopija
-- (isti IP kao druga domena istog pobiranja), greska.
CREATE TABLE IF NOT EXISTS domain_port_scan (
    id BIGSERIAL PRIMARY KEY,
    crawling_domain_id BIGINT NOT NULL UNIQUE
        REFERENCES crawling_domain(id) ON DELETE CASCADE,
    ip_address INET,
    status VARCHAR(20) NOT NULL DEFAULT 'running',
    source_domain_id BIGINT
        REFERENCES crawling_domain(id) ON DELETE SET NULL,
    tcp_open INT NOT NULL DEFAULT 0,
    tcp_filtered INT NOT NULL DEFAULT 0,
    tcp_closed INT NOT NULL DEFAULT 0,
    udp_open INT NOT NULL DEFAULT 0,
    udp_open_filtered INT NOT NULL DEFAULT 0,
    udp_filtered INT NOT NULL DEFAULT 0,
    udp_closed INT NOT NULL DEFAULT 0,
    duration_s NUMERIC(12,2),
    tool TEXT,
    note TEXT,
    started_at TIMESTAMP WITH TIME ZONE NOT NULL
        DEFAULT CURRENT_TIMESTAMP,
    finished_at TIMESTAMP WITH TIME ZONE
);
CREATE INDEX IF NOT EXISTS idx_domain_port_scan_ip
    ON domain_port_scan (ip_address);

-- Otvoreni (i UDP open|filtered) portovi domene; vezna tablica
-- na šifrarnik portova.
CREATE TABLE IF NOT EXISTS domain_open_port (
    id BIGSERIAL PRIMARY KEY,
    crawling_domain_id BIGINT NOT NULL
        REFERENCES crawling_domain(id) ON DELETE CASCADE,
    port_type_id BIGINT NOT NULL
        REFERENCES port_type(id) ON DELETE CASCADE,
    protocol VARCHAR(3) NOT NULL CHECK (protocol IN ('tcp','udp')),
    port_number INT NOT NULL CHECK (port_number BETWEEN 1 AND 65535),
    state VARCHAR(20) NOT NULL DEFAULT 'open',
    service TEXT,
    evidence TEXT,
    detected_at TIMESTAMP WITH TIME ZONE NOT NULL
        DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (crawling_domain_id, protocol, port_number)
);
CREATE INDEX IF NOT EXISTS idx_domain_open_port_cd
    ON domain_open_port (crawling_domain_id);
CREATE INDEX IF NOT EXISTS idx_domain_open_port_type
    ON domain_open_port (port_type_id);

-- Početni šifrarnik: uobičajeni portovi, nazivi usluga i opisi
-- prema standardnim javnim (IANA) opisima.
INSERT INTO port_type
    (code, port_number, protocol, category, name_hr, name_en,
     description_hr, description_en, description_status, sort_order)
VALUES
 ('21/tcp',21,'tcp','tcp','FTP','FTP','Prijenos datoteka (upravljačka veza).','File Transfer Protocol (control).','potpun',21),
 ('22/tcp',22,'tcp','tcp','SSH','SSH','Sigurna ljuska, udaljena prijava i prijenos datoteka.','Secure Shell, remote login and file transfer.','potpun',22),
 ('23/tcp',23,'tcp','tcp','Telnet','Telnet','Udaljeni terminal bez šifriranja.','Unencrypted remote terminal.','potpun',23),
 ('25/tcp',25,'tcp','tcp','SMTP','SMTP','Slanje e-pošte između poslužitelja.','Mail transfer between servers.','potpun',25),
 ('53/tcp',53,'tcp','tcp','DNS','DNS','Sustav naziva domena (TCP).','Domain Name System (TCP).','potpun',53),
 ('53/udp',53,'udp','udp','DNS','DNS','Sustav naziva domena (UDP).','Domain Name System (UDP).','potpun',53),
 ('67/udp',67,'udp','udp','DHCP poslužitelj','DHCP server','Dodjela IP adresa (poslužitelj).','IP address assignment (server).','potpun',67),
 ('68/udp',68,'udp','udp','DHCP klijent','DHCP client','Dodjela IP adresa (klijent).','IP address assignment (client).','potpun',68),
 ('69/udp',69,'udp','udp','TFTP','TFTP','Jednostavan prijenos datoteka bez prijave.','Trivial file transfer without login.','potpun',69),
 ('80/tcp',80,'tcp','tcp','HTTP','HTTP','Mrežne stranice bez šifriranja.','Web pages without encryption.','potpun',80),
 ('110/tcp',110,'tcp','tcp','POP3','POP3','Preuzimanje e-pošte.','Mail retrieval.','potpun',110),
 ('111/tcp',111,'tcp','tcp','RPCbind','RPCbind','Preslikavanje RPC usluga.','RPC service mapping.','potpun',111),
 ('111/udp',111,'udp','udp','RPCbind','RPCbind','Preslikavanje RPC usluga (UDP).','RPC service mapping (UDP).','potpun',111),
 ('123/udp',123,'udp','udp','NTP','NTP','Sinkronizacija vremena.','Time synchronisation.','potpun',123),
 ('135/tcp',135,'tcp','tcp','MS RPC','MS RPC','Microsoft udaljeni pozivi procedura.','Microsoft remote procedure calls.','potpun',135),
 ('137/udp',137,'udp','udp','NetBIOS imena','NetBIOS name','NetBIOS usluga imena.','NetBIOS name service.','potpun',137),
 ('138/udp',138,'udp','udp','NetBIOS datagram','NetBIOS datagram','NetBIOS datagramska usluga.','NetBIOS datagram service.','potpun',138),
 ('139/tcp',139,'tcp','tcp','NetBIOS sesija','NetBIOS session','NetBIOS sesijska usluga.','NetBIOS session service.','potpun',139),
 ('143/tcp',143,'tcp','tcp','IMAP','IMAP','Pristup e-pošti na poslužitelju.','Mail access on the server.','potpun',143),
 ('161/udp',161,'udp','udp','SNMP','SNMP','Upravljanje mrežnim uređajima.','Network device management.','potpun',161),
 ('162/udp',162,'udp','udp','SNMP trap','SNMP trap','Obavijesti mrežnih uređaja.','Network device notifications.','potpun',162),
 ('389/tcp',389,'tcp','tcp','LDAP','LDAP','Imenik, npr. prijava korisnika ustanove.','Directory service, e.g. institutional login.','potpun',389),
 ('389/udp',389,'udp','udp','LDAP','LDAP','Imenik (UDP).','Directory service (UDP).','potpun',389),
 ('443/tcp',443,'tcp','tcp','HTTPS','HTTPS','Mrežne stranice sa šifriranjem (TLS).','Web pages with encryption (TLS).','potpun',443),
 ('443/udp',443,'udp','udp','HTTPS/QUIC','HTTPS/QUIC','Mrežne stranice preko QUIC/HTTP3.','Web over QUIC/HTTP3.','potpun',443),
 ('445/tcp',445,'tcp','tcp','SMB','SMB','Dijeljenje datoteka i pisača (Windows).','File and printer sharing (Windows).','potpun',445),
 ('465/tcp',465,'tcp','tcp','SMTPS','SMTPS','Slanje e-pošte uz TLS.','Mail submission over TLS.','potpun',465),
 ('500/udp',500,'udp','udp','IPsec/IKE','IPsec/IKE','Razmjena ključeva za VPN.','VPN key exchange.','potpun',500),
 ('514/udp',514,'udp','udp','Syslog','Syslog','Slanje zapisnika sustava.','System log sending.','potpun',514),
 ('587/tcp',587,'tcp','tcp','SMTP predaja','SMTP submission','Predaja e-pošte od klijenta.','Mail submission from clients.','potpun',587),
 ('631/tcp',631,'tcp','tcp','IPP/CUPS','IPP/CUPS','Ispis preko mreže.','Network printing.','potpun',631),
 ('636/tcp',636,'tcp','tcp','LDAPS','LDAPS','Imenik uz TLS.','Directory service over TLS.','potpun',636),
 ('993/tcp',993,'tcp','tcp','IMAPS','IMAPS','Pristup e-pošti uz TLS.','Mail access over TLS.','potpun',993),
 ('995/tcp',995,'tcp','tcp','POP3S','POP3S','Preuzimanje e-pošte uz TLS.','Mail retrieval over TLS.','potpun',995),
 ('1194/udp',1194,'udp','udp','OpenVPN','OpenVPN','VPN tunel OpenVPN.','OpenVPN tunnel.','potpun',1194),
 ('1433/tcp',1433,'tcp','tcp','MS SQL','MS SQL','Microsoft SQL Server baza podataka.','Microsoft SQL Server database.','potpun',1433),
 ('1521/tcp',1521,'tcp','tcp','Oracle','Oracle','Oracle baza podataka.','Oracle database.','potpun',1521),
 ('1723/tcp',1723,'tcp','tcp','PPTP','PPTP','Stari VPN protokol.','Legacy VPN protocol.','potpun',1723),
 ('2049/tcp',2049,'tcp','tcp','NFS','NFS','Mrežni datotečni sustav.','Network File System.','potpun',2049),
 ('2049/udp',2049,'udp','udp','NFS','NFS','Mrežni datotečni sustav (UDP).','Network File System (UDP).','potpun',2049),
 ('2082/tcp',2082,'tcp','tcp','cPanel','cPanel','Upravljačka ploča hostinga.','Hosting control panel.','potpun',2082),
 ('2083/tcp',2083,'tcp','tcp','cPanel TLS','cPanel TLS','Upravljačka ploča hostinga uz TLS.','Hosting control panel over TLS.','potpun',2083),
 ('3306/tcp',3306,'tcp','tcp','MySQL/MariaDB','MySQL/MariaDB','MySQL/MariaDB baza podataka.','MySQL/MariaDB database.','potpun',3306),
 ('3389/tcp',3389,'tcp','tcp','RDP','RDP','Udaljena radna površina (Windows).','Remote desktop (Windows).','potpun',3389),
 ('5060/udp',5060,'udp','udp','SIP','SIP','Internetska telefonija (signalizacija).','Internet telephony signalling.','potpun',5060),
 ('5060/tcp',5060,'tcp','tcp','SIP','SIP','Internetska telefonija (signalizacija, TCP).','Internet telephony signalling (TCP).','potpun',5060),
 ('5432/tcp',5432,'tcp','tcp','PostgreSQL','PostgreSQL','PostgreSQL baza podataka.','PostgreSQL database.','potpun',5432),
 ('5900/tcp',5900,'tcp','tcp','VNC','VNC','Udaljena radna površina (VNC).','Remote desktop (VNC).','potpun',5900),
 ('8000/tcp',8000,'tcp','tcp','HTTP alternativni','HTTP alternate','Mrežni poslužitelj na alternativnom portu.','Web server on an alternate port.','potpun',8000),
 ('8080/tcp',8080,'tcp','tcp','HTTP proxy/alternativni','HTTP proxy/alternate','Mrežni poslužitelj ili proxy na alternativnom portu.','Web server or proxy on an alternate port.','potpun',8080),
 ('8443/tcp',8443,'tcp','tcp','HTTPS alternativni','HTTPS alternate','Mrežni poslužitelj uz TLS na alternativnom portu.','Web server over TLS on an alternate port.','potpun',8443),
 ('27017/tcp',27017,'tcp','tcp','MongoDB','MongoDB','MongoDB baza podataka.','MongoDB database.','potpun',27017)
ON CONFLICT (code) DO NOTHING;

GRANT SELECT, INSERT, UPDATE, DELETE ON port_type,
    domain_port_scan, domain_open_port TO praprod;
GRANT USAGE, SELECT ON SEQUENCE port_type_id_seq,
    domain_port_scan_id_seq, domain_open_port_id_seq TO praprod;
