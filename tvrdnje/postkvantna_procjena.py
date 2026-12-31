"""Procjena postkvantne spremnosti domene iz mjerenja (ADR 0087).

Čista funkcija nad zadnjim mjerenjem domain_pq_tls: ocjena +
nalazi (kritično / upozorenje / dobro) s razlogom zašto je nešto
slaba točka i konkretnim korakom što napraviti, hr/en.

Osnova: zajednička izjava američkih agencija o postkvantnoj
kriptografiji (ODNI/ONCD/NSA/CISA/NIST, prosinac 2026. — najhitnije
ukloniti DSA, zastarjele DH grupe i pairing ECC, brzo prijeći i s
krivulja manjih od P-384), NIST FIPS 203/204/205 (ML-KEM, ML-DSA,
SLH-DSA), NIST IR 8547 (kvantno ranjivi algoritmi deprecated nakon
2030., disallowed nakon 2035.) i preporuke EU/ENISA (hibridna
rješenja, kripto-agilnost, popis kriptografskih ovisnosti).
"""
import datetime
import re

IZVORI = {
    "nsa": "NSA/USG joint statement on post-quantum cryptography (2026)",
    "nist": "NIST FIPS 203/204/205, IR 8547",
    "enisa": "ENISA/ECCG post-quantum cryptography recommendations",
}

OCJENE = {
    "spremna": {"hr": "Spremna", "en": "Ready"},
    "djelomicno": {"hr": "Djelomično spremna", "en": "Partially ready"},
    "nije": {"hr": "Nije spremna", "en": "Not ready"},
    "nepoznato": {"hr": "Nepoznato (nema mjerenja)",
                  "en": "Unknown (no measurement)"},
}

RAZINE = {
    "kriticno": {"hr": "Kritično", "en": "Critical"},
    "upozorenje": {"hr": "Upozorenje", "en": "Warning"},
    "dobro": {"hr": "Dobro", "en": "Good"},
}

