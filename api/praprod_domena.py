"""PRAPROD domena: nagrada za najbolju domenu (ADR 0094).

Poredak domena/poddomena odabranog pobiranja po tehničkim
karakteristikama koje sustav već prikuplja. Sadržaj se ne ocjenjuje.
Kriteriji i težine žive u bazi (`award_criterion`, migracija 027) i
voditelj ih može mijenjati; poredak se preračunava pri svakom prikazu.
Domena kojoj nedostaje mjerenje bilo kojeg aktivnog kriterija
izostavlja se iz poretka (ne dobiva 0) — nepotpuna mjerenja ne smiju
pobijediti potpuna. Spojeni aliasi (alias_of_id) ne dupliciraju se.
Lokacija iza cloud sustava nepoznata je (anycast IP nije lokacija
poslužitelja, ADR 0070), pa se takva domena izostavlja dok je kriterij
lokacije aktivan.

Kritična TLS/postkvantna slaba točka (ADR 0096) ograničava ukupnu
ocjenu: bez standardne ML-KEM razmjene ključa najviše 80, samo sa
zastarjelom draft grupom najviše 85. Bez te ograde domena koja nije
postkvantno spremna mogla je biti treća samo na ostalim kriterijima
(2025radovi.cuc.carnet.hr, Top 100, 2026-12-31: TLS kriterij 45/100,
ostali kriteriji gotovo savršeni, ukupno 87,30).
"""
# Gornje granice ukupne ocjene uz kritičnu TLS/postkvantnu slabu
# točku (ADR 0096); vrijede dok je kriterij tls_postkvantna aktivan.
OGRADA_NIJE_SPREMNA = 80.0
OGRADA_DRAFT = 85.0
import datetime
import json
import math

# kod -> (naziv hr, naziv en, opis hr, opis en, težina, redoslijed, config)
ZADANI_KRITERIJI = {
    "tls_postkvantna": (
        "Sigurnost TLS-a i postkvantna spremnost",
        "TLS security and post-quantum readiness",
        "Hibridna ML-KEM razmjena ključa, TLS verzija, cipher i "
        "certifikat iz zadnjeg postkvantnog mjerenja.",
        "Hybrid ML-KEM key exchange, TLS version, cipher and "
        "certificate from the latest post-quantum measurement.",
        20, 10, {}),
    "dostupnost_brzina": (
        "Dostupnost i brzina odgovora",
        "Availability and response speed",
        "HTTP status naslovnice i vrijeme odgovora poslužitelja.",
        "Homepage HTTP status and server response time.",
        15, 20, {}),
    "lighthouse_performanse": (
        "Lighthouse performanse", "Lighthouse performance",
        "Lighthouse ocjena performansi naslovnice (0–100).",
        "Lighthouse performance score of the homepage (0–100).",
        15, 30, {}),
    "pristupacnost": (
        "Pristupačnost / WCAG", "Accessibility / WCAG",
        "Lighthouse ocjena pristupačnosti naslovnice (0–100).",
        "Lighthouse accessibility score of the homepage (0–100).",
        15, 40, {}),
    "najbolje_prakse_seo": (
        "Najbolje prakse i SEO", "Best practices and SEO",
        "Prosjek Lighthouse ocjena najboljih praksi i SEO-a.",
        "Average of Lighthouse best-practices and SEO scores.",
        10, 50, {}),
    "w3c": (
        "W3C valjanost", "W3C validity",
        "HTML i CSS greške i upozorenja naslovnice (W3C validator).",
        "Homepage HTML and CSS errors and warnings (W3C validator).",
        10, 60, {}),
    "lokacija": (
        "Lokacija poslužitelja", "Server location",
        "Hrvatska najviše, Europa manje, ostatak svijeta najmanje. "
        "Lokacija iza cloud sustava je nepoznata.",
        "Croatia highest, Europe lower, rest of the world lowest. "
        "Location behind a cloud system is unknown.",
        10, 70, {"hrvatska": 100, "europa": 60, "svijet": 25}),
    "tehnologije": (
        "Tehnologije naslovnice", "Homepage technologies",
        "Prepoznate tehnologije naslovnice: pouzdanost prepoznavanja "
        "i pokrivenost kategorija (bez ocjene sadržaja).",
        "Detected homepage technologies: detection confidence and "
        "category coverage (content is not assessed).",
        5, 80, {}),
}

