"""Generira tvrdnje po stručnjaku iz pobranih podataka (JSONL).

Paketi po područjima iz snapshotova (praprod_snapshot), snimki s vision
opisima (praprod_snimka) i postojećeg pilot paketa:

- Hasenay  — kontinuitet (hash/status/robots/snimka kroz pobiranja)
- Horvat   — baština (kultura, obrazovanje, lokalna samouprava, država)
- Velagić  — sadržaj i nakladništvo (naslov, opis, jezik, novosti…)
- Selthofer— vizualno (vision opisi dizajna snimki, gemma4)
- Hocenski — tehničko i autorska prava (TLS, tehnologije, DNS, ©…)
- Volner   — povijest (WHOIS datumi, godine i arhiv u tekstu)
- Dukić    — statistika (agregati uzorka od 100 domena)
- Jakopec  — pilot (postojećih 100 pilot tvrdnji, id 1–100)

Svaka tvrdnja nosi dokaz (izvor: domena, podatak, poveznica i snimka
gdje postoji). Otprilike svaka četvrta tvrdnja u paketu namjerno je
upitna (vrijednost je izmijenjena tako da proturječi dokazu); oznaka
``upitna`` postoji samo u datoteci na poslužitelju i stručnjaku se
u sučelju ne prikazuje.

Skripta je idempotentna: isti ulazni podaci daju bajt-identičan izlaz
(bez slučajnosti i bez trenutnog vremena; ID-jevi su u blokovima po
stručnjaku). Ponovno generiranje s novim snapshotom radi novi paket —
odgovori se vežu uz ID tvrdnje, pa se paket ne regenerira preko već
prikupljenih odgovora bez dogovora.

Pokretanje na ffosai stroju:
    set -a; . /etc/praprod/tvrdnje.env; set +a
    /opt/praprod/venv/bin/python scripts/generiraj_tvrdnje.py
Izlaz: tvrdnje/tvrdnje-sve.jsonl (pilot se čita iz tvrdnje/tvrdnje-pilot.jsonl).
"""
import hashlib, json, os, re, sys
from collections import Counter, defaultdict

# slug, ime za prikaz, područje, ciljni broj tvrdnji, početni ID
STRUCNJACI = [
    ("hasenay", "Hasenay", "Kontinuitet i baština", 60, 1001),
    ("horvat", "Horvat", "Kontinuitet i baština", 60, 2001),
    ("velagic", "Velagić", "Sadržaj i nakladništvo", 70, 3001),
    ("selthofer", "Selthofer", "Vizualno", 100, 4001),
    ("hocenski", "Hocenski", "Tehničko i autorska prava", 72, 5001),
    ("volner", "Volner", "Povijest", 60, 6001),
    ("dukic", "Dukić", "Statistika", 60, 7001),
    ("jakopec", "Tomislav Jakopec", "Pilot", 100, 1),
]
PODRUCJE = {s: p for s, _, p, _, _ in STRUCNJACI}
IME = {s: i for s, i, _, _, _ in STRUCNJACI}

SIGNALI = {
    "novosti": (r"novosti|vijesti|aktualnosti", "novosti/vijesti"),
    "kontakt": (r"\bkontakt\b", "kontakt"),
    "english": (r"\benglish\b", "English"),
    "arhiv": (r"arhiv", "arhiv"),
    "izdavac": (r"izdavač|nakladnik", "izdavač/nakladnik"),
    "copyright": (r"©|copyright|autorsk\w*\s+prav\w*|sva prava pridržana",
                  "oznaka autorskih prava"),
    "privatnost": (r"privatnost|kolačić\w*|cookie", "privatnost/kolačići"),
    "pristupacnost": (r"pristupačnost|pristupacnost", "pristupačnost"),
}


def _cisti(tekst, granica=220):
    tekst = re.sub(r"\s+", " ", str(tekst or "")).strip()
    return tekst[:granica].rstrip() + ("…" if len(tekst) > granica else "")


def _datum(ts):
    """ISO datum/vrijeme u hrvatski oblik d.m.gggg. (bez vremenske zone)."""
    s = str(ts or "")[:10]
    try:
        g, m, d = s.split("-")
        return f"{int(d)}.{int(m)}.{g}."
    except Exception:
        return s


def _vrijeme(ts):
    s = str(ts or "")
    return f"{_datum(s)} {s[11:16]}".strip()


def najnoviji(snapshotovi):
    """Najnoviji snapshot po domeni (ulaz bilo kojim redom)."""
    po = {}
    for r in sorted(snapshotovi, key=lambda x: (str(x.get("ts") or ""),
                                                x.get("id") or 0)):
        po[r["domena"]] = r
    return [po[d] for d in sorted(po)]


def povijest(snapshotovi):
    po = defaultdict(list)
    for r in sorted(snapshotovi, key=lambda x: (str(x.get("ts") or ""),
                                                x.get("id") or 0)):
        po[r["domena"]].append(r)
    return dict(po)


def signal(tekst, kljuc):
    uzorak, _ = SIGNALI[kljuc]
    return bool(re.search(uzorak, tekst or "", re.I))


def _kandidat(vrsta, r, tvrdnja, dokaz, upitna_tvrdnja=None, podatak="",
              snimka_id=None, domena=None, kategorija=None, url=None):
    return {
        "vrsta": vrsta,
        "domena": domena if domena is not None else r.get("domena", ""),
        "kategorija": kategorija if kategorija is not None
                      else (r.get("kategorija") or ""),
        "url": url if url is not None else (r.get("url") or ""),
        "tvrdnja": tvrdnja,
        "upitna_tvrdnja": upitna_tvrdnja,
        "dokaz": dokaz,
        "izvor_podatak": podatak,
        "snapshot_id": r.get("id"),
        "snimka_id": snimka_id,
    }


