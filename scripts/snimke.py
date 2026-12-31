"""Snimke stranica uzorka i vision opis dizajna (PRAPROD korak 2).

Za najnoviji snapshot svake domene iz uzorka radi snimku naslovnice
headless Chromiumom (Playwright, 1280x800, JPEG), pohranjuje datoteku na
disk i zapis u PostgreSQL tablicu praprod_snimka (hash, veličina, status),
te lokalnim vision modelom na Ollami opisuje dizajn na hrvatskom
(tipografija, boje, raspored, slikovni elementi, gestalt).

Etika: domene kojima robots.txt zabranjuje pobiranje (robots_dopusteno =
false u snapshotu) NE snimaju se; za njih se upisuje samo zapis sa
statusom 'robots-zabrana'. Identificiramo se istim User-Agentom kao
snapshot pobiranje.

Pokretanje (ffosai): trajni worker (ADR 0031) neprestano provjerava
stranice aktivnih i završenih pobiranja s uključenim snimkama;
pauzirano i nacrt se ne obrađuju. Jednokratno:
    PLAYWRIGHT_BROWSERS_PATH=/opt/praprod/ms-playwright \
    DATABASE_URL=... /opt/praprod/venv/bin/python scripts/snimke.py \
        --iz-pobiranja --trajni

Opcije: --limit N, --domena X, --bez-vision, --samo-vision, --ponovno,
--iz-pobiranja, --trajni, --poll-seconds S.
Okruženje: DATABASE_URL, OLLAMA_URL (zadano http://127.0.0.1:11434),
VISION_MODEL (zadano gemma4:31b), VISION_MODEL_PRICUVA (zadano
qwen3-vl:8b), SNIMKE_DIR (zadano /opt/praprod/snimke).
Idempotentno: snapshot koji već ima uspješnu snimku s opisom preskače se
(osim uz --ponovno); snimka bez opisa dobiva opis u sljedećem prolazu.
"""
import argparse, base64, hashlib, io, json, os, re, sys, time, urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))
try:
    from utils.etika import USER_AGENT
except Exception:  # izvan repozitorija
    USER_AGENT = ("PRAPROD/1.0 (+https://praprod.ffos.hr; "
                  "istrazivacko pobiranje .hr domene)")

OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
DB = os.environ.get("DATABASE_URL", "dbname=praprod_db user=praprod host=127.0.0.1")
MODEL = os.environ.get("VISION_MODEL", "gemma4:31b")
MODEL_PRICUVA = os.environ.get("VISION_MODEL_PRICUVA", "qwen3-vl:8b")
SNIMKE_DIR = os.environ.get("SNIMKE_DIR", "/opt/praprod/snimke")
SIRINA, VISINA = 1280, 800

PROMPT = """Opiši dizajn ove naslovnice mrežnog mjesta na hrvatskom jeziku,
sažeto (najviše 220 riječi), točno u ovim odjeljcima:
Tipografija: ...
Boje: ...
Raspored: ...
Slikovni elementi: ...
Gestalt i ukupni dojam: ...
Opiši samo ono što se vidi na snimci; ne izmišljaj sadržaj koji nije
vidljiv i ne prepisuj duge tekstove sa stranice."""

SHEMA = """CREATE TABLE IF NOT EXISTS praprod_snimka(
    id bigserial PRIMARY KEY, snapshot_id bigint, ts timestamptz NOT NULL,
    domena text, url text, status text, datoteka text, hash text,
    velicina int, sirina int, visina int, model text, opis text,
    opis_ts timestamptz, greska text, trajanje_ms int,
    UNIQUE(snapshot_id))"""


def sigurno_ime(domena):
    """Ime datoteke iz domene, bez znakova koji bi izašli iz direktorija."""
    return re.sub(r"[^a-z0-9.-]", "_", (domena or "nepoznata").lower())


def relativna_putanja(domena, dan):
    return os.path.join(dan, sigurno_ime(domena) + ".jpg")


def hash_datoteke(podaci):
    return hashlib.sha256(podaci).hexdigest()