EUROPA = {
    "AD", "AL", "AT", "AX", "BA", "BE", "BG", "BY", "CH", "CY", "CZ",
    "DE", "DK", "EE", "ES", "FI", "FO", "FR", "GB", "GG", "GI", "GR",
    "HR", "HU", "IE", "IM", "IS", "IT", "JE", "LI", "LT", "LU", "LV",
    "MC", "MD", "ME", "MK", "MT", "NL", "NO", "PL", "PT", "RO", "RS",
    "RU", "SE", "SI", "SJ", "SK", "SM", "UA", "VA", "XK",
}


def _broj(vrijednost):
    try:
        if vrijednost is None:
            return None
        broj = float(vrijednost)
    except (TypeError, ValueError):
        return None
    return broj if math.isfinite(broj) else None


def _ograniči(broj, donja=0.0, gornja=100.0):
    return max(donja, min(gornja, broj))


def _ocjena_tls(red, sada=None):
    """0–100 iz zadnjeg domain_pq_tls mjerenja; None bez mjerenja."""
    if not red.get("pq_measured_at"):
        return None
    tls = str(red.get("pq_tls_version") or "")
    cipher = str(red.get("pq_cipher") or "")
    if red.get("pq_error") and not tls:
        return None
    if not tls or not cipher:
        return None
    grupe = red.get("pq_groups") or []
    if isinstance(grupe, str):
        grupe = [g.strip() for g in grupe.split(",") if g.strip()]
    bodovi = 0.0
    # Razmjena ključa nosi kriterij: standardni hibridni ML-KEM je
    # cilj (ADR 0087/0096). Bez njega kriterij vrijedi najviše 35
    # (TLS 1.3 + jak cipher + klasični certifikat), ne 45 kao prije.
    if "X25519MLKEM768" in grupe:
        bodovi += 60
    elif "X25519Kyber768Draft00" in grupe:
        bodovi += 30
    # TLS verzija.
    if "1.3" in tls:
        bodovi += 15
    elif "1.2" in tls:
        bodovi += 7
    # Simetrični cipher.
    c = cipher.upper()
    if any(s in c for s in ("3DES", "DES-CBC", "RC4", "NULL",
                            "EXPORT", "MD5")):
        pass
    elif "AES_128" in c or "AES128" in c:
        bodovi += 5
    elif "AES_256" in c or "AES256" in c or "CHACHA20" in c:
        bodovi += 10
    else:
        bodovi += 3
    # Certifikat: potpis, veličina ključa, valjanost.
    potpis = (f"{red.get('pq_cert_signature_algorithm') or ''} "
              f"{red.get('pq_cert_public_key_algorithm') or ''}").lower()
    if not potpis.strip():
        return None
    if any(s in potpis for s in ("ml-dsa", "mldsa", "slh-dsa",
                                  "slhdsa", "dilithium", "sphincs")):
        bodovi += 15
    elif ("dsa" in potpis and "ecdsa" not in potpis) or \
            any(s in potpis for s in ("sha1", "sha-1", "md5")):
        pass
    else:
        bodovi += 10
        vel = _broj(red.get("pq_cert_key_size"))
        if vel is not None and "rsa" in potpis and vel < 2048:
            bodovi -= 5
        if vel is not None and vel < 384 and any(
                s in potpis for s in ("ec", "ed25519", "x25519")):
            bodovi -= 3
    istice = red.get("pq_cert_not_after")
    if isinstance(istice, str):
        try:
            istice = datetime.datetime.fromisoformat(
                istice.replace("Z", "+00:00"))
        except ValueError:
            istice = None
    if istice is not None:
        sada = sada or datetime.datetime.now(datetime.timezone.utc)
        if istice.tzinfo is None:
            istice = istice.replace(tzinfo=datetime.timezone.utc)
        if istice < sada:
            bodovi -= 15
        elif istice < sada + datetime.timedelta(days=30):
            bodovi -= 3
    return _ograniči(bodovi)