def _signal_kandidat(vrsta, r, kljuc, tvrdnja_da, tvrdnja_ne):
    ima = signal(r.get("tekst_anon"), kljuc)
    naziv = SIGNALI[kljuc][1]
    return _kandidat(
        vrsta, r, tvrdnja_da if ima else tvrdnja_ne,
        f"Anonimizirani tekst naslovnice ({_vrijeme(r.get('ts'))}): "
        f"izraz „{naziv}“ {'je pronađen' if ima else 'nije pronađen'} "
        f"(pretraga teksta u detalju domene, Pobiranje).",
        tvrdnja_ne if ima else tvrdnja_da,
        podatak=f"tekst_anon / signal: {naziv}")


# --- Kandidati po području -------------------------------------------------

def kandidati_hasenay(snapshotovi, snimke):
    pov = povijest(snapshotovi)
    snimka_po = {s["domena"]: s for s in snimke}
    rez = []
    for domena in sorted(pov):
        redovi = pov[domena]
        r = redovi[-1]
        if len(redovi) >= 2:
            a, b = redovi[0], redovi[-1]
            if a.get("sadrzaj_hash") and b.get("sadrzaj_hash"):
                isti = a["sadrzaj_hash"] == b["sadrzaj_hash"]
                rez.append(_kandidat(
                    "kontinuitet-hash", r,
                    f"Sadržaj naslovnice {domena} između pobiranja "
                    f"{_vrijeme(a.get('ts'))} i {_vrijeme(b.get('ts'))} "
                    f"{'nije se promijenio (isti hash sadržaja)' if isti else 'promijenio se (različit hash sadržaja)'}.",
                    f"Hash sadržaja: {a['sadrzaj_hash'][:16]}… → "
                    f"{b['sadrzaj_hash'][:16]}… (snapshotovi {a.get('id')} i {b.get('id')}).",
                    f"Sadržaj naslovnice {domena} između pobiranja "
                    f"{_vrijeme(a.get('ts'))} i {_vrijeme(b.get('ts'))} "
                    f"{'promijenio se (različit hash sadržaja)' if isti else 'nije se promijenio (isti hash sadržaja)'}.",
                    podatak="praprod_snapshot.sadrzaj_hash (dva pobiranja)"))
            status_a = a.get("status")
            status_b = b.get("status")
            opis_a = f"HTTP {status_a}" if status_a else "bez odgovora"
            opis_b = f"HTTP {status_b}" if status_b else "bez odgovora"
            rez.append(_kandidat(
                "kontinuitet-status", r,
                f"Domena {domena} je u pobiranju {_vrijeme(a.get('ts'))} bila "
                f"„{opis_a}“, a u pobiranju {_vrijeme(b.get('ts'))} „{opis_b}“.",
                f"HTTP status po pobiranju: {opis_a} → {opis_b}.",
                f"Domena {domena} je u pobiranju {_vrijeme(a.get('ts'))} bila "
                f"„{opis_b}“, a u pobiranju {_vrijeme(b.get('ts'))} „{opis_a}“."
                if opis_a != opis_b else
                f"Domena {domena} je u oba pobiranja ({_vrijeme(a.get('ts'))} i "
                f"{_vrijeme(b.get('ts'))}) bila dostupna s HTTP 200."
                if status_b != 200 else
                f"Domena {domena} ni u jednom pobiranju ({_vrijeme(a.get('ts'))} i "
                f"{_vrijeme(b.get('ts'))}) nije odgovorila.",
                podatak="praprod_snapshot.status (dva pobiranja)"))
        robots = bool(r.get("robots_dopusteno"))
        rez.append(_kandidat(
            "robots-pristup", r,
            f"robots.txt domene {domena} {'dopušta' if robots else 'zabranjuje'} "
            f"pobiranje naslovnice.",
            f"robots_dopusteno = {'true' if robots else 'false'} "
            f"(snapshot {_vrijeme(r.get('ts'))}).",
            f"robots.txt domene {domena} {'zabranjuje' if robots else 'dopušta'} "
            f"pobiranje naslovnice.",
            podatak="praprod_snapshot.robots_dopusteno"))
        s = snimka_po.get(domena)
        if s:
            ok = s.get("status") == "ok"
            rez.append(_kandidat(
                "arhivska-snimka", r,
                f"Za domenu {domena} {'postoji arhivska snimka naslovnice s vision opisom dizajna' if ok else 'ne postoji arhivska snimka naslovnice'}"
                + ("." if ok else
                   f" (razlog: {'robots.txt zabrana' if s.get('status') == 'robots-zabrana' else 'snimanje nije uspjelo'})."),
                f"praprod_snimka: status {s.get('status')}"
                + (f", model {s.get('model')}, opis {len(s.get('opis') or '')} znakova"
                   if ok else f", greška: {_cisti(s.get('greska'), 120)}")
                + f", {_vrijeme(s.get('ts'))}.",
                f"Za domenu {domena} {'ne postoji arhivska snimka naslovnice' if ok else 'postoji arhivska snimka naslovnice s vision opisom dizajna'}.",
                podatak="praprod_snimka.status",
                snimka_id=s.get("id") if ok else None))
        ima_emb = bool(r.get("embedding"))
        rez.append(_kandidat(
            "embedding-kontinuitet", r,
            f"Za naslovnicu {domena} {'izračunat je semantički embedding (bge-m3) za praćenje drifta' if ima_emb else 'nije izračunat semantički embedding'}.",
            f"embedding: {'prisutan' if ima_emb else 'nema'} "
            f"(snapshot {_vrijeme(r.get('ts'))}, HTTP {r.get('status') or 'bez odgovora'}).",
            f"Za naslovnicu {domena} {'nije izračunat semantički embedding' if ima_emb else 'izračunat je semantički embedding (bge-m3) za praćenje drifta'}.",
            podatak="praprod_snapshot.embedding"))
    return rez