# kod -> (razina, izvor, hr naslov/zasto/sto, en naslov/zasto/sto)
# {x} se zamjenjuje izmjerenom vrijednošću.
NALAZI = {
    "nema_mjerenja": ("upozorenje", "enisa",
        ("Nema postkvantnog mjerenja",
         "Bez mjerenja ne zna se podržava li poslužitelj postkvantnu "
         "razmjenu ključa, pa se slabe točke ne mogu utvrditi.",
         "Uključiti vrstu posla „postkvantna spremnost“ na pobiranju "
         "i pričekati mjerenje; u inventuru kriptografije (CBOM) "
         "upisati TLS biblioteku i verziju poslužitelja."),
        ("No post-quantum measurement",
         "Without a measurement it is unknown whether the server "
         "supports post-quantum key exchange, so weak points cannot "
         "be identified.",
         "Enable the “post-quantum readiness” job type on the "
         "crawling and wait for the measurement; record the TLS "
         "library and server version in the cryptography inventory "
         "(CBOM).")),
    "greska_mjerenja": ("upozorenje", "enisa",
        ("Mjerenje nije uspjelo: {x}",
         "Poslužitelj nije odgovorio na TLS spajanje na portu 443, "
         "pa se spremnost ne može ocijeniti. Ako domena namjerno "
         "nema HTTPS, to je samo po sebi slaba točka.",
         "Provjeriti radi li HTTPS na portu 443 i je li certifikat "
         "valjan; zatim ponoviti mjerenje."),
        ("Measurement failed: {x}",
         "The server did not answer a TLS connection on port 443, "
         "so readiness cannot be assessed. If the domain "
         "intentionally has no HTTPS, that itself is a weak point.",
         "Check that HTTPS works on port 443 and the certificate "
         "is valid, then repeat the measurement.")),
    "pq_standard": ("dobro", "nist",
        ("Podržana hibridna grupa X25519MLKEM768",
         "Razmjena ključa kombinira X25519 i ML-KEM-768 (FIPS 203), "
         "pa snimljeni promet ostaje zaštićen i od budućeg kvantnog "
         "računala (harvest-now-decrypt-later).",
         "Ništa hitno: pratiti da i izvorni poslužitelj (origin) iza "
         "eventualnog CDN-a podržava istu grupu i planirati "
         "certifikat s ML-DSA potpisom kad ga izdavatelj ponudi."),
        ("Hybrid group X25519MLKEM768 supported",
         "Key exchange combines X25519 and ML-KEM-768 (FIPS 203), "
         "so recorded traffic stays protected from a future "
         "quantum computer (harvest-now-decrypt-later).",
         "Nothing urgent: make sure the origin server behind any "
         "CDN supports the same group and plan an ML-DSA-signed "
         "certificate once the issuer offers one.")),
    "pq_draft": ("upozorenje", "nist",
        ("Samo zastarjela draft grupa X25519Kyber768Draft00",
         "Kyber draft nije standard; preglednici i biblioteke "
         "prelaze na standardni ML-KEM (FIPS 203), pa će draft "
         "podrška prestati vrijediti i promet opet biti ranjiv na "
         "snimanje sada i dešifriranje kasnije.",
         "Nadograditi TLS biblioteku (npr. OpenSSL 3.5+ ili Go "
         "1.24+) i uključiti standardnu grupu X25519MLKEM768."),
        ("Only the obsolete draft group X25519Kyber768Draft00",
         "The Kyber draft is not a standard; browsers and libraries "
         "are moving to standard ML-KEM (FIPS 203), so draft "
         "support will stop counting and traffic becomes vulnerable "
         "to harvest-now-decrypt-later again.",
         "Upgrade the TLS library (e.g. OpenSSL 3.5+ or Go 1.24+) "
         "and enable the standard X25519MLKEM768 group.")),
    "pq_nema": ("kriticno", "nsa",
        ("Nema postkvantne razmjene ključa",
         "Klasična razmjena ključa (ECDHE/RSA) bit će probijena "
         "kvantnim računalom; promet se može snimiti danas i "
         "dešifrirati kasnije (harvest-now-decrypt-later), što je "
         "najhitniji rizik prema zajedničkoj izjavi agencija.",
         "Nadograditi TLS biblioteku na verziju s ML-KEM podrškom "
         "(OpenSSL 3.5+, Go 1.24+ ili noviji poslužitelj/CDN) i "
         "uključiti hibridnu grupu X25519MLKEM768 na rubu i na "
         "izvornom poslužitelju."),
        ("No post-quantum key exchange",
         "Classical key exchange (ECDHE/RSA) will be broken by a "
         "quantum computer; traffic can be recorded today and "
         "decrypted later (harvest-now-decrypt-later), the most "
         "urgent risk in the agencies' joint statement.",
         "Upgrade the TLS library to a version with ML-KEM support "
         "(OpenSSL 3.5+, Go 1.24+ or a newer server/CDN) and enable "
         "the hybrid X25519MLKEM768 group at the edge and on the "
         "origin server.")),
    "tls13": ("dobro", "nist",
        ("TLS 1.3",
         "Postkvantne grupe razmjene ključa definirane su za TLS "
         "1.3; starije verzije ih ne mogu pregovarati.",
         "Isključiti TLS 1.2 i starije čim klijenti to dopuste."),
        ("TLS 1.3",
         "Post-quantum key-exchange groups are defined for TLS 1.3; "
         "older versions cannot negotiate them.",
         "Disable TLS 1.2 and older as soon as clients allow.")),
    "tls12": ("upozorenje", "nist",
        ("Dogovorena verzija je {x}",
         "TLS 1.2 ne pregovara postkvantne grupe razmjene ključa, "
         "pa veza ostaje klasična i ranjiva na snimanje i kasnije "
         "dešifriranje.",
         "Uključiti TLS 1.3 na poslužitelju (nadogradnja TLS "
         "biblioteke/poslužitelja) i provjeriti da ga ništa ispred "
         "poslužitelja ne spušta na 1.2."),
        ("Negotiated version is {x}",
         "TLS 1.2 does not negotiate post-quantum key-exchange "
         "groups, so the connection stays classical and vulnerable "
         "to harvest-now-decrypt-later.",
         "Enable TLS 1.3 on the server (TLS library/server "
         "upgrade) and check nothing in front of it downgrades "
         "to 1.2.")),
    "tls_star": ("kriticno", "nist",
        ("Zastarjela TLS verzija {x}",
         "TLS 1.1 i starije verzije zabranjene su već klasično "
         "(ranjivosti, slabi cipheri) i ne mogu postkvantnu "
         "razmjenu ključa.",
         "Odmah isključiti TLS 1.1 i starije, uključiti TLS 1.3 s "
         "hibridnom grupom X25519MLKEM768."),
        ("Obsolete TLS version {x}",
         "TLS 1.1 and older are already prohibited classically "
         "(vulnerabilities, weak ciphers) and cannot do "
         "post-quantum key exchange.",
         "Disable TLS 1.1 and older immediately, enable TLS 1.3 "
         "with the hybrid X25519MLKEM768 group.")),
    "cipher_dobar": ("dobro", "nist",
        ("Simetrični cipher {x}",
         "AES-256 i ChaCha20-Poly1305 zadržavaju dovoljnu snagu i "
         "protiv kvantnog pretraživanja ključa (Grover).",
         "Zadržati; u CNSA 2.0 profilu cilj je AES-256."),
        ("Symmetric cipher {x}",
         "AES-256 and ChaCha20-Poly1305 keep enough strength "
         "against quantum key search (Grover).",
         "Keep it; the CNSA 2.0 profile targets AES-256.")),
    "cipher_aes128": ("upozorenje", "nist",
        ("Simetrični cipher {x} (128 bitova)",
         "Groverov algoritam prepolovljuje efektivnu snagu, pa "
         "AES-128 kvantno vrijedi oko 64 bita; za dugotrajno "
         "osjetljive podatke to je premalo.",
         "Preferirati AES-256-GCM (ili ChaCha20-Poly1305) u "
         "redoslijedu ciphera poslužitelja."),
        ("Symmetric cipher {x} (128 bits)",
         "Grover's algorithm halves effective strength, so AES-128 "
         "is worth about 64 bits quantumly; too little for "
         "long-lived sensitive data.",
         "Prefer AES-256-GCM (or ChaCha20-Poly1305) in the "
         "server cipher order.")),
    "cipher_slab": ("kriticno", "nsa",
        ("Slab cipher {x}",
         "Zastarjeli cipheri (3DES, RC4, DES, NULL, EXPORT) "
         "probijeni su već klasično i moraju se ukloniti prije "
         "bilo kakve postkvantne nadogradnje.",
         "Isključiti slabe cipherse i ostaviti samo TLS 1.3 "
         "cipherse (AES-256-GCM, ChaCha20-Poly1305, AES-128-GCM)."),
        ("Weak cipher {x}",
         "Obsolete ciphers (3DES, RC4, DES, NULL, EXPORT) are "
         "already broken classically and must be removed before "
         "any post-quantum upgrade.",
         "Disable weak ciphers and keep only TLS 1.3 ciphers "
         "(AES-256-GCM, ChaCha20-Poly1305, AES-128-GCM).")),
    "cert_pq": ("dobro", "nist",
        ("Certifikat s postkvantnim potpisom ({x})",
         "Potpis certifikata (ML-DSA/SLH-DSA, FIPS 204/205) ne može "
         "se krivotvoriti kvantnim računalom.",
         "Zadržati i pratiti podršku preglednika i izdavatelja."),
        ("Certificate with a post-quantum signature ({x})",
         "The certificate signature (ML-DSA/SLH-DSA, FIPS 204/205) "
         "cannot be forged by a quantum computer.",
         "Keep it and follow browser and issuer support.")),
    "cert_klasicni": ("upozorenje", "nist",
        ("Klasični potpis certifikata ({x})",
         "RSA/ECDSA/Ed25519 potpis kvantno se može krivotvoriti, pa "
         "će se poslužitelj moći lažno predstavljati; to je manje "
         "hitno od razmjene ključa jer vrijedi tek kad kvantno "
         "računalo postoji, ali migracija traje.",
         "Planirati certifikat s ML-DSA potpisom čim ga izdavatelj "
         "i preglednici podrže; dotad kratka valjanost certifikata "
         "i automatska obnova (ACME)."),
        ("Classical certificate signature ({x})",
         "An RSA/ECDSA/Ed25519 signature can be forged quantumly, "
         "so the server could be impersonated; less urgent than "
         "key exchange because it matters only once a quantum "
         "computer exists, but migration takes time.",
         "Plan an ML-DSA-signed certificate as soon as issuers and "
         "browsers support it; until then use short-lived "
         "certificates with automatic renewal (ACME).")),
    "cert_sha1": ("kriticno", "nsa",
        ("Certifikat potpisan slabim sažetkom ({x})",
         "SHA-1/MD5 potpis probijen je klasično (kolizije) i "
         "preglednici ga odbijaju.",
         "Odmah izdati novi certifikat s SHA-256 ili jačim "
         "potpisom."),
        ("Certificate signed with a weak digest ({x})",
         "A SHA-1/MD5 signature is broken classically (collisions) "
         "and browsers reject it.",
         "Issue a new certificate with a SHA-256 or stronger "
         "signature immediately.")),
    "cert_dsa": ("kriticno", "nsa",
        ("DSA u certifikatu ({x})",
         "Zajednička izjava agencija traži da se DSA ukloni "
         "najhitnije, prije ostalih klasičnih algoritama.",
         "Odmah zamijeniti certifikat i ključ (ECDSA P-384 ili RSA "
         "3072 prijelazno, ML-DSA kad bude dostupan) i isključiti "
         "DSA u TLS konfiguraciji."),
        ("DSA in the certificate ({x})",
         "The agencies' joint statement asks for DSA to be removed "
         "most urgently, before other classical algorithms.",
         "Replace the certificate and key immediately (ECDSA P-384 "
         "or RSA 3072 transitionally, ML-DSA when available) and "
         "disable DSA in the TLS configuration.")),
    "kljuc_rsa_mali": ("kriticno", "nist",
        ("RSA ključ od {x} bitova",
         "RSA ispod 2048 bitova slab je već klasično, a kvantno "
         "(Shor) pada bez obzira na veličinu.",
         "Izdati novi ključ: prijelazno RSA 3072 ili ECDSA P-384, "
         "uz plan prelaska na ML-DSA."),
        ("RSA key of {x} bits",
         "RSA below 2048 bits is weak already classically, and "
         "quantumly (Shor) it falls regardless of size.",
         "Issue a new key: transitionally RSA 3072 or ECDSA P-384, "
         "with a plan to move to ML-DSA.")),
    "kljuc_krivulja_mala": ("upozorenje", "nsa",
        ("Krivulja manja od P-384 ({x} bitova)",
         "Izjava agencija traži brz prijelaz s krivulja manjih od "
         "P-384/P-521 (P-256, Ed25519) jer su prve na udaru "
         "kvantnog napada na eliptičke krivulje.",
         "Prijelazno prijeći na ECDSA P-384, a razmjenu ključa "
         "odmah zaštititi hibridnom grupom X25519MLKEM768."),
        ("Curve smaller than P-384 ({x} bits)",
         "The agencies' statement asks for a fast move away from "
         "curves smaller than P-384/P-521 (P-256, Ed25519) because "
         "they are first in line for a quantum attack on elliptic "
         "curves.",
         "Move transitionally to ECDSA P-384, and protect key "
         "exchange immediately with the hybrid X25519MLKEM768 "
         "group.")),
    "cert_istekao": ("kriticno", "enisa",
        ("Certifikat je istekao ({x})",
         "Istekli certifikat preglednici odbijaju, a obnova je "
         "prilika za jači ključ i pripremu postkvantnog potpisa.",
         "Odmah obnoviti certifikat, uključiti automatsku obnovu "
         "(ACME) i nadzor isteka."),
        ("Certificate has expired ({x})",
         "Browsers reject an expired certificate, and renewal is "
         "the opportunity for a stronger key and preparation for "
         "a post-quantum signature.",
         "Renew the certificate immediately, enable automatic "
         "renewal (ACME) and expiry monitoring.")),
    "cert_istice": ("upozorenje", "enisa",
        ("Certifikat istječe uskoro ({x})",
         "Kratak rok do isteka znači rizik prekida i žurbe umjesto "
         "planirane migracije ključa.",
         "Obnoviti certifikat i uključiti automatsku obnovu "
         "(ACME)."),
        ("Certificate expires soon ({x})",
         "A short time to expiry means outage risk and rushing "
         "instead of a planned key migration.",
         "Renew the certificate and enable automatic renewal "
         "(ACME).")),
    "cert_san": ("kriticno", "enisa",
        ("Certifikat ne pokriva mjereni host {x}",
         "SAN popis certifikata ne sadrži host, pa preglednici "
         "javljaju pogrešku i veza nije vjerodostojna.",
         "Izdati certifikat koji u SAN-u sadrži host (i www "
         "varijantu ako se koristi)."),
        ("Certificate does not cover the measured host {x}",
         "The certificate SAN list does not contain the host, so "
         "browsers report an error and the connection is not "
         "trustworthy.",
         "Issue a certificate whose SAN contains the host (and the "
         "www variant if used).")),
    "cloud_rub": ("upozorenje", "enisa",
        ("Mjerenje vidi rub cloud sustava ({x})",
         "Postkvantna podrška izmjerena je na rubu CDN-a; veza od "
         "ruba do izvornog poslužitelja (origin) može i dalje biti "
         "klasična i snimljiva.",
         "Provjeriti i uključiti X25519MLKEM768 i TLS 1.3 i na "
         "izvornom poslužitelju te šifriranje rub–origin."),
        ("Measurement sees the cloud system edge ({x})",
         "Post-quantum support was measured at the CDN edge; the "
         "edge-to-origin connection may still be classical and "
         "recordable.",
         "Check and enable X25519MLKEM768 and TLS 1.3 on the "
         "origin server too, with edge-to-origin encryption.")),
}