def _ocjena_dostupnosti(red):
    status = _broj(red.get("status_code"))
    vrijeme = _broj(red.get("response_time_ms"))
    if status is None or vrijeme is None:
        return None
    if 200 <= status < 300:
        bodovi = 70.0
    elif 300 <= status < 400:
        bodovi = 60.0
    elif 400 <= status < 500:
        bodovi = 20.0
    else:
        bodovi = 0.0
    # Brzina: do 200 ms puno, od 3 s nula (linearno između).
    bodovi += 30.0 * _ograniči((3000.0 - vrijeme) / 2800.0, 0.0, 1.0)
    return _ograniči(bodovi)


def _ocjena_w3c(red):
    if red.get("w3c_checked_at") is None:
        return None
    greske = _broj(red.get("w3c_html_errors"))
    css_greske = _broj(red.get("w3c_css_errors"))
    upozorenja = _broj(red.get("w3c_html_warnings"))
    css_upozorenja = _broj(red.get("w3c_css_warnings"))
    if None in (greske, css_greske, upozorenja, css_upozorenja):
        return None
    ukupno_gresaka = greske + css_greske
    ukupno_upozorenja = upozorenja + css_upozorenja
    bodovi = 100.0
    bodovi -= min(80.0, ukupno_gresaka * 4.0)
    bodovi -= min(20.0, ukupno_upozorenja * 1.0)
    return _ograniči(bodovi)


def _ocjena_lokacije(red, config):
    # Cloud anycast IP nije lokacija poslužitelja (ADR 0070).
    if red.get("cloud_system_id") or red.get("geo_cloud_system_id"):
        return None
    zemlja = str(red.get("country_code") or "").strip().upper()
    if not zemlja:
        return None
    config = config or {}
    if zemlja == "HR":
        return _ograniči(_broj(config.get("hrvatska", 100)) or 0)
    if zemlja in EUROPA:
        return _ograniči(_broj(config.get("europa", 60)) or 0)
    return _ograniči(_broj(config.get("svijet", 25)) or 0)


def _ocjena_tehnologija(red):
    if red.get("technologies_checked_at") is None:
        return None
    broj = _broj(red.get("tehnologija_broj"))
    kategorije = _broj(red.get("tehnologija_kategorija"))
    pouzdanost = _broj(red.get("tehnologija_pouzdanost"))
    if broj is None or kategorije is None:
        return None
    if broj <= 0:
        # Provjereno, ali ništa prepoznato: mjerenje postoji,
        # tehnologije su nepoznate, ne nužno loše.
        return 30.0
    if pouzdanost is None:
        return None
    return _ograniči(0.7 * _ograniči(pouzdanost)
                     + 0.3 * min(100.0, kategorije * 25.0))


def ocjene_kriterija(red, kriteriji, sada=None):
    """{kod: ocjena 0–100 ili None} za aktivne kriterije."""
    funkcije = {
        "tls_postkvantna": lambda: _ocjena_tls(red, sada=sada),
        "dostupnost_brzina": lambda: _ocjena_dostupnosti(red),
        "lighthouse_performanse": lambda: (
            _ograniči(_broj(red.get("lh_performance")))
            if _broj(red.get("lh_performance")) is not None else None),
        "pristupacnost": lambda: (
            _ograniči(_broj(red.get("lh_accessibility")))
            if _broj(red.get("lh_accessibility")) is not None else None),
        "najbolje_prakse_seo": lambda: (
            (_ograniči(_broj(red.get("lh_best_practices")))
             + _ograniči(_broj(red.get("lh_seo")))) / 2.0
            if _broj(red.get("lh_best_practices")) is not None
            and _broj(red.get("lh_seo")) is not None else None),
        "w3c": lambda: _ocjena_w3c(red),
        "lokacija": lambda: _ocjena_lokacije(
            red, _config(kriteriji, "lokacija")),
        "tehnologije": lambda: _ocjena_tehnologija(red),
    }
    return {k["code"]: funkcije[k["code"]]()
            for k in kriteriji if k["code"] in funkcije}


def _config(kriteriji, kod):
    for k in kriteriji:
        if k["code"] == kod:
            config = k.get("config") or {}
            if isinstance(config, str):
                try:
                    config = json.loads(config or "{}")
                except ValueError:
                    config = {}
            return config
    return {}