BASTINSKE_KATEGORIJE = {"kultura", "obrazovanje", "lokalna-samouprava", "drzava"}


def kandidati_horvat(snapshotovi, snimke):
    rez = []
    redovi = [r for r in najnoviji(snapshotovi)
              if r.get("kategorija") in BASTINSKE_KATEGORIJE]
    snimka_po = {s["domena"]: s for s in snimke}
    for r in redovi:
        d = r["domena"]
        rez.append(_kandidat(
            "bastinska-kategorija", r,
            f"Domena {d} u uzorku pripada kategoriji „{r.get('kategorija')}“.",
            f"Kategorija u uzorku od 100 domena: {r.get('kategorija')} "
            f"(snapshot {_vrijeme(r.get('ts'))}).",
            f"Domena {d} u uzorku pripada kategoriji „mediji“."
            if r.get("kategorija") != "mediji" else
            f"Domena {d} u uzorku pripada kategoriji „sport“.",
            podatak="praprod_snapshot.kategorija"))
        if r.get("naslov"):
            rez.append(_kandidat(
                "naslov-ustanove", r,
                f"Naslov naslovnice {d} glasi: „{_cisti(r['naslov'], 160)}“.",
                f"<title> naslovnice: {_cisti(r['naslov'], 300)}",
                f"Naslov naslovnice {d} glasi: „Početna stranica“."
                if _cisti(r["naslov"], 160) != "Početna stranica" else
                f"Naslov naslovnice {d} glasi: „Naslovna“.",
                podatak="praprod_snapshot.naslov"))
        else:
            rez.append(_kandidat(
                "naslov-ustanove", r,
                f"Naslovnica {d} u pobiranju nije imala naslov (<title>).",
                f"naslov je prazan; HTTP {r.get('status') or 'bez odgovora'}, "
                f"robots {'dopušta' if r.get('robots_dopusteno') else 'zabranjuje'}.",
                f"Naslov naslovnice {d} glasi: „Početna stranica“.",
                podatak="praprod_snapshot.naslov"))
        if r.get("opis"):
            rez.append(_kandidat(
                "opis-ustanove", r,
                f"Meta opis naslovnice {d} glasi: „{_cisti(r['opis'], 200)}“.",
                f"Meta description: {_cisti(r['opis'], 400)}",
                f"Naslovnica {d} nema meta opis (description).",
                podatak="praprod_snapshot.opis"))
        jezik = (r.get("jezik") or "").strip()
        rez.append(_kandidat(
            "jezik-bastine", r,
            f"Naslovnica {d} deklarirani jezik (lang) "
            + (f"ima vrijednost „{jezik}“." if jezik else "nema naveden."),
            f"lang atribut: {jezik or '(prazan)'} (snapshot {_vrijeme(r.get('ts'))}).",
            f"Naslovnica {d} deklarirani jezik (lang) ima vrijednost „en“."
            if jezik.lower() != "en" else
            f"Naslovnica {d} deklarirani jezik (lang) ima vrijednost „hr“.",
            podatak="praprod_snapshot.jezik"))
        if r.get("tekst_anon"):
            rez.append(_signal_kandidat(
                "arhiv-u-tekstu", r, "arhiv",
                f"U pobranom tekstu naslovnice {d} pronađen je izraz „arhiv“.",
                f"U pobranom tekstu naslovnice {d} nije pronađen izraz „arhiv“."))
        s = snimka_po.get(d)
        if s and s.get("status") == "ok":
            rez.append(_kandidat(
                "snimka-bastine", r,
                f"Naslovnica {d} arhivirana je snimkom {_vrijeme(s.get('ts'))} "
                f"i opisana vision modelom {s.get('model')}.",
                f"praprod_snimka #{s.get('id')}: {s.get('sirina')}×{s.get('visina')}, "
                f"hash {(s.get('hash') or '')[:16]}…, opis {len(s.get('opis') or '')} znakova.",
                f"Naslovnica {d} nije arhivirana snimkom jer robots.txt zabranjuje pobiranje.",
                podatak="praprod_snimka", snimka_id=s.get("id")))
    return rez