def odaberi_mete(redovi, postojece, ponovno=False):
    """Iz najnovijih snapshotova odluči što raditi po domeni.

    redovi: najnoviji snapshot po domeni; postojece: {snapshot_id: snimka}.
    Vraća popis (red, akcija), akcija: robots | snimi | opis | preskoci.
    """
    mete = []
    for r in redovi:
        if not r.get("robots_dopusteno", True):
            mete.append((r, "robots"))
            continue
        s = postojece.get(r.get("id"))
        if s and s.get("status") == "ok" and not ponovno:
            mete.append((r, "preskoci" if s.get("opis") else "opis"))
        else:
            mete.append((r, "snimi"))
    return mete


def izvuci_opis(odgovor):
    """Tekst opisa iz Ollama /api/chat odgovora (content, bez thinkinga)."""
    poruka = (odgovor or {}).get("message") or {}
    return (poruka.get("content") or "").strip()


def pripremi_sliku(podaci, max_sirina=640):
    """Smanji snimku za vision model (640 px): opis je jednako dobar, a
    poziv je višestruko brži nego s punom 1280 px snimkom (mjereno na
    ffosai: ~16 s naspram ~160 s po opisu). Bez Pillowa vraća original."""
    try:
        from PIL import Image
        slika = Image.open(io.BytesIO(podaci)).convert("RGB")
        if slika.width <= max_sirina:
            return podaci
        visina = round(slika.height * max_sirina / slika.width)
        izlaz = io.BytesIO()
        slika.resize((max_sirina, visina)).save(izlaz, "JPEG", quality=80)
        return izlaz.getvalue()
    except Exception:
        return podaci