def _grupe(red):
    grupe = red.get("pq_groups") or []
    if isinstance(grupe, str):
        grupe = [g.strip() for g in grupe.split(",") if g.strip()]
    return grupe


def pq_stanje(red):
    """spremna / djelomicno (samo draft) / nije / None bez mjerenja.

    Isti uvjet kao ocjena u postkvantna_procjena (ADR 0087):
    spremna je samo standardna X25519MLKEM768 grupa.
    """
    grupe = _grupe(red)
    if "X25519MLKEM768" in grupe:
        return "spremna"
    if "X25519Kyber768Draft00" in grupe:
        return "djelomicno"
    if red.get("pq_measured_at") and red.get("pq_tls_version"):
        return "nije"
    return None


def _ograda_ukupno(red, sada=None):
    """Gornja granica ukupne ocjene ili None (ADR 0096).

    Kritično (ograda 80): nema standardne ML-KEM razmjene, slab
    cipher, TLS stariji od 1.2, DSA/SHA-1/MD5 certifikat, RSA ključ
    ispod 2048 bitova, istekao certifikat. Samo draft grupa bez
    ostalih kritičnih nalaza: ograda 85.
    """
    stanje = pq_stanje(red)
    if stanje is None:
        return None
    tls = str(red.get("pq_tls_version") or "")
    cipher = str(red.get("pq_cipher") or "").upper()
    potpis = (f"{red.get('pq_cert_signature_algorithm') or ''} "
              f"{red.get('pq_cert_public_key_algorithm') or ''}").lower()
    kriticno = stanje == "nije"
    if tls and "1.3" not in tls and "1.2" not in tls:
        kriticno = True
    if any(s in cipher for s in ("3DES", "DES-CBC", "RC4", "NULL",
                                  "EXPORT", "MD5")):
        kriticno = True
    if ("dsa" in potpis and "ecdsa" not in potpis
            and "ml-dsa" not in potpis) or \
            any(s in potpis for s in ("sha1", "sha-1", "md5")):
        kriticno = True
    vel = _broj(red.get("pq_cert_key_size"))
    if vel is not None and "rsa" in potpis and vel < 2048:
        kriticno = True
    istice = red.get("pq_cert_not_after")
    if isinstance(istice, str):
        try:
            istice = datetime.datetime.fromisoformat(
                istice.replace("Z", "+00:00"))
        except ValueError:
            istice = None
    if istice is not None:
        sada = sada or datetime.datetime.now(datetime.timezone.utc)
        if istice.tzinfo is None:
            istice = istice.replace(tzinfo=datetime.timezone.utc)
        if istice < sada:
            kriticno = True
    if kriticno:
        return OGRADA_NIJE_SPREMNA
    if stanje == "djelomicno":
        return OGRADA_DRAFT
    return None


def poredak(redovi, kriteriji, granica=10, sada=None):
    """Top `granica` domena; nepotpune se izostavljaju.

    Vraća (top, izostavljeno, ukupno_kandidata). Težine se
    normaliziraju, pa zbroj ne mora biti 100.
    """
    aktivni = [k for k in kriteriji if k.get("is_active", True)]
    ukupna_tezina = sum(max(0.0, _broj(k.get("weight")) or 0.0)
                        for k in aktivni)
    if not aktivni or ukupna_tezina <= 0:
        return [], len(redovi), len(redovi)
    ocijenjene = []
    izostavljeno = 0
    for red in redovi:
        ocjene = ocjene_kriterija(red, aktivni, sada=sada)
        if len(ocjene) < len(aktivni) or \
                any(v is None for v in ocjene.values()):
            izostavljeno += 1
            continue
        ukupno = sum(ocjene[k["code"]]
                     * max(0.0, _broj(k.get("weight")) or 0.0)
                     for k in aktivni) / ukupna_tezina
        # Ograda za kritičnu TLS/postkvantnu slabu točku (ADR 0096);
        # deaktiviran kriterij znači da voditelj ogradu ne želi.
        ograda = _ograda_ukupno(red, sada=sada) if any(
            k["code"] == "tls_postkvantna" for k in aktivni) else None
        bez_ograde = round(ukupno, 2)
        if ograda is not None:
            ukupno = min(ukupno, ograda)
        ocijenjene.append({**red, "ocjene": ocjene,
                           "ukupno": round(ukupno, 2),
                           "ukupno_bez_ograde": bez_ograde,
                           "ograda": ograda,
                           "pq_stanje": pq_stanje(red)})
    ocijenjene.sort(key=lambda r: (-r["ukupno"],
                                   str(r.get("host") or "")))
    return ocijenjene[:granica], izostavljeno, len(redovi)