def kandidati_velagic(snapshotovi, snimke):
    rez = []
    for r in najnoviji(snapshotovi):
        d = r["domena"]
        if r.get("opis"):
            rez.append(_kandidat(
                "meta-opis", r,
                f"Meta opis naslovnice {d} glasi: „{_cisti(r['opis'], 200)}“.",
                f"Meta description: {_cisti(r['opis'], 400)}",
                f"Naslovnica {d} nema meta opis (description).",
                podatak="praprod_snapshot.opis"))
        if r.get("naslov") and r.get("kategorija") in {"mediji", "tvrtke", "turizam", "sport"}:
            rez.append(_kandidat(
                "naslov-sadrzaja", r,
                f"Naslov naslovnice {d} glasi: „{_cisti(r['naslov'], 160)}“.",
                f"<title> naslovnice: {_cisti(r['naslov'], 300)}; "
                f"kategorija: {r.get('kategorija')}.",
                f"Naslovnica {d} u pobiranju nije imala naslov (<title>).",
                podatak="praprod_snapshot.naslov"))
        jezik = (r.get("jezik") or "").strip()
        rez.append(_kandidat(
            "jezik-sadrzaja", r,
            f"Sadržaj naslovnice {d} deklariran je jezikom "
            + (f"„{jezik}“ (lang atribut)." if jezik
               else "bez navedenog lang atributa."),
            f"lang atribut: {jezik or '(prazan)'}; naslov: {_cisti(r.get('naslov'), 120) or '(bez naslova)'}.",
            f"Sadržaj naslovnice {d} deklariran je jezikom „en-US“ (lang atribut)."
            if jezik != "en-US" else
            f"Sadržaj naslovnice {d} deklariran je jezikom „hr“ (lang atribut).",
            podatak="praprod_snapshot.jezik"))
        if r.get("tekst_anon"):
            rez.append(_signal_kandidat(
                "novosti-signal", r, "novosti",
                f"U pobranom tekstu naslovnice {d} pronađen je izraz za novosti/vijesti.",
                f"U pobranom tekstu naslovnice {d} nije pronađen izraz za novosti/vijesti."))
            rez.append(_signal_kandidat(
                "kontakt-signal", r, "kontakt",
                f"U pobranom tekstu naslovnice {d} pronađen je izraz „kontakt“.",
                f"U pobranom tekstu naslovnice {d} nije pronađen izraz „kontakt“."))
            rez.append(_signal_kandidat(
                "english-signal", r, "english",
                f"U pobranom tekstu naslovnice {d} pronađen je izraz „English“ (sadržaj na engleskom).",
                f"U pobranom tekstu naslovnice {d} nije pronađen izraz „English“."))
            if signal(r.get("tekst_anon"), "izdavac"):
                rez.append(_signal_kandidat(
                    "izdavac-signal", r, "izdavac",
                    f"U pobranom tekstu naslovnice {d} pronađen je izraz izdavač/nakladnik.",
                    f"U pobranom tekstu naslovnice {d} nije pronađen izraz izdavač/nakladnik."))
            duljina = len(r["tekst_anon"])
            prag = 10000 if duljina >= 10000 else 1000
            iznad = duljina >= prag
            rez.append(_kandidat(
                "opseg-teksta", r,
                f"Anonimizirani tekst naslovnice {d} ima "
                f"{'više' if iznad else 'manje'} od {prag:,}".replace(",", ".")
                + " znakova.",
                f"Duljina anonimiziranog teksta: {duljina} znakova "
                f"(snapshot {_vrijeme(r.get('ts'))}).",
                f"Anonimizirani tekst naslovnice {d} ima "
                f"{'manje' if iznad else 'više'} od {prag:,}".replace(",", ".")
                + " znakova.",
                podatak="praprod_snapshot.tekst_anon (duljina)"))
    return rez


ODJELJCI = ["Tipografija", "Boje", "Raspored", "Slikovni elementi",
            "Gestalt i ukupni dojam"]


def odjeljci_opisa(opis):
    """Vision opis -> {odjeljak: tekst} prema **Naslov:** oznakama."""
    rez = {}
    dijelovi = re.split(r"\*\*([^*]+):\*\*", opis or "")
    # dijelovi: [uvod, naslov1, tekst1, naslov2, tekst2, ...]
    for i in range(1, len(dijelovi) - 1, 2):
        rez[dijelovi[i].strip()] = _cisti(dijelovi[i + 1], 1200)
    return rez


def _prva_recenica(tekst):
    tekst = _cisti(tekst, 400)
    m = re.match(r"(.{20,}?[.!?])(\s|$)", tekst)
    return m.group(1) if m else tekst


def kandidati_selthofer(snapshotovi, snimke):
    po_domeni = {r["domena"]: r for r in najnoviji(snapshotovi)}
    ok = [s for s in sorted(snimke, key=lambda x: x["domena"])
          if s.get("status") == "ok" and s.get("opis")]
    # prva rečenica po (odjeljak, domena) za zamjenu u upitnim tvrdnjama
    prve = {}
    for s in ok:
        for naziv, tekst in odjeljci_opisa(s["opis"]).items():
            prve[(naziv, s["domena"])] = _prva_recenica(tekst)
    rez = []
    for i, s in enumerate(ok):
        d = s["domena"]
        r = po_domeni.get(d, {"domena": d, "url": s.get("url") or "",
                              "kategorija": "", "id": s.get("snapshot_id")})
        odjeljci = odjeljci_opisa(s["opis"])
        naziv = ODJELJCI[i % len(ODJELJCI)]
        if naziv not in odjeljci:
            naziv = next((n for n in ODJELJCI if n in odjeljci), None)
        if not naziv:
            continue
        recenica = prve[(naziv, d)]
        # upitna: ista vrsta odjeljka, ali s druge domene (sljedeća po abecedi)
        tudje = [prve[(naziv, x["domena"])] for x in ok
                 if x["domena"] != d and (naziv, x["domena"]) in prve
                 and prve[(naziv, x["domena"])] != recenica]
        upitna = (f"Prema vision opisu snimke naslovnice {d}, odjeljak "
                  f"„{naziv}“: {tudje[i % len(tudje)]}") if tudje else None
        rez.append(_kandidat(
            f"vision-{naziv.lower().split()[0]}", r,
            f"Prema vision opisu snimke naslovnice {d}, odjeljak „{naziv}“: {recenica}",
            f"Vision opis (model {s.get('model')}, snimka {_vrijeme(s.get('ts'))}), "
            f"odjeljak „{naziv}“: {odjeljci[naziv]}",
            upitna,
            podatak=f"praprod_snimka.opis / {naziv}",
            snimka_id=s.get("id")))
    return rez