def vision_opis(putanja, model=None, timeout=300):
    """Vision opis dizajna; vraća (opis, model). Pričuva ako je prazan.

    qwen3-vl:8b i s think=false troši tokene na razmišljanje, pa mu treba
    velik num_predict; gemma4:31b daje potpun hrvatski opis i bez toga.
    """
    with open(putanja, "rb") as f:
        slika = base64.b64encode(pripremi_sliku(f.read())).decode()
    for kandidat in [model or MODEL, MODEL_PRICUVA]:
        if not kandidat:
            continue
        num_predict = 2500 if "qwen3-vl" in kandidat else 700
        tijelo = {"model": kandidat, "stream": False, "think": False,
                  "messages": [{"role": "user", "content": PROMPT,
                                "images": [slika]}],
                  "options": {"temperature": 0.2,
                              "num_predict": num_predict}}
        req = urllib.request.Request(
            OLLAMA + "/api/chat", data=json.dumps(tijelo).encode(),
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                opis = izvuci_opis(json.load(r))
        except Exception:
            opis = ""
        if len(opis) >= 200:  # potpun opis ima svih pet odjeljaka
            return opis, kandidat
        if opis and kandidat == MODEL_PRICUVA:
            return opis, kandidat
    return "", model or MODEL


def snimi_jednu(stranica, url, odrediste):
    """Snimka jedne stranice; vraća (http_status, greška)."""
    odgovor = stranica.goto(url, wait_until="domcontentloaded", timeout=30000)
    stranica.wait_for_timeout(2500)
    os.makedirs(os.path.dirname(odrediste), exist_ok=True)
    stranica.screenshot(path=odrediste, type="jpeg", quality=85)
    return (odgovor.status if odgovor else None), ""


def upisi(conn, r, status, datoteka="", hash_="", velicina=None,
          model="", opis="", greska="", trajanje_ms=None):
    conn.execute(
        """INSERT INTO praprod_snimka(snapshot_id,ts,domena,url,status,
           datoteka,hash,velicina,sirina,visina,model,opis,opis_ts,greska,
           trajanje_ms,page_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
           (SELECT page_id FROM praprod_snapshot WHERE id=%s))
           ON CONFLICT (snapshot_id) DO UPDATE SET ts=EXCLUDED.ts,
           status=EXCLUDED.status, datoteka=EXCLUDED.datoteka,
           hash=EXCLUDED.hash, velicina=EXCLUDED.velicina,
           model=EXCLUDED.model, opis=EXCLUDED.opis,
           opis_ts=EXCLUDED.opis_ts, greska=EXCLUDED.greska,
           trajanje_ms=EXCLUDED.trajanje_ms, page_id=EXCLUDED.page_id""",
        (r["id"], datetime.now(timezone.utc), r["domena"], r["url"], status,
         datoteka, hash_, velicina, SIRINA, VISINA, model, opis,
         datetime.now(timezone.utc) if opis else None, greska, trajanje_ms,
         r["id"]))


def mete_iz_pobiranja(conn, limit=0):
    """Stranice pobiranja s uključenim snimkama (ADR 0019); opseg
    naslovnice = razina 1, sve = sve stranice. Bez postojeće snimke."""
    sql = """SELECT p.id AS page_id, p.url, d.domainname AS domena,
                    c.id AS crawling_id
             FROM page p
             JOIN crawling_domain cd ON cd.id = p.crawling_domain_id
             JOIN crawling c ON c.id = cd.crawling_id AND c.job_screenshots AND c.status NOT IN ('paused','draft')
             JOIN domain_history dh ON dh.id = cd.domain_history_id
             JOIN domains d ON d.id = dh.domain_id
             WHERE p.status_code = 200 AND p.robots_allowed
               AND (c.screenshot_scope = 'sve' OR p.level = 1)
               AND NOT EXISTS (SELECT 1 FROM praprod_snimka s
                               WHERE s.page_id = p.id AND s.status = 'ok')
               AND NOT EXISTS (SELECT 1 FROM praprod_snimka s
                               WHERE s.page_id = p.id AND s.status = 'greska'
                                 AND s.ts > now() - interval '1 hour')
             ORDER BY cd.crawling_id, p.id"""
    if limit:
        # Preuzimanje posla advisory lockom (ADR 0063): više instanci
        # ne radi istu stranicu; prozor kandidata pa lock pa limit,
        # inače bi sort zaključao sve kandidate.
        sql = (f"SELECT * FROM ({sql} LIMIT {int(limit) * 8}) k "
               "WHERE pg_try_advisory_lock(7101000000000 + k.page_id) "
               f"LIMIT {int(limit)}")
    return conn.execute(sql).fetchall()


def otkljucaj(conn, mete):
    for r in mete:
        conn.execute("SELECT pg_advisory_unlock(7101000000000 + %s)", (r["page_id"],))


def pobiranje_obradivo(conn, crawling_id):
    """Pauza/nacrt i isključena vrsta zaustavljaju i posao u tijeku."""
    red = conn.execute(
        "SELECT status, job_screenshots FROM crawling WHERE id = %s",
        (crawling_id,)).fetchone()
    return bool(red and red["job_screenshots"]
                and red["status"] not in ("paused", "draft"))


def upisi_stranicu(conn, r, status, datoteka="", hash_="", velicina=None,
                   greska="", trajanje_ms=None):
    conn.execute(
        """INSERT INTO praprod_snimka(snapshot_id,ts,domena,url,status,
           datoteka,hash,velicina,sirina,visina,greska,trajanje_ms,page_id)
           VALUES (NULL,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (datetime.now(timezone.utc), r["domena"], r["url"], status,
         datoteka, hash_, velicina, SIRINA, VISINA, greska, trajanje_ms,
         r["page_id"]))


def main_iz_pobiranja(limit=0):
    if os.path.isdir("/opt/praprod/ms-playwright"):
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH",
                              "/opt/praprod/ms-playwright")
    import psycopg
    from psycopg.rows import dict_row
    from playwright.sync_api import sync_playwright
    dan = datetime.now(timezone.utc).date().isoformat()
    broj = {"ok": 0, "greska": 0}
    with psycopg.connect(DB, row_factory=dict_row) as conn:
        conn.execute(SHEMA)
        mete = mete_iz_pobiranja(conn, limit)
        print(f"meta iz pobiranja: {len(mete)}", flush=True)
        if not mete:
            return 0
        try:
            return _snimi_mete(conn, mete, dan, broj)
        finally:
            otkljucaj(conn, mete)


def _snimi_mete(conn, mete, dan, broj):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        preglednik = pw.chromium.launch(headless=True,
                                        args=["--no-sandbox"])
        kontekst = preglednik.new_context(
            viewport={"width": SIRINA, "height": VISINA},
            user_agent=USER_AGENT, locale="hr-HR")
        for r in mete:
            if not pobiranje_obradivo(conn, r["crawling_id"]):
                print(f"preskačem {r['url']}: pobiranje pauzirano, "
                      "u nacrtu ili su snimke isključene", flush=True)
                continue
            pocetak = time.time()
            rel = os.path.join(
                dan, f"stranica-{r['page_id']}.jpg")
            puna = os.path.join(SNIMKE_DIR, rel)
            stranica = kontekst.new_page()
            try:
                snimi_jednu(stranica, r["url"], puna)
                with open(puna, "rb") as f:
                    podaci = f.read()
                upisi_stranicu(conn, r, "ok", rel,
                               hash_datoteke(podaci), len(podaci),
                               trajanje_ms=int(
                                   (time.time() - pocetak) * 1000))
                broj["ok"] += 1
            except Exception as ex:
                upisi_stranicu(conn, r, "greska",
                               greska=str(ex)[:500],
                               trajanje_ms=int(
                                   (time.time() - pocetak) * 1000))
                broj["greska"] += 1
            finally:
                stranica.close()
            conn.commit()
        preglednik.close()
    print(f"gotovo iz pobiranja: {broj}", flush=True)
    return broj["ok"] + broj["greska"]


def run_trajan(limit=20, poll_s=30, max_ciklusa=None, spavaj=time.sleep,
               obradi=None):
    """Trajni worker (ADR 0031): pun batch odmah nastavlja, inače spava."""
    obradi = obradi or (lambda: main_iz_pobiranja(limit))
    ukupno = ciklusi = 0
    while max_ciklusa is None or ciklusi < max_ciklusa:
        ciklusi += 1
        obradjeno = obradi() or 0
        ukupno += obradjeno
        if limit and obradjeno >= limit:
            continue
        if max_ciklusa is None or ciklusi < max_ciklusa:
            spavaj(poll_s)
    return ukupno


def main():
    ap = argparse.ArgumentParser(description="Snimke stranica + vision opis")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--domena", default="")
    ap.add_argument("--bez-vision", action="store_true")
    ap.add_argument("--samo-vision", action="store_true",
                    help="samo opisi za postojeće snimke bez opisa")
    ap.add_argument("--ponovno", action="store_true",
                    help="ponovno snimi i opiši i ono što već postoji")
    ap.add_argument("--iz-pobiranja", action="store_true",
                    help="stranice pobiranja s uključenim snimkama (ADR 0019)")
    ap.add_argument("--trajni", action="store_true",
                    help="trajni worker: čeka stranice pobiranja (ADR 0031)")
    ap.add_argument("--poll-seconds", type=int, default=30,
                    help="razmak provjere praznog reda (trajni worker)")
    args = ap.parse_args()
    if args.trajni:
        run_trajan(limit=args.limit or 20, poll_s=args.poll_seconds)
        return
    if args.iz_pobiranja:
        main_iz_pobiranja(args.limit)
        return

    if os.path.isdir("/opt/praprod/ms-playwright"):
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH",
                              "/opt/praprod/ms-playwright")
    import psycopg
    from psycopg.rows import dict_row
    dan = datetime.now(timezone.utc).date().isoformat()
    broj = {"ok": 0, "opisano": 0, "robots": 0, "greska": 0, "preskoceno": 0}

    with psycopg.connect(DB, row_factory=dict_row) as conn:
        conn.execute(SHEMA)
        redovi = conn.execute(
            """SELECT DISTINCT ON (domena) id,ts,domena,url,status,
               robots_dopusteno FROM praprod_snapshot
               ORDER BY domena, ts DESC, id DESC""").fetchall()
        postojece = {s["snapshot_id"]: s for s in conn.execute(
            "SELECT snapshot_id,status,opis,datoteka,hash,velicina "
            "FROM praprod_snimka").fetchall()}
        mete = odaberi_mete(redovi, postojece, args.ponovno)
        if args.domena:
            mete = [(r, a) for r, a in mete if r["domena"] == args.domena]
        if args.samo_vision:
            mete = [(r, a) for r, a in mete if a == "opis"]
        if args.limit:
            mete = mete[:args.limit]
        print(f"meta: {len(mete)} (od {len(redovi)} domena), model {MODEL}",
              flush=True)

        preglednik = kontekst = None
        if any(a == "snimi" for _, a in mete):
            from playwright.sync_api import sync_playwright
            pw = sync_playwright().start()
            preglednik = pw.chromium.launch(headless=True,
                                            args=["--no-sandbox"])
            kontekst = preglednik.new_context(
                viewport={"width": SIRINA, "height": VISINA},
                user_agent=USER_AGENT, locale="hr-HR")
        try:
            for r, akcija in mete:
                pocetak = time.time()
                if akcija == "preskoci":
                    broj["preskoceno"] += 1
                    continue
                if akcija == "robots":
                    upisi(conn, r, "robots-zabrana",
                          greska="robots.txt zabranjuje pobiranje")
                    conn.commit(); broj["robots"] += 1
                    print(f"{r['domena']}: robots-zabrana, ne snimam",
                          flush=True)
                    continue
                rel = relativna_putanja(r["domena"], dan)
                puna = os.path.join(SNIMKE_DIR, rel)
                if akcija == "opis":
                    s = postojece[r["id"]]
                    rel, puna = s["datoteka"], os.path.join(SNIMKE_DIR,
                                                            s["datoteka"])
                else:
                    stranica = kontekst.new_page()
                    try:
                        status, _ = snimi_jednu(stranica, r["url"], puna)
                    except Exception as ex:
                        upisi(conn, r, "greska", greska=str(ex)[:500],
                              trajanje_ms=int((time.time() - pocetak) * 1000))
                        conn.commit(); broj["greska"] += 1
                        print(f"{r['domena']}: GREŠKA {str(ex)[:120]}",
                              flush=True)
                        stranica.close(); continue
                    stranica.close()
                    with open(puna, "rb") as f:
                        podaci = f.read()
                    upisi(conn, r, "ok", rel, hash_datoteke(podaci),
                          len(podaci),
                          trajanje_ms=int((time.time() - pocetak) * 1000))
                    conn.commit(); broj["ok"] += 1
                    print(f"{r['domena']}: snimljeno HTTP {status} "
                          f"{len(podaci)} B", flush=True)
                if not args.bez_vision and os.path.isfile(puna):
                    opis, model = vision_opis(puna)
                    s = conn.execute(
                        "SELECT datoteka,hash,velicina FROM praprod_snimka "
                        "WHERE snapshot_id=%s", (r["id"],)).fetchone()
                    upisi(conn, r, "ok", s["datoteka"], s["hash"],
                          s["velicina"], model=model, opis=opis,
                          greska="" if opis else "vision model nije dao opis",
                          trajanje_ms=int((time.time() - pocetak) * 1000))
                    conn.commit()
                    if opis:
                        broj["opisano"] += 1
                        print(f"{r['domena']}: opisano ({model}, "
                              f"{len(opis)} znakova)", flush=True)
                    else:
                        print(f"{r['domena']}: opis NIJE dobiven", flush=True)
        finally:
            if preglednik:
                preglednik.close()
    print(f"gotovo: snimljeno {broj['ok']}, opisano {broj['opisano']}, "
          f"robots-zabrana {broj['robots']}, grešaka {broj['greska']}, "
          f"preskočeno {broj['preskoceno']}", flush=True)


if __name__ == "__main__":
    main()