def _svi(conn, sql, parametri=()):
    with conn.cursor() as cur:
        cur.execute(sql, parametri)
        stupci = [d.name for d in cur.description]
        return [dict(zip(stupci, red)) for red in cur.fetchall()]


def kriteriji(conn):
    """Kriteriji iz baze; bez tablice (prije migracije) zadani."""
    try:
        redovi = _svi(
            conn,
            "SELECT id, code, name_hr, name_en, description_hr, "
            "description_en, weight, config, sort_order, is_active "
            "FROM award_criterion ORDER BY sort_order, code")
    except Exception:
        conn.rollback()
        redovi = []
    if redovi:
        for r in redovi:
            r["weight"] = float(r["weight"])
            if isinstance(r.get("config"), str):
                r["config"] = json.loads(r["config"] or "{}")
        return redovi
    return [{"id": None, "code": kod, "name_hr": v[0], "name_en": v[1],
             "description_hr": v[2], "description_en": v[3],
             "weight": float(v[4]), "sort_order": v[5],
             "config": dict(v[6]), "is_active": True}
            for kod, v in sorted(ZADANI_KRITERIJI.items(),
                                 key=lambda kv: kv[1][5])]


def kandidati(conn, pobiranje_id):
    """Domene/poddomene pobiranja sa svim mjerenjima za kriterije.

    Naslovnica je stranica najmanje razine; Lighthouse i W3C uzimaju
    se sa zadnjeg mjerenja te stranice, postkvantna sa zadnjeg
    mjerenja domene.
    """
    return _svi(conn, """
        SELECT cd.id AS crawling_domain_id, cd.crawling_id,
               COALESCE(NULLIF(cd.normalized_host, ''),
                        lower(d.domainname)) AS host,
               cd.is_subdomain, cd.status, cd.realurl,
               cd.status_code, cd.response_time_ms,
               cd.technologies_checked_at, cd.cloud_system_id,
               geo.country_code, geo.country_name, geo.city_name,
               geo.cloud_system_id AS geo_cloud_system_id,
               pq.measured_at AS pq_measured_at,
               pq.tls_version AS pq_tls_version,
               pq.cipher AS pq_cipher, pq.pq_groups,
               pq.cert_signature_algorithm
                   AS pq_cert_signature_algorithm,
               pq.cert_public_key_algorithm
                   AS pq_cert_public_key_algorithm,
               pq.cert_key_size AS pq_cert_key_size,
               pq.cert_not_after AS pq_cert_not_after,
               pq.error AS pq_error,
               lh.performance AS lh_performance,
               lh.accessibility AS lh_accessibility,
               lh.best_practices AS lh_best_practices,
               lh.seo AS lh_seo,
               w.checked_at AS w3c_checked_at,
               w.html_errors AS w3c_html_errors,
               w.html_warnings AS w3c_html_warnings,
               w.css_errors AS w3c_css_errors,
               w.css_warnings AS w3c_css_warnings,
               teh.broj AS tehnologija_broj,
               teh.kategorija AS tehnologija_kategorija,
               teh.pouzdanost AS tehnologija_pouzdanost
        FROM crawling_domain cd
        JOIN domain_history dh ON dh.id = cd.domain_history_id
        JOIN domains d ON d.id = dh.domain_id
        LEFT JOIN ip_geolocation geo
          ON geo.ip_address = COALESCE(cd.ipv4_address,
                                       cd.ipv6_address)
        LEFT JOIN LATERAL (
            SELECT * FROM domain_pq_tls p
            WHERE p.crawling_domain_id = cd.id
            ORDER BY p.measured_at DESC, p.id DESC LIMIT 1) pq ON TRUE
        LEFT JOIN LATERAL (
            SELECT p.id FROM page p
            WHERE p.crawling_domain_id = cd.id
            ORDER BY p.level ASC, (p.parent_id IS NOT NULL) ASC,
                     p.id ASC LIMIT 1) naslovnica ON TRUE
        LEFT JOIN LATERAL (
            SELECT * FROM praprod_lighthouse l
            WHERE l.page_id = naslovnica.id
            ORDER BY l.ts DESC, l.id DESC LIMIT 1) lh ON TRUE
        LEFT JOIN LATERAL (
            SELECT * FROM page_w3c_result w
            WHERE w.page_id = naslovnica.id
            ORDER BY w.checked_at DESC, w.id DESC LIMIT 1) w ON TRUE
        LEFT JOIN LATERAL (
            SELECT count(*) AS broj,
                   count(DISTINCT t.category_code) AS kategorija,
                   avg(cdt.confidence_score) AS pouzdanost
            FROM crawling_domain_technology cdt
            JOIN technology t ON t.id = cdt.technology_id
            WHERE cdt.crawling_domain_id = cd.id) teh ON TRUE
        WHERE cd.crawling_id = %s AND cd.alias_of_id IS NULL
        ORDER BY host
        """, (pobiranje_id,))