def _cert_datum(cert):
    m = re.match(r"(\w{3})\s+(\d{1,2})\s+[\d:]+\s+(\d{4})", cert or "")
    if not m:
        return None
    mjeseci = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
               "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12}
    if m.group(1) not in mjeseci:
        return None
    return f"{int(m.group(2))}.{mjeseci[m.group(1)]}.{m.group(3)}.", int(m.group(3))


def kandidati_hocenski(snapshotovi, snimke):
    rez = []
    for r in najnoviji(snapshotovi):
        d = r["domena"]
        tls = (r.get("tls") or "").strip()
        rez.append(_kandidat(
            "tls", r,
            f"Stranica {d} koristi HTTPS s protokolom {tls}."
            if tls else f"Za domenu {d} TLS veza nije uspostavljena u pobiranju.",
            f"TLS: {tls or '(nema)'}; certifikat: {_cisti(r.get('cert'), 120) or '(nema)'}; "
            f"HTTP {r.get('status') or 'bez odgovora'}.",
            f"Stranica {d} koristi HTTPS s protokolom "
            f"{'TLSv1.2' if tls == 'TLSv1.3' else 'TLSv1.3'}.",
            podatak="praprod_snapshot.tls"))
        cert = _cert_datum(r.get("cert"))
        if cert:
            datum, godina = cert
            rez.append(_kandidat(
                "certifikat-istek", r,
                f"TLS certifikat domene {d} istječe {datum}",
                f"Certifikat (notAfter): {r.get('cert')}.",
                f"TLS certifikat domene {d} istječe {datum[:-5]}{godina + 2}.",
                podatak="praprod_snapshot.cert"))
        teh = r.get("tehnologije") or []
        rez.append(_kandidat(
            "tehnologije", r,
            f"Na naslovnici {d} prepoznate su tehnologije: "
            + (", ".join(teh) + "." if teh else "nijedna od praćenih."),
            f"Prepoznato u HTML-u: {', '.join(teh) if teh else '(ništa)'} "
            f"(snapshot {_vrijeme(r.get('ts'))}).",
            f"Na naslovnici {d} prepoznate su tehnologije: "
            + ("WordPress, Drupal, Joomla." if teh != ["WordPress", "Drupal", "Joomla"]
               else "React, Angular, Vue."),
            podatak="praprod_snapshot.tehnologije"))
        if r.get("server"):
            rez.append(_kandidat(
                "posluzitelj", r,
                f"Poslužitelj domene {d} u zaglavlju navodi: „{_cisti(r['server'], 80)}“.",
                f"Server zaglavlje: {r['server']}.",
                f"Poslužitelj domene {d} u zaglavlju navodi: „Microsoft-IIS/10.0“."
                if "Microsoft-IIS" not in r["server"] else
                f"Poslužitelj domene {d} u zaglavlju navodi: „Apache“.",
                podatak="praprod_snapshot.server"))
        dns = r.get("dns") or {}
        for tip in ("AAAA", "MX", "TXT"):
            ima = bool(dns.get(tip))
            rez.append(_kandidat(
                f"dns-{tip.lower()}", r,
                f"Domena {d} {'ima' if ima else 'nema'} DNS zapis tipa {tip}.",
                f"DNS zapisi: {', '.join(sorted(k for k in dns if k != 'greska')) or '(nema)'}"
                + (f"; {tip}: {_cisti(', '.join(dns[tip]), 160)}" if ima else "") + ".",
                f"Domena {d} {'nema' if ima else 'ima'} DNS zapis tipa {tip}.",
                podatak=f"praprod_snapshot.dns.{tip}"))
        if r.get("tekst_anon"):
            rez.append(_signal_kandidat(
                "autorska-prava", r, "copyright",
                f"U pobranom tekstu naslovnice {d} pronađena je oznaka autorskih prava (©/copyright).",
                f"U pobranom tekstu naslovnice {d} nije pronađena oznaka autorskih prava (©/copyright)."))
            rez.append(_signal_kandidat(
                "privatnost-kolacici", r, "privatnost",
                f"U pobranom tekstu naslovnice {d} pronađen je izraz za privatnost ili kolačiće.",
                f"U pobranom tekstu naslovnice {d} nije pronađen izraz za privatnost ni kolačiće."))
            rez.append(_signal_kandidat(
                "pristupacnost-signal", r, "pristupacnost",
                f"U pobranom tekstu naslovnice {d} pronađen je izraz „pristupačnost“.",
                f"U pobranom tekstu naslovnice {d} nije pronađen izraz „pristupačnost“."))
    return rez


def _whois_polja(whois):
    polja = {}
    for linija in (whois or "").splitlines():
        if ":" in linija and not linija.startswith("%"):
            k, v = linija.split(":", 1)
            polja[k.strip()] = v.strip()
    return polja