def _vrijednost(mjerenje, *kljucevi):
    for k in kljucevi:
        v = mjerenje.get(k)
        if v not in (None, "", []):
            return v
    return None


def _datum(v):
    if isinstance(v, datetime.datetime):
        return v if v.tzinfo else v.replace(tzinfo=datetime.timezone.utc)
    if isinstance(v, str) and v:
        try:
            return datetime.datetime.fromisoformat(
                v.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def _san_pokriva(san, host):
    if not san or not host:
        return None
    for ime in san:
        ime = str(ime).lower()
        if ime == host.lower():
            return True
        if ime.startswith("*.") and host.lower().endswith(ime[1:]) \
                and host.lower().count(".") == ime.count("."):
            return True
    return False


def procjeni(mjerenje, lang="hr", sada=None):
    """Ocjena + nalazi za jedno mjerenje (dict s pq_* ili golim
    poljima domain_pq_tls). Vraća dict: ocjena (kod), ocjena_tekst,
    nalazi [{kod, razina, razina_tekst, naslov, zasto, sto, izvor}]."""
    lang = "en" if lang == "en" else "hr"
    sada = sada or datetime.datetime.now(datetime.timezone.utc)
    kodovi = []          # (kod, x)

    def dodaj(kod, x=""):
        kodovi.append((kod, str(x)))

    grupe = _vrijednost(mjerenje, "pq_groups") or []
    if isinstance(grupe, str):
        grupe = [g.strip() for g in grupe.split(",") if g.strip()]
    tls = _vrijednost(mjerenje, "pq_tls_version", "tls_version")
    cipher = _vrijednost(mjerenje, "pq_cipher", "cipher")
    potpis = _vrijednost(mjerenje, "pq_cert_signature_algorithm",
                         "cert_signature_algorithm")
    kljuc_alg = _vrijednost(mjerenje, "pq_cert_public_key_algorithm",
                            "cert_public_key_algorithm")
    kljuc_vel = _vrijednost(mjerenje, "pq_cert_key_size", "cert_key_size")
    greska = _vrijednost(mjerenje, "pq_error", "error")
    mjereno = _vrijednost(mjerenje, "pq_measured_at", "measured_at",
                          "pq_mjerenja")
    host = _vrijednost(mjerenje, "pq_hostname", "hostname")
    san = _vrijednost(mjerenje, "pq_cert_san", "cert_san")

    if not mjereno and not grupe and not tls:
        dodaj("nema_mjerenja")
        ocjena = "nepoznato"
    else:
        if greska and not tls and not grupe:
            dodaj("greska_mjerenja", str(greska)[:120])
        if "X25519MLKEM768" in grupe:
            dodaj("pq_standard")
        elif "X25519Kyber768Draft00" in grupe:
            dodaj("pq_draft")
        elif mjereno and tls:
            dodaj("pq_nema")
        if tls:
            if "1.3" in str(tls):
                dodaj("tls13")
            elif "1.2" in str(tls):
                dodaj("tls12", tls)
            else:
                dodaj("tls_star", tls)
        if cipher:
            c = str(cipher).upper()
            if any(s in c for s in ("3DES", "DES-CBC", "RC4", "NULL",
                                    "EXPORT", "MD5")):
                dodaj("cipher_slab", cipher)
            elif "AES_128" in c or "AES128" in c:
                dodaj("cipher_aes128", cipher)
            elif "AES_256" in c or "AES256" in c or "CHACHA20" in c:
                dodaj("cipher_dobar", cipher)
        tekst_potpis = f"{potpis or ''} {kljuc_alg or ''}".lower()
        if "dsa" in tekst_potpis and "ecdsa" not in tekst_potpis \
                and "ml-dsa" not in tekst_potpis:
            dodaj("cert_dsa", potpis or kljuc_alg)
        elif any(s in tekst_potpis for s in ("ml-dsa", "mldsa",
                                             "slh-dsa", "slhdsa",
                                             "dilithium", "sphincs")):
            dodaj("cert_pq", potpis or kljuc_alg)
        elif any(s in tekst_potpis for s in ("sha1", "sha-1", "md5")):
            dodaj("cert_sha1", potpis)
        elif potpis or kljuc_alg:
            dodaj("cert_klasicni", potpis or kljuc_alg)
        try:
            vel = int(kljuc_vel) if kljuc_vel is not None else None
        except (TypeError, ValueError):
            vel = None
        if vel is not None and "rsa" in tekst_potpis and vel < 2048:
            dodaj("kljuc_rsa_mali", vel)
        if vel is not None and vel < 384 and any(
                s in tekst_potpis for s in ("ec", "ed25519", "x25519")):
            dodaj("kljuc_krivulja_mala", vel)
        istice = _datum(_vrijednost(mjerenje, "pq_cert_not_after",
                                    "cert_not_after"))
        if istice:
            if istice < sada:
                dodaj("cert_istekao", istice.date().isoformat())
            elif istice < sada + datetime.timedelta(days=30):
                dodaj("cert_istice", istice.date().isoformat())
        if _san_pokriva(san, host) is False:
            dodaj("cert_san", host)
        cloud = _vrijednost(mjerenje, "cloud_name_hr", "cloud_code",
                            "geo_cloud_name_hr", "geo_cloud_code")
        if cloud:
            dodaj("cloud_rub", cloud)
        razine = {NALAZI[k][0] for k, _ in kodovi}
        if "X25519MLKEM768" in grupe and "kriticno" not in razine:
            ocjena = "spremna"
        elif grupe:
            ocjena = "djelomicno"
        elif mjereno and (tls or greska):
            ocjena = "nije" if tls else "nepoznato"
        else:
            ocjena = "nepoznato"

    redoslijed = {"kriticno": 0, "upozorenje": 1, "dobro": 2}
    nalazi = []
    for kod, x in sorted(kodovi, key=lambda kx: redoslijed[NALAZI[kx[0]][0]]):
        razina, izvor, hr, en = NALAZI[kod]
        naslov, zasto, sto = en if lang == "en" else hr
        nalazi.append({
            "kod": kod, "razina": razina,
            "razina_tekst": RAZINE[razina][lang],
            "naslov": naslov.format(x=x), "zasto": zasto.format(x=x),
            "sto": sto.format(x=x), "izvor": IZVORI[izvor]})
    return {"ocjena": ocjena, "ocjena_tekst": OCJENE[ocjena][lang],
            "nalazi": nalazi}


def agregat(mjerenja, lang="hr"):
    """Zbroj ocjena i slabih točaka (kritično/upozorenje) preko
    zadnjih mjerenja domena — samo agregati, bez imena domena."""
    ocjene, slabe = {}, {}
    for m in mjerenja:
        p = procjeni(m, lang)
        ocjene[p["ocjena"]] = ocjene.get(p["ocjena"], 0) + 1
        for n in p["nalazi"]:
            if n["razina"] in ("kriticno", "upozorenje"):
                slabe[n["kod"]] = slabe.get(n["kod"], 0) + 1
    return {"ocjene": ocjene,
            "slabe_tocke": [{"kod": k, "n": n} for k, n in
                            sorted(slabe.items(), key=lambda x: -x[1])]}


def naslov_kriterija(kod, lang="hr"):
    """Naslov slabe točke bez vrijednosti (za agregatni popis):
    prazne zagrade i viseći dvotočak/veznik se uklanjaju."""
    naslov = NALAZI[kod][2 if lang == "hr" else 3][0].format(x="")
    naslov = re.sub(r"\s*\(\s*(bitova|bits)?\s*\)", "", naslov)
    naslov = re.sub(r"\s+", " ", naslov).strip().rstrip(":").strip()
    naslov = re.sub(r"\s+(je|is)$", "", naslov)
    return naslov


def domene_po_kriteriju(mjerenja, lang="hr"):
    """Popis domena po ocjeni i po slaboj točki (samo za prijavljeni
    sustav; javni agregat i dalje nosi samo brojeve)."""
    ocjene, slabe = {}, {}
    for m in mjerenja:
        naziv = m.get("hostname") or m.get("domainname") or ""
        if not naziv:
            continue
        p = procjeni(m, lang)
        ocjene.setdefault(p["ocjena"], set()).add(naziv)
        for n in p["nalazi"]:
            if n["razina"] in ("kriticno", "upozorenje"):
                slabe.setdefault(n["kod"], set()).add(naziv)
    return {"ocjene": {k: sorted(v) for k, v in ocjene.items()},
            "slabe_tocke": {k: sorted(v) for k, v in slabe.items()}}