def spremi_kriterije(conn, postavke, actor="sustav"):
    """Spremi težine/aktivnost/redoslijed i bodove lokacije.

    postavke: {kod: {weight, is_active, sort_order, config?}}.
    Barem jedan aktivan kriterij mora imati pozitivnu težinu;
    bodovi lokacije moraju poštovati Hrvatska ≥ Europa ≥ svijet.
    """
    postojeci = {k["code"]: k for k in kriteriji(conn)}
    nepoznati = set(postavke) - set(postojeci)
    if nepoznati:
        raise ValueError(f"nepoznat kriterij: {sorted(nepoznati)[0]}")
    novi = {}
    for kod, k in postojeci.items():
        p = postavke.get(kod, {})
        tezina = _broj(p.get("weight", k["weight"]))
        if tezina is None or tezina < 0 or tezina > 1000:
            raise ValueError("težina kriterija mora biti od 0 do 1000")
        config = dict(k.get("config") or {})
        if "config" in p and p["config"] is not None:
            config.update(p["config"])
        novi[kod] = {
            "weight": tezina,
            "is_active": bool(p.get("is_active", k["is_active"])),
            "sort_order": int(p.get("sort_order", k["sort_order"]) or 0),
            "config": config,
        }
    if not any(v["is_active"] and v["weight"] > 0
               for v in novi.values()):
        raise ValueError("barem jedan aktivan kriterij mora imati "
                         "pozitivnu težinu")
    lok = novi.get("lokacija", {}).get("config", {})
    bodovi = [_broj(lok.get(k)) for k in ("hrvatska", "europa", "svijet")]
    if any(b is None or b < 0 or b > 100 for b in bodovi) or \
            not (bodovi[0] >= bodovi[1] >= bodovi[2]):
        raise ValueError("bodovi lokacije moraju biti 0–100 i "
                         "Hrvatska ≥ Europa ≥ ostatak svijeta")
    with conn.cursor() as cur:
        for kod, v in novi.items():
            k = postojeci[kod]
            cur.execute(
                "INSERT INTO award_criterion (code, name_hr, name_en, "
                "description_hr, description_en, weight, config, "
                "sort_order, is_active) VALUES (%s,%s,%s,%s,%s,%s,"
                "%s::jsonb,%s,%s) ON CONFLICT (code) DO UPDATE SET "
                "weight = EXCLUDED.weight, config = EXCLUDED.config, "
                "sort_order = EXCLUDED.sort_order, "
                "is_active = EXCLUDED.is_active, "
                "updated_at = CURRENT_TIMESTAMP",
                (kod, k["name_hr"], k["name_en"], k["description_hr"],
                 k["description_en"], v["weight"],
                 json.dumps(v["config"]), v["sort_order"],
                 v["is_active"]))
        cur.execute(
            "INSERT INTO upravljanje_log "
            "(actor, action, entity, entity_id, details) "
            "VALUES (%s,%s,%s,%s,%s)",
            (actor, "update", "award_criterion", None,
             json.dumps({kod: {"weight": v["weight"],
                               "is_active": v["is_active"],
                               "config": v["config"]}
                         for kod, v in novi.items()})))
    conn.commit()
    return kriteriji(conn)