def kandidati_volner(snapshotovi, snimke):
    rez = []
    for r in najnoviji(snapshotovi):
        d = r["domena"]
        polja = _whois_polja(r.get("whois"))
        for kljuc, vrsta, opis in [
                ("Creation Date", "whois-registracija", "registrirana"),
                ("Updated Date", "whois-azuriranje", "zadnji put ažurirana u WHOIS-u"),
                ("Registrar Registration Expiration Date", "whois-istek",
                 "registracija joj istječe")]:
            if polja.get(kljuc):
                datum = _datum(polja[kljuc])
                godina = int(polja[kljuc][:4])
                rez.append(_kandidat(
                    vrsta, r,
                    f"Domena {d} {opis} {datum} (WHOIS).",
                    f"WHOIS {kljuc}: {polja[kljuc]}"
                    + (f"; registrar: {polja['Registrar']}" if polja.get("Registrar") else "")
                    + ".",
                    f"Domena {d} {opis} {datum[:-5]}{godina + 5}. (WHOIS).",
                    podatak=f"whois / {kljuc}"))
        tekst = r.get("tekst_anon") or ""
        godine = [int(g) for g in re.findall(r"\b(19\d\d|20[0-2]\d)\b", tekst)]
        if godine:
            godina, broj = Counter(godine).most_common(1)[0]
            # upitna godina mora biti godina koje u tekstu nema
            kriva = godina + 17
            while kriva in set(godine) or kriva > 2026:
                kriva -= 23
            rez.append(_kandidat(
                "godina-u-tekstu", r,
                f"Na naslovnici {d} spominje se godina {godina}."
                + (f" (u tekstu {broj}×)" if broj > 1 else ""),
                f"Godine pronađene u anonimiziranom tekstu naslovnice: "
                f"{', '.join(str(g) for g in sorted(set(godine))[:12])}"
                f"{'…' if len(set(godine)) > 12 else ''} (snapshot {_vrijeme(r.get('ts'))}).",
                f"Na naslovnici {d} spominje se godina {kriva}.",
                podatak="praprod_snapshot.tekst_anon / godine"))
        if tekst:
            rez.append(_signal_kandidat(
                "arhiv-povijest", r, "arhiv",
                f"U pobranom tekstu naslovnice {d} pronađen je izraz „arhiv“.",
                f"U pobranom tekstu naslovnice {d} nije pronađen izraz „arhiv“."))
        if r.get("kategorija") in BASTINSKE_KATEGORIJE and r.get("naslov"):
            rez.append(_kandidat(
                "ustanova-naslov", r,
                f"Ustanova na domeni {d} (kategorija {r.get('kategorija')}) "
                f"naslovnicu naslovljuje: „{_cisti(r['naslov'], 140)}“.",
                f"<title>: {_cisti(r['naslov'], 300)}; kategorija: {r.get('kategorija')}.",
                f"Ustanova na domeni {d} (kategorija {r.get('kategorija')}) "
                f"naslovnicu naslovljuje: „Početna stranica“.",
                podatak="praprod_snapshot.naslov"))
        rez.append(_kandidat(
            "uzorak-status", r,
            f"Domena {d} u uzorku od 100 domena pripada kategoriji "
            f"„{r.get('kategorija')}“ i u zadnjem pobiranju "
            f"({_vrijeme(r.get('ts'))}) "
            + (f"odgovorila je HTTP {r['status']}." if r.get("status")
               else "nije odgovorila."),
            f"Kategorija: {r.get('kategorija')}; HTTP status: "
            f"{r.get('status') or 'bez odgovora'}; robots: "
            f"{'dopušta' if r.get('robots_dopusteno') else 'zabranjuje'}.",
            f"Domena {d} u uzorku od 100 domena pripada kategoriji "
            f"„{r.get('kategorija')}“ i u zadnjem pobiranju "
            f"({_vrijeme(r.get('ts'))}) "
            + ("nije odgovorila." if r.get("status")
               else "odgovorila je HTTP 200."),
            podatak="praprod_snapshot.kategorija+status"))
    return rez


def _postotak(broj, ukupno):
    return round(100 * broj / ukupno) if ukupno else 0


def kandidati_dukic(snapshotovi, snimke):
    redovi = najnoviji(snapshotovi)
    ukupno = len(redovi)
    rez = []
    prazan = {"domena": f"uzorak ({ukupno} domena)", "kategorija": "sve",
              "url": "", "id": None}

    def agregat(vrsta, tvrdnja, dokaz, upitna, podatak, kategorija="sve"):
        rez.append(_kandidat(vrsta, prazan, tvrdnja, dokaz, upitna,
                             podatak=podatak, kategorija=kategorija))

    def broj_tvrdnja(vrsta, opis, broj, nazivnik=None, podatak="", kategorija="sve"):
        nazivnik = ukupno if nazivnik is None else nazivnik
        post = _postotak(broj, nazivnik)
        pomak = 7 if nazivnik >= 20 else 1
        krivi = broj + pomak if broj + pomak <= nazivnik else broj - pomak
        agregat(vrsta,
                f"{opis}: {broj} od {nazivnik} ({post} %).",
                f"Izbrojeno iz najnovijeg snapshota po domeni: {broj} / {nazivnik} "
                f"= {post} %.",
                f"{opis}: {krivi} od {nazivnik} ({_postotak(krivi, nazivnik)} %).",
                podatak, kategorija)

    agregat("ukupno-domena",
            f"Uzorak obuhvaća {ukupno} domena.",
            f"praprod_snapshot: {ukupno} različitih domena u uzorku.",
            f"Uzorak obuhvaća {ukupno - 7} domena.",
            "praprod_snapshot (distinct domena)")
    agregat("ukupno-snapshotova",
            f"Ukupno je pobrano {len(snapshotovi)} snapshotova za {ukupno} domena.",
            f"praprod_snapshot: {len(snapshotovi)} redova, {ukupno} različitih domena.",
            f"Ukupno je pobrano {len(snapshotovi) + 50} snapshotova za {ukupno} domena.",
            "praprod_snapshot (count)")
    broj_tvrdnja("http200", "Domene s HTTP 200 u zadnjem pobiranju",
                 sum(1 for r in redovi if r.get("status") == 200),
                 podatak="status = 200")
    broj_tvrdnja("bez-odgovora", "Domene bez HTTP odgovora u zadnjem pobiranju",
                 sum(1 for r in redovi if not r.get("status")),
                 podatak="status IS NULL")
    broj_tvrdnja("robots-zabrana", "Domene kojima robots.txt zabranjuje pobiranje",
                 sum(1 for r in redovi if not r.get("robots_dopusteno")),
                 podatak="robots_dopusteno = false")
    broj_tvrdnja("tls13", "Domene s TLSv1.3",
                 sum(1 for r in redovi if r.get("tls") == "TLSv1.3"),
                 podatak="tls = TLSv1.3")
    broj_tvrdnja("s-opisom", "Naslovnice s meta opisom",
                 sum(1 for r in redovi if r.get("opis")), podatak="opis <> ''")
    broj_tvrdnja("s-jezikom", "Naslovnice s navedenim lang atributom",
                 sum(1 for r in redovi if (r.get("jezik") or "").strip()),
                 podatak="jezik <> ''")
    broj_tvrdnja("s-embeddingom", "Domene sa semantičkim embeddingom",
                 sum(1 for r in redovi if r.get("embedding")),
                 podatak="embedding IS NOT NULL")
    for teh, broj in Counter(t for r in redovi
                             for t in (r.get("tehnologije") or [])).most_common():
        broj_tvrdnja("tehnologija-udio", f"Domene s tehnologijom {teh}", broj,
                     podatak=f"tehnologije ∋ {teh}")
    for jezik, broj in Counter((r.get("jezik") or "(bez lang atributa)")
                               for r in redovi).most_common():
        broj_tvrdnja("jezik-udio", f"Naslovnice s lang atributom „{jezik}“", broj,
                     podatak=f"jezik = {jezik}")
    for kat in sorted({r.get("kategorija") for r in redovi if r.get("kategorija")}):
        u_kat = [r for r in redovi if r.get("kategorija") == kat]
        broj_tvrdnja("kategorija-http200",
                     f"U kategoriji „{kat}“ domene s HTTP 200",
                     sum(1 for r in u_kat if r.get("status") == 200),
                     len(u_kat), "status = 200 po kategoriji", kat)
        broj_tvrdnja("kategorija-robots",
                     f"U kategoriji „{kat}“ domene s robots zabranom",
                     sum(1 for r in u_kat if not r.get("robots_dopusteno")),
                     len(u_kat), "robots po kategoriji", kat)
        broj_tvrdnja("kategorija-ga",
                     f"U kategoriji „{kat}“ domene s Google Analyticsom",
                     sum(1 for r in u_kat
                         if "Google Analytics" in (r.get("tehnologije") or [])),
                     len(u_kat), "Google Analytics po kategoriji", kat)
    # usporedbe tehnologija
    teh_broj = Counter(t for r in redovi for t in (r.get("tehnologije") or []))
    parovi = [("Google Analytics", "jQuery"), ("WordPress", "Drupal"),
              ("jQuery", "Bootstrap"), ("WordPress", "Joomla")]
    for a, b in parovi:
        if a in teh_broj and b in teh_broj and teh_broj[a] != teh_broj[b]:
            veci, manji = (a, b) if teh_broj[a] > teh_broj[b] else (b, a)
            agregat("usporedba-tehnologija",
                    f"Tehnologija {veci} češća je u uzorku od tehnologije {manji} "
                    f"({teh_broj[veci]} prema {teh_broj[manji]} domena).",
                    f"Broj domena po tehnologiji: {veci} {teh_broj[veci]}, "
                    f"{manji} {teh_broj[manji]} (od {ukupno}).",
                    f"Tehnologija {manji} češća je u uzorku od tehnologije {veci} "
                    f"({teh_broj[manji]} prema {teh_broj[veci]} domena).",
                    "tehnologije (usporedba)")
    if snimke:
        for status, naziv in [("ok", "uspješno snimljenih naslovnica s vision opisom"),
                              ("robots-zabrana", "domena nesnimljenih zbog robots zabrane"),
                              ("greska", "domena kod kojih snimanje nije uspjelo")]:
            broj = sum(1 for s in snimke if s.get("status") == status)
            broj_tvrdnja("snimke-status", f"Snimke: {naziv}", broj,
                         len(snimke), f"praprod_snimka.status = {status}")
    duljine = [len(r.get("tekst_anon") or "") for r in redovi if r.get("tekst_anon")]
    if duljine:
        prosjek = round(sum(duljine) / len(duljine))
        agregat("prosjek-teksta",
                f"Prosječna duljina anonimiziranog teksta naslovnice je "
                f"{prosjek} znakova (za {len(duljine)} domena s tekstom).",
                f"Zbroj duljina {sum(duljine)} / {len(duljine)} domena = {prosjek} znakova.",
                f"Prosječna duljina anonimiziranog teksta naslovnice je "
                f"{prosjek + 4000} znakova (za {len(duljine)} domena s tekstom).",
                "tekst_anon (prosjek duljine)")
    return rez


GENERATORI = {
    "hasenay": kandidati_hasenay,
    "horvat": kandidati_horvat,
    "velagic": kandidati_velagic,
    "selthofer": kandidati_selthofer,
    "hocenski": kandidati_hocenski,
    "volner": kandidati_volner,
    "dukic": kandidati_dukic,
}


def odaberi(kandidati, cilj):
    """Round-robin po vrsti (redoslijed prvog pojavljivanja), deterministički."""
    po_vrsti = {}
    for k in kandidati:
        po_vrsti.setdefault(k["vrsta"], []).append(k)
    for lista in po_vrsti.values():
        lista.sort(key=lambda k: (k["domena"], k["tvrdnja"]))
    rez, runde = [], 0
    while len(rez) < cilj:
        napredak = False
        for lista in po_vrsti.values():
            if runde < len(lista) and len(rez) < cilj:
                rez.append(lista[runde]); napredak = True
        if not napredak:
            break
        runde += 1
    return rez


def paket(slug, kandidati, cilj, pocetni_id):
    odabrani = odaberi(kandidati, cilj)
    rez = []
    for i, k in enumerate(odabrani):
        # otprilike svaka četvrta tvrdnja namjerno je upitna
        upitna = bool(k.get("upitna_tvrdnja")) and i % 4 == 3
        tvrdnja = k["upitna_tvrdnja"] if upitna else k["tvrdnja"]
        kljuc = hashlib.sha256(
            f"{slug}|{k['vrsta']}|{k['domena']}|{k['kategorija']}|"
            f"{k['izvor_podatak']}|{k['tvrdnja']}".encode()
        ).hexdigest()[:16]
        rez.append({
            "id": pocetni_id + i,
            "kljuc": kljuc,
            "strucnjak": slug,
            "strucnjak_ime": IME[slug],
            "podrucje": PODRUCJE[slug],
            "kategorija": k["kategorija"],
            "domena": k["domena"],
            "url": k["url"],
            "tvrdnja": tvrdnja,
            "dokaz": k["dokaz"],
            "izvor_tip": k["vrsta"],
            "izvor_podatak": k["izvor_podatak"],
            "snapshot_id": k.get("snapshot_id"),
            "snimka_id": k.get("snimka_id"),
            "upitna": upitna,
        })
    return rez


def pilot_paket(pilot):
    rez = []
    for t in sorted(pilot, key=lambda x: x["id"]):
        rez.append({
            "id": t["id"],
            "kljuc": hashlib.sha256(
                f"jakopec|pilot|{t.get('domena','')}|{t['id']}".encode()
            ).hexdigest()[:16],
            "strucnjak": "jakopec",
            "strucnjak_ime": IME["jakopec"],
            "podrucje": "Pilot",
            "kategorija": t.get("kategorija") or "",
            "domena": t.get("domena", ""),
            "url": t.get("url", ""),
            "tvrdnja": t.get("tvrdnja", ""),
            "dokaz": t.get("dokaz", ""),
            "izvor_tip": "pilot",
            "izvor_podatak": "tvrdnje-pilot.jsonl (prvi snapshot)",
            "snapshot_id": None,
            "snimka_id": None,
            "upitna": False,
        })
    return rez


def generiraj(snapshotovi, snimke, pilot):
    """Svi paketi; čista funkcija (bez baze), deterministička."""
    sve = []
    for slug, _ime, _pod, cilj, pocetni in STRUCNJACI:
        if slug == "jakopec":
            sve.extend(pilot_paket(pilot))
        else:
            sve.extend(paket(slug, GENERATORI[slug](snapshotovi, snimke),
                             cilj, pocetni))
    return sve


def ucitaj_iz_baze(db_url):
    import psycopg
    from psycopg.rows import dict_row
    with psycopg.connect(db_url, row_factory=dict_row) as conn:
        snapshotovi = conn.execute(
            "SELECT id,ts,domena,kategorija,url,status,naslov,opis,jezik,tls,"
            "cert,server,tehnologije,dns,whois,sadrzaj_hash,tekst_anon,"
            "embedding,robots_dopusteno,greska FROM praprod_snapshot "
            "ORDER BY ts,id").fetchall()
        snimke = []
        if conn.execute("SELECT to_regclass('praprod_snimka') AS t").fetchone()["t"]:
            snimke = conn.execute(
                "SELECT id,snapshot_id,ts,domena,url,status,datoteka,hash,"
                "velicina,sirina,visina,model,opis,greska FROM praprod_snimka "
                "ORDER BY ts,id").fetchall()
    for r in snapshotovi:
        r["tehnologije"] = r["tehnologije"] or []
        r["dns"] = r["dns"] or {}
    return snapshotovi, snimke


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    izlaz = argv[0] if argv else "tvrdnje/tvrdnje-sve.jsonl"
    pilot_datoteka = argv[1] if len(argv) > 1 else "tvrdnje/tvrdnje-pilot.jsonl"
    db = os.environ.get("DATABASE_URL",
                        "dbname=praprod_db user=praprod host=127.0.0.1")
    snapshotovi, snimke = ucitaj_iz_baze(db)
    pilot = []
    if os.path.exists(pilot_datoteka):
        with open(pilot_datoteka, encoding="utf-8") as f:
            pilot = [json.loads(r) for r in f if r.strip()]
    sve = generiraj(snapshotovi, snimke, pilot)
    with open(izlaz, "w", encoding="utf-8") as f:
        for t in sve:
            f.write(json.dumps(t, ensure_ascii=False, sort_keys=True) + "\n")
    po = Counter(t["strucnjak"] for t in sve)
    upitne = Counter(t["strucnjak"] for t in sve if t["upitna"])
    for slug, ime, podrucje, _cilj, _p in STRUCNJACI:
        print(f"{ime} ({podrucje}): {po[slug]} tvrdnji, "
              f"namjerno upitnih {upitne[slug]}")
    print(f"ukupno {len(sve)} tvrdnji -> {izlaz}")


if __name__ == "__main__":
    main()
