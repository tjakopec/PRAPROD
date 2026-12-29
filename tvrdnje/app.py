"""PRAPROD informacijski sustav za potvrdu tvrdnji stručnjaka.

Lijevi izbornik, nadzorna ploča, popis tvrdnji s filtrima i pretragom,
trenutna tvrdnja s dokazom, prethodna/sljedeća, statistika, izvoz JSONL.
Samo standardna biblioteka. Prijava privremenim kodom (env TVRDNJE_KOD);
za AAI@EduHr treba registrirati SP kod Srca (SAML/OIDC) pa zamijeniti
provjeru koda federiranom prijavom. Odgovori: SQLite.
"""
import csv, html, io, json, os, re, sqlite3, urllib.parse
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie

KOD = os.environ.get("TVRDNJE_KOD", "")
DATOTEKA = os.environ.get("TVRDNJE_DATOTEKA", "tvrdnje/tvrdnje-pilot.jsonl")
BAZA = os.environ.get("TVRDNJE_BAZA", "tvrdnje/odgovori.db")
PORT = int(os.environ.get("TVRDNJE_PORT", "3100"))
DATABASE_URL = os.environ.get("DATABASE_URL", "")

ODLUKE = {"tocno": "Točno", "netocno": "Netočno", "ispravak": "Ispravak"}

def tvrdnje():
    try:
        with open(DATOTEKA, encoding="utf-8") as f:
            return [json.loads(r) for r in f if r.strip()]
    except FileNotFoundError:
        return []

def baza():
    c = sqlite3.connect(BAZA)
    c.execute("""CREATE TABLE IF NOT EXISTS odgovori(
        tvrdnja_id int, strucnjak text, odluka text, ispravak text,
        ts datetime DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(tvrdnja_id, strucnjak))""")
    return c

def odgovori(ime):
    c = baza()
    return {r[0]: {"odluka": r[1], "ispravak": r[2] or "", "ts": r[3]}
            for r in c.execute(
                "SELECT tvrdnja_id,odluka,ispravak,ts FROM odgovori WHERE strucnjak=?", (ime,))}

def status(t, odg):
    o = odg.get(t["id"])
    return o["odluka"] if o else "neobradeno"

def filtriraj(sve, odg, q="", st="", podrucje="", kategorija=""):
    q = q.strip().lower()
    rez = []
    for t in sve:
        if st and status(t, odg) != st:
            continue
        if podrucje and t.get("podrucje", "") != podrucje:
            continue
        if kategorija and t.get("kategorija", "") != kategorija:
            continue
        if q and q not in (t.get("tvrdnja", "") + " " + t.get("domena", "") + " " +
                           t.get("dokaz", "")).lower():
            continue
        rez.append(t)
    return rez

def statistika(sve, odg):
    broj = Counter(status(t, odg) for t in sve)
    return {"ukupno": len(sve), "obradeno": len(sve) - broj["neobradeno"],
            "tocno": broj["tocno"], "netocno": broj["netocno"],
            "ispravak": broj["ispravak"], "neobradeno": broj["neobradeno"]}


# --- Pregled pobiranja (PostgreSQL praprod_snapshot) ---

def snapshot_svi():
    """Svi snapshotovi, najnoviji prvi. Vraća (redovi, greška)."""
    if not DATABASE_URL:
        return [], "DATABASE_URL nije podešen."
    try:
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
            redovi = conn.execute(
                "SELECT id,ts,domena,kategorija,url,status,naslov,opis,jezik,tls,cert,server,"
                "tehnologije,dns,whois,sadrzaj_hash,tekst_anon,embedding,robots_dopusteno,greska "
                "FROM praprod_snapshot ORDER BY ts DESC,id DESC").fetchall()
        for r in redovi:
            r["tehnologije"] = r["tehnologije"] or []
            r["dns"] = r["dns"] or {}
            r["embedding_dim"] = len(r["embedding"]) if r["embedding"] else 0
        return redovi, ""
    except Exception as ex:
        return [], f"Baza pobiranja nije dostupna: {ex}"

def najnoviji_po_domeni(redovi):
    videno, rez = set(), []
    for r in redovi:  # redovi su najnoviji prvi
        if r["domena"] not in videno:
            videno.add(r["domena"]); rez.append(r)
    return sorted(rez, key=lambda r: (r["kategorija"] or "", r["domena"] or ""))

def filtriraj_pobiranje(redovi, q="", kategorija="", status="", robots="", tehnologija=""):
    q = q.strip().lower(); rez = []
    for r in redovi:
        if kategorija and r["kategorija"] != kategorija:
            continue
        if status == "bez" and r["status"] is not None:
            continue
        if status and status != "bez" and str(r["status"]) != status:
            continue
        if robots == "da" and not r["robots_dopusteno"]:
            continue
        if robots == "ne" and r["robots_dopusteno"]:
            continue
        if tehnologija and tehnologija not in (r["tehnologije"] or []):
            continue
        if q and q not in " ".join(str(r.get(k) or "") for k in
                ("domena","url","naslov","opis","kategorija","server","jezik")).lower():
            continue
        rez.append(r)
    return rez

def statistika_pobiranja(svi, najnoviji):
    return {
        "domena": len(najnoviji), "snapshotova": len(svi),
        "dana": len({str(r["ts"])[:10] for r in svi}),
        "http200": sum(1 for r in najnoviji if r["status"] == 200),
        "bez_odgovora": sum(1 for r in najnoviji if r["status"] is None),
        "robots_zabrana": sum(1 for r in najnoviji if not r["robots_dopusteno"]),
        "embedding": sum(1 for r in najnoviji if r["embedding_dim"]),
        "tls13": sum(1 for r in najnoviji if r["tls"] == "TLSv1.3"),
        "kategorije": Counter(r["kategorija"] or "—" for r in najnoviji),
        "tehnologije": Counter(t for r in najnoviji for t in (r["tehnologije"] or [])),
        "jezici": Counter(r["jezik"] or "—" for r in najnoviji),
        "statusi": Counter(str(r["status"]) if r["status"] else "bez odgovora" for r in najnoviji),
        "po_danu": Counter(str(r["ts"])[:10] for r in svi),
    }

STIL = """
*{box-sizing:border-box}body{margin:0;font-family:system-ui,-apple-system,'Segoe UI',sans-serif;
background:#eef2f7;color:#14213d;font-size:18px;line-height:1.5}
a{color:#0b5cad}:focus-visible{outline:3px solid #f5b301;outline-offset:2px}
.okvir{display:flex;min-height:100vh}
aside{width:250px;flex:0 0 250px;background:linear-gradient(180deg,#0a1f44,#071633);color:#fff;
padding:1.4rem 1rem;display:flex;flex-direction:column;gap:.4rem;position:sticky;top:0;height:100vh}
.logo{font-size:1.7rem;font-weight:800;letter-spacing:.04em}.logo span{color:#37c8a3}
.podlogo{color:#a9bcd8;margin-bottom:1.6rem}
aside nav{display:flex;flex-direction:column;gap:.35rem}
aside nav a{color:#dbe6f5;text-decoration:none;padding:.8rem 1rem;border-radius:12px;font-size:1.05rem}
aside nav a:hover{background:#14305f}aside nav a.aktivno{background:#0b5cad;color:#fff;font-weight:700}
aside .broj{float:right;background:#f5b301;color:#14213d;border-radius:99px;padding:0 .55rem;font-weight:700}
aside .dno{margin-top:auto;color:#a9bcd8;font-size:.9rem}
main{flex:1;min-width:0;display:flex;flex-direction:column}
header{background:#fff;border-bottom:1px solid #d7e0ec;padding:.9rem 1.6rem;display:flex;
align-items:center;gap:1.2rem;flex-wrap:wrap;position:sticky;top:0;z-index:5}
header form{flex:1;min-width:220px}header input[type=search]{width:100%;font-size:1.05rem;
padding:.7rem 1rem;border:2px solid #c4d2e4;border-radius:12px}
.napredak-omot{min-width:220px;flex:1}.napredak{background:#e2e8f2;border-radius:99px;height:16px}
.napredak div{background:linear-gradient(90deg,#0b5cad,#37c8a3);height:16px;border-radius:99px}
.korisnik{font-weight:700}.odjava{background:#eef2f7;border:2px solid #c4d2e4;border-radius:12px;
padding:.55rem 1rem;text-decoration:none;color:#14213d;font-weight:600}
.sadrzaj{padding:1.6rem;max-width:1500px;width:100%;margin:0 auto}
h1{font-size:2rem;margin:.2rem 0 1rem}h2{margin-top:0}
.kartice{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:1rem;margin-bottom:1.4rem}
.kartica-stat{background:#fff;border-radius:18px;padding:1.2rem;box-shadow:0 2px 10px rgba(10,31,68,.08)}
.kartica-stat .veliki{font-size:2.6rem;font-weight:800;line-height:1.1}
.kartica-stat .naziv{color:#52657f;font-weight:600}
.raspored{display:grid;grid-template-columns:minmax(0,1fr) 380px;gap:1.4rem;align-items:start}
.panel{background:#fff;border-radius:18px;padding:1.6rem;box-shadow:0 2px 10px rgba(10,31,68,.08)}
.oznaka{display:inline-block;background:#e8f1fb;color:#0b5cad;font-weight:700;border-radius:99px;
padding:.2rem .8rem;margin-right:.4rem;font-size:.95rem}
.tvrdnja-tekst{font-size:1.65rem;font-weight:700;line-height:1.35;margin:1rem 0}
.dokaz{background:#f4f8fc;border-left:6px solid #0b5cad;border-radius:10px;padding:1rem 1.2rem;margin:1rem 0}
textarea{width:100%;font-size:1.1rem;min-height:6.5rem;border:2px solid #c4d2e4;border-radius:12px;padding:.8rem}
.gumbi{display:grid;grid-template-columns:repeat(3,1fr);gap:1rem;margin-top:1.2rem}
.gumbi button{font-size:1.5rem;font-weight:800;padding:1.3rem .6rem;border:0;border-radius:16px;
cursor:pointer;color:#fff}.gumbi button small{display:block;font-size:.95rem;font-weight:500;opacity:.9}
.tocno{background:#1a7f37}.netocno{background:#c1271b}.ispravi{background:#e8890c}
.gumbi button:hover{filter:brightness(1.1)}
.navigacija{display:flex;justify-content:space-between;align-items:center;gap:1rem;margin-top:1.4rem}
.navigacija a{background:#0a1f44;color:#fff;text-decoration:none;font-weight:700;font-size:1.1rem;
padding:.9rem 1.6rem;border-radius:14px}.navigacija a.onemoguceno{background:#b9c6d8;pointer-events:none}
.popis{list-style:none;margin:0;padding:0;max-height:72vh;overflow:auto}
.popis li a{display:block;text-decoration:none;color:#14213d;padding:.75rem .9rem;border-radius:12px;
border:1px solid transparent}.popis li a:hover{background:#f4f8fc}
.popis li a.trenutna{background:#e8f1fb;border-color:#0b5cad}
.popis .meta{color:#52657f;font-size:.9rem}
.tocka{display:inline-block;width:.8rem;height:.8rem;border-radius:50%;margin-right:.5rem}
.t-tocno{background:#1a7f37}.t-netocno{background:#c1271b}.t-ispravak{background:#e8890c}
.t-neobradeno{background:#b9c6d8}
table{width:100%;border-collapse:collapse;background:#fff;border-radius:14px;overflow:hidden}
th,td{text-align:left;padding:.8rem 1rem;border-bottom:1px solid #e2e8f2;vertical-align:top}
th{background:#0a1f44;color:#fff}
.filtri{display:flex;gap:.8rem;flex-wrap:wrap;margin-bottom:1.2rem}
.filtri select,.filtri input{font-size:1.05rem;padding:.65rem .9rem;border:2px solid #c4d2e4;border-radius:12px}
.filtri button{font-size:1.05rem;font-weight:700;padding:.65rem 1.4rem;border:0;border-radius:12px;
background:#0b5cad;color:#fff;cursor:pointer}
.status-oznaka{font-weight:700;border-radius:99px;padding:.15rem .7rem;white-space:nowrap}
.s-tocno{background:#dcf2e3;color:#145c28}.s-netocno{background:#fbe3e0;color:#8f1d12}
.s-ispravak{background:#fdeeda;color:#8a5205}.s-neobradeno{background:#e8edf4;color:#52657f}
.prijava{max-width:480px;margin:8vh auto;background:#fff;border-radius:20px;padding:2.2rem;
box-shadow:0 4px 24px rgba(10,31,68,.15)}
.prijava input{width:100%;font-size:1.2rem;padding:.8rem;border:2px solid #c4d2e4;border-radius:12px;margin:.3rem 0 1rem}
.prijava button{width:100%;font-size:1.4rem;font-weight:800;padding:1rem;border:0;border-radius:14px;
background:#1a7f37;color:#fff;cursor:pointer}
.greska{background:#fbe3e0;color:#8f1d12;border-radius:12px;padding:1rem;font-weight:700}
.prečaci{color:#52657f;text-align:center}
.tab-omot{overflow-x:auto}.detalji{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:1.4rem;align-items:start}
pre{white-space:pre-wrap;word-break:break-word;background:#f4f8fc;border-radius:12px;padding:1rem;font-size:.95rem;max-height:420px;overflow:auto}
.tekst-okvir{max-height:480px;overflow:auto;background:#fbfcfe;border:1px solid #e2e8f2;border-radius:12px;padding:1rem}
.mono{font-family:ui-monospace,monospace;font-size:.92rem;word-break:break-all}
.s-200{background:#dcf2e3;color:#145c28}.s-bez{background:#fbe3e0;color:#8f1d12}
@media(max-width:1000px){.raspored{grid-template-columns:1fr}}
@media(max-width:760px){.okvir{flex-direction:column}aside{width:auto;flex:none;height:auto;position:static}
aside nav{flex-direction:row;flex-wrap:wrap}.gumbi{grid-template-columns:1fr}.sadrzaj{padding:1rem}}
"""

def e(x):
    return html.escape(str(x or ""))

def upit(parametri):
    p = {k: v for k, v in parametri.items() if v}
    return ("?" + urllib.parse.urlencode(p)) if p else ""

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _posalji(self, tijelo, kod=200, zaglavlja=None, tip="text/html; charset=utf-8"):
        b = tijelo.encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Type", tip)
        for k, v in (zaglavlja or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def _ime(self):
        c = SimpleCookie(self.headers.get("Cookie", ""))
        return urllib.parse.unquote(c["strucnjak"].value) if "strucnjak" in c else ""

    def _okvir(self, ime, naslov, sadrzaj, aktivno, sve, odg, q=""):
        st = statistika(sve, odg)
        postotak = int(100 * st["obradeno"] / max(st["ukupno"], 1))
        stavke = [("/", "Nadzorna ploča", ""), ("/tvrdnje", "Popis tvrdnji", st["neobradeno"]),
                  ("/pobiranje", "Pobiranje", ""), ("/statistika", "Statistika", ""),
                  ("/izvoz", "Izvoz podataka", "")]
        nav = "".join(
            f'<a href="{u}" class="{"aktivno" if aktivno == u else ""}">{n}'
            f'{f"<span class=broj>{b}</span>" if b != "" else ""}</a>' for u, n, b in stavke)
        return f"""<!DOCTYPE html><html lang="hr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(naslov)} — PRAPROD</title><style>{STIL}</style></head><body>
<div class="okvir"><aside><div class="logo">PRA<span>PROD</span></div>
<div class="podlogo">Potvrda tvrdnji o .hr domeni</div><nav aria-label="Glavni izbornik">{nav}</nav>
<div class="dno">Projekt 581-UNIOS-66<br>Praćenje i analiza promjena<br>na .hr domeni</div></aside>
<main><header><form method="get" action="/tvrdnje" role="search">
<input type="search" name="q" value="{e(q)}" placeholder="Pretražite tvrdnje, domene, dokaze…"
aria-label="Pretraga tvrdnji"></form>
<div class="napredak-omot"><strong>{st['obradeno']}/{st['ukupno']} obrađeno ({postotak} %)</strong>
<div class="napredak" role="progressbar" aria-valuenow="{postotak}" aria-valuemin="0" aria-valuemax="100">
<div style="width:{postotak}%"></div></div></div>
<span class="korisnik">{e(ime)}</span><a class="odjava" href="/odjava">Odjava</a></header>
<div class="sadrzaj">{sadrzaj}</div></main></div></body></html>"""

    def _prijava_stranica(self, greska=""):
        return f"""<!DOCTYPE html><html lang="hr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Prijava — PRAPROD</title><style>{STIL}</style></head><body>
<div class="prijava"><div class="logo" style="color:#0a1f44">PRA<span>PROD</span></div>
<p>Potvrda tvrdnji o .hr domeni za stručnjake projekta.</p>
{f'<p class="greska">{e(greska)}</p>' if greska else ''}
<form method="post" action="/prijava">
<label>Ime i prezime<input name="ime" required autocomplete="name"></label>
<label>Kod za pristup<input name="kod" type="password" required></label>
<button>Prijava</button></form></div></body></html>"""

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        par = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
        ime = self._ime()
        if url.path == "/odjava":
            self._posalji("", 303, {"Location": "/",
                                    "Set-Cookie": "strucnjak=; Path=/; Max-Age=0; HttpOnly"})
            return
        if not ime:
            self._posalji(self._prijava_stranica())
            return
        sve, odg = tvrdnje(), odgovori(ime)
        if url.path == "/":
            self._nadzorna(ime, sve, odg)
        elif url.path == "/tvrdnje":
            self._popis(ime, sve, odg, par)
        elif url.path.startswith("/tvrdnja/"):
            self._tvrdnja(ime, sve, odg, par, url.path.rsplit("/", 1)[1])
        elif url.path == "/pobiranje":
            self._pobiranje(ime, sve, odg, par)
        elif url.path == "/pobiranje/statistika":
            self._pobiranje_statistika(ime, sve, odg)
        elif url.path in ("/pobiranje/izvoz.csv", "/pobiranje/izvoz.json"):
            self._pobiranje_izvoz(par, url.path.endswith(".csv"))
        elif url.path.startswith("/pobiranje/"):
            self._pobiranje_detalj(ime, sve, odg, par,
                                  urllib.parse.unquote(url.path[len("/pobiranje/"):]))
        elif url.path == "/statistika":
            self._statistika(ime, sve, odg)
        elif url.path == "/izvoz":
            c = baza()
            redovi = c.execute("SELECT tvrdnja_id,strucnjak,odluka,ispravak,ts FROM odgovori "
                               "ORDER BY ts").fetchall()
            tijelo = "\n".join(json.dumps(
                {"tvrdnja_id": r[0], "strucnjak": r[1], "odluka": r[2],
                 "ispravak": r[3], "ts": r[4]}, ensure_ascii=False) for r in redovi)
            self._posalji(tijelo, tip="application/x-ndjson; charset=utf-8",
                          zaglavlja={"Content-Disposition":
                                     "attachment; filename=praprod-odgovori.jsonl"})
        else:
            self._posalji("Nema", 404)

    def _nadzorna(self, ime, sve, odg):
        st = statistika(sve, odg)
        kartice = "".join(
            f'<div class="kartica-stat"><div class="naziv">{n}</div>'
            f'<div class="veliki">{v}</div></div>' for n, v in [
                ("Ukupno tvrdnji", st["ukupno"]), ("Obrađeno", st["obradeno"]),
                ("Točno", st["tocno"]), ("Netočno", st["netocno"]),
                ("Ispravci", st["ispravak"]), ("Preostalo", st["neobradeno"])])
        sljedeca = next((t for t in sve if status(t, odg) == "neobradeno"), None)
        nastavi = (f'<p><a class="odjava" style="font-size:1.2rem;padding:1rem 2rem" '
                   f'href="/tvrdnja/{sljedeca["id"]}">Nastavite s tvrdnjom '
                   f'{sljedeca["id"]} →</a></p>' if sljedeca else
                   "<p><strong>Hvala, sve tvrdnje su obrađene.</strong></p>")
        podrucja = Counter(t.get("podrucje", "—") for t in sve)
        kat = Counter(t.get("kategorija", "—") for t in sve)
        tablica = lambda naslov, brojac: (
            f'<div class="panel"><h2>{naslov}</h2><table>'
            + "".join(f"<tr><td>{e(k)}</td><td><strong>{v}</strong></td></tr>"
                      for k, v in brojac.most_common()) + "</table></div>")
        sadrzaj = (f"<h1>Nadzorna ploča</h1><div class='kartice'>{kartice}</div>{nastavi}"
                   f"<div class='raspored'>{tablica('Tvrdnje po području', podrucja)}"
                   f"{tablica('Tvrdnje po kategoriji', kat)}</div>")
        self._posalji(self._okvir(ime, "Nadzorna ploča", sadrzaj, "/", sve, odg))

    def _filtri_obrazac(self, sve, par):
        podrucja = sorted({t.get("podrucje", "") for t in sve if t.get("podrucje")})
        kategorije = sorted({t.get("kategorija", "") for t in sve if t.get("kategorija")})
        def opcije(vrijednosti, odabrano, sve_naziv):
            return (f'<option value="">{sve_naziv}</option>' + "".join(
                f'<option value="{e(v)}" {"selected" if v == odabrano else ""}>{e(v)}</option>'
                for v in vrijednosti))
        statusi = [("neobradeno", "Neobrađene"), ("tocno", "Točne"),
                   ("netocno", "Netočne"), ("ispravak", "Ispravci")]
        return f"""<form class="filtri" method="get" action="/tvrdnje">
<input type="search" name="q" value="{e(par.get('q',''))}" placeholder="Pretraga…" aria-label="Pretraga">
<select name="status" aria-label="Status">{opcije([s for s,_ in statusi], par.get('status',''), 'Svi statusi')}</select>
<select name="podrucje" aria-label="Područje">{opcije(podrucja, par.get('podrucje',''), 'Sva područja')}</select>
<select name="kategorija" aria-label="Kategorija">{opcije(kategorije, par.get('kategorija',''), 'Sve kategorije')}</select>
<button>Prikaži</button></form>"""

    def _popis(self, ime, sve, odg, par):
        rez = filtriraj(sve, odg, par.get("q", ""), par.get("status", ""),
                        par.get("podrucje", ""), par.get("kategorija", ""))
        kontekst = upit({k: par.get(k, "") for k in ("q", "status", "podrucje", "kategorija")})
        redovi = "".join(
            f'<tr><td><strong>{t["id"]}</strong></td>'
            f'<td><a href="/tvrdnja/{t["id"]}{kontekst}">{e(t.get("tvrdnja",""))}</a><br>'
            f'<span class="meta">{e(t.get("domena",""))} · {e(t.get("podrucje",""))}'
            f'{" · " + e(t["kategorija"]) if t.get("kategorija") else ""}</span></td>'
            f'<td><span class="status-oznaka s-{status(t, odg)}">'
            f'{ODLUKE.get(status(t, odg), "Neobrađeno")}</span></td></tr>' for t in rez)
        sadrzaj = (f"<h1>Popis tvrdnji</h1>{self._filtri_obrazac(sve, par)}"
                   f"<p>Prikazano <strong>{len(rez)}</strong> od {len(sve)} tvrdnji.</p>"
                   f"<table><tr><th>#</th><th>Tvrdnja</th><th>Status</th></tr>{redovi}</table>")
        self._posalji(self._okvir(ime, "Popis tvrdnji", sadrzaj, "/tvrdnje", sve, odg,
                                  par.get("q", "")))

    def _tvrdnja(self, ime, sve, odg, par, id_tekst):
        try:
            tid = int(id_tekst)
        except ValueError:
            self._posalji("Nema", 404)
            return
        rez = filtriraj(sve, odg, par.get("q", ""), par.get("status", ""),
                        par.get("podrucje", ""), par.get("kategorija", ""))
        if not any(t["id"] == tid for t in rez):
            rez = sve
        t = next((x for x in sve if x["id"] == tid), None)
        if t is None:
            self._posalji("Nema", 404)
            return
        i = [x["id"] for x in rez].index(tid)
        kontekst = upit({k: par.get(k, "") for k in ("q", "status", "podrucje", "kategorija")})
        prethodna = rez[i - 1] if i > 0 else None
        sljedeca = rez[i + 1] if i + 1 < len(rez) else None
        moj = odg.get(tid, {})
        popis = "".join(
            f'<li><a class="{"trenutna" if x["id"] == tid else ""}" '
            f'href="/tvrdnja/{x["id"]}{kontekst}">'
            f'<span class="tocka t-{status(x, odg)}"></span><strong>{x["id"]}.</strong> '
            f'{e(x.get("tvrdnja","")[:90])}<br><span class="meta">{e(x.get("domena",""))} · '
            f'{ODLUKE.get(status(x, odg), "Neobrađeno")}</span></a></li>' for x in rez)
        nav = f"""<div class="navigacija">
<a class="{'' if prethodna else 'onemoguceno'}"
 href="{f'/tvrdnja/{prethodna["id"]}{kontekst}' if prethodna else '#'}">← Prethodna</a>
<span>Tvrdnja {i + 1} od {len(rez)}</span>
<a class="{'' if sljedeca else 'onemoguceno'}"
 href="{f'/tvrdnja/{sljedeca["id"]}{kontekst}' if sljedeca else '#'}">Sljedeća →</a></div>"""
        sadrzaj = f"""<h1>Tvrdnja {tid}</h1><div class="raspored">
<div class="panel">
<span class="oznaka">{e(t.get('podrucje',''))}</span>
{f'<span class="oznaka">{e(t["kategorija"])}</span>' if t.get('kategorija') else ''}
<span class="oznaka">{e(t.get('domena',''))}</span>
{f'<span class="status-oznaka s-{moj["odluka"]}">Vaša ocjena: {ODLUKE[moj["odluka"]]}</span>' if moj else ''}
<p class="tvrdnja-tekst">{e(t.get('tvrdnja',''))}</p>
<div class="dokaz"><strong>Dokaz:</strong> {e(t.get('dokaz',''))}<br>
<a href="{e(t.get('url',''))}" target="_blank" rel="noopener">{e(t.get('url',''))}</a></div>
<form method="post" action="/odgovor">
<input type="hidden" name="id" value="{tid}">
<input type="hidden" name="kontekst" value="{e(kontekst)}">
<label for="ispravak"><strong>Ispravak</strong> (ako tvrdnja nije točna, napišite kako glasi točno)</label>
<textarea id="ispravak" name="ispravak">{e(moj.get('ispravak',''))}</textarea>
<div class="gumbi">
<button class="tocno" name="odluka" value="tocno" accesskey="1">✓ Točno<small>tipka 1</small></button>
<button class="netocno" name="odluka" value="netocno" accesskey="2">✗ Netočno<small>tipka 2</small></button>
<button class="ispravi" name="odluka" value="ispravak" accesskey="3">✎ Ispravi<small>tipka 3</small></button>
</div></form>{nav}
<p class="prečaci">Tipkovnica: 1 Točno · 2 Netočno · 3 Ispravi · ← → prethodna/sljedeća</p>
</div>
<div class="panel"><h2>Popis tvrdnji</h2><ul class="popis">{popis}</ul></div></div>
<script>
document.addEventListener('keydown',function(ev){{
 if(ev.target.tagName==='TEXTAREA'||ev.target.tagName==='INPUT')return;
 var g={{'1':'.tocno','2':'.netocno','3':'.ispravi'}}[ev.key];
 if(g)document.querySelector(g).click();
 if(ev.key==='ArrowLeft'&&{json.dumps(bool(prethodna))})location.href={json.dumps(f'/tvrdnja/{prethodna["id"]}{kontekst}' if prethodna else '')};
 if(ev.key==='ArrowRight'&&{json.dumps(bool(sljedeca))})location.href={json.dumps(f'/tvrdnja/{sljedeca["id"]}{kontekst}' if sljedeca else '')};
}});
var tr=document.querySelector('.popis .trenutna');if(tr)tr.scrollIntoView({{block:'center'}});
</script>"""
        self._posalji(self._okvir(ime, f"Tvrdnja {tid}", sadrzaj, "/tvrdnje", sve, odg))

    def _pobiranje_filtri(self, najnoviji, par):
        kategorije = sorted({r["kategorija"] for r in najnoviji if r["kategorija"]})
        tehnologije = sorted({t for r in najnoviji for t in (r["tehnologije"] or [])})
        statusi = sorted({str(r["status"]) for r in najnoviji if r["status"]})
        def opcije(parovi, odabrano, sve_naziv):
            return (f'<option value="">{sve_naziv}</option>' + "".join(
                f'<option value="{e(v)}" {"selected" if v == odabrano else ""}>{e(n)}</option>'
                for v, n in parovi))
        return f"""<form class="filtri" method="get" action="/pobiranje">
<input type="search" name="q" value="{e(par.get('q',''))}" placeholder="Pretraga domena, naslova…" aria-label="Pretraga pobiranja">
<select name="kategorija" aria-label="Kategorija">{opcije([(k,k) for k in kategorije], par.get('kategorija',''), 'Sve kategorije')}</select>
<select name="status" aria-label="HTTP status">{opcije([(s,'HTTP '+s) for s in statusi]+[('bez','Bez odgovora')], par.get('status',''), 'Svi statusi')}</select>
<select name="robots" aria-label="Robots">{opcije([('da','Robots dopušta'),('ne','Robots zabranjuje')], par.get('robots',''), 'Robots: sve')}</select>
<select name="tehnologija" aria-label="Tehnologija">{opcije([(t,t) for t in tehnologije], par.get('tehnologija',''), 'Sve tehnologije')}</select>
<button>Prikaži</button></form>"""

    def _pobiranje(self, ime, sve, odg, par):
        svi, greska = snapshot_svi()
        najnoviji = najnoviji_po_domeni(svi)
        rez = filtriraj_pobiranje(najnoviji, par.get("q", ""), par.get("kategorija", ""),
                                  par.get("status", ""), par.get("robots", ""),
                                  par.get("tehnologija", ""))
        kontekst = upit({k: par.get(k, "") for k in
                         ("q", "kategorija", "status", "robots", "tehnologija")})
        st = statistika_pobiranja(svi, najnoviji)
        kartice = "".join(
            f'<div class="kartica-stat"><div class="naziv">{n}</div>'
            f'<div class="veliki">{v}</div></div>' for n, v in [
                ("Domene", st["domena"]), ("HTTP 200", st["http200"]),
                ("Bez odgovora", st["bez_odgovora"]), ("Robots zabrana", st["robots_zabrana"]),
                ("S embeddingom", st["embedding"]), ("Snapshotova", st["snapshotova"])])
        redovi = "".join(
            f'<tr><td><a href="/pobiranje/{urllib.parse.quote(r["domena"] or "")}{kontekst}">'
            f'<strong>{e(r["domena"])}</strong></a><br><span class="meta">{e(r["naslov"])}</span></td>'
            f'<td>{e(r["kategorija"])}</td>'
            f'<td><span class="status-oznaka s-{r["status"] or "bez"}">'
            f'{r["status"] or "bez odgovora"}</span></td>'
            f'<td>{"da" if r["robots_dopusteno"] else "<strong>ne</strong>"}</td>'
            f'<td>{e(r["jezik"])}</td><td>{e(r["tls"])}</td>'
            f'<td>{e(", ".join(r["tehnologije"] or []))}</td>'
            f'<td>{e(str(r["ts"])[:16])}</td></tr>' for r in rez)
        sadrzaj = f"""<h1>Pobiranje .hr domena</h1>
{f'<p class="greska">{e(greska)}</p>' if greska else ''}
<div class="kartice">{kartice}</div>
<p><a class="odjava" href="/pobiranje/statistika">Statistika pobiranja</a>
<a class="odjava" href="/pobiranje/izvoz.csv{kontekst}">Izvoz CSV</a>
<a class="odjava" href="/pobiranje/izvoz.json{kontekst}">Izvoz JSON</a></p>
{self._pobiranje_filtri(najnoviji, par)}
<p>Prikazano <strong>{len(rez)}</strong> od {len(najnoviji)} domena (najnoviji snapshot po domeni).</p>
<div class="tab-omot"><table><tr><th>Domena</th><th>Kategorija</th><th>Status</th><th>Robots</th>
<th>Jezik</th><th>TLS</th><th>Tehnologije</th><th>Snapshot</th></tr>{redovi}</table></div>"""
        self._posalji(self._okvir(ime, "Pobiranje", sadrzaj, "/pobiranje", sve, odg))

    def _pobiranje_detalj(self, ime, sve, odg, par, domena):
        svi, greska = snapshot_svi()
        povijest = [r for r in svi if r["domena"] == domena]
        if not povijest:
            self._posalji(self._okvir(ime, "Pobiranje",
                          f'<h1>Pobiranje</h1><p class="greska">{e(greska or "Domena nije pronađena.")}</p>',
                          "/pobiranje", sve, odg), 404)
            return
        r = povijest[0]
        najnoviji = najnoviji_po_domeni(svi)
        rez = filtriraj_pobiranje(najnoviji, par.get("q", ""), par.get("kategorija", ""),
                                  par.get("status", ""), par.get("robots", ""),
                                  par.get("tehnologija", ""))
        if not any(x["domena"] == domena for x in rez):
            rez = najnoviji
        i = [x["domena"] for x in rez].index(domena)
        kontekst = upit({k: par.get(k, "") for k in
                         ("q", "kategorija", "status", "robots", "tehnologija")})
        prethodna = rez[i - 1] if i > 0 else None
        sljedeca = rez[i + 1] if i + 1 < len(rez) else None
        nav = f"""<div class="navigacija">
<a class="{'' if prethodna else 'onemoguceno'}"
 href="{f'/pobiranje/{urllib.parse.quote(prethodna["domena"])}{kontekst}' if prethodna else '#'}">← Prethodna</a>
<span>Domena {i + 1} od {len(rez)} · <a href="/pobiranje{kontekst}">natrag na popis</a></span>
<a class="{'' if sljedeca else 'onemoguceno'}"
 href="{f'/pobiranje/{urllib.parse.quote(sljedeca["domena"])}{kontekst}' if sljedeca else '#'}">Sljedeća →</a></div>"""
        dns_redovi = "".join(
            f"<tr><td><strong>{e(tip)}</strong></td><td class='mono'>"
            f"{e(', '.join(v) if isinstance(v, list) else v)}</td></tr>"
            for tip, v in sorted((r["dns"] or {}).items()))
        pov_redovi = "".join(
            f'<tr><td>{e(str(x["ts"])[:16])}</td><td>{x["status"] or "bez odgovora"}</td>'
            f'<td>{"da" if x["robots_dopusteno"] else "ne"}</td><td>{e(x["tls"])}</td>'
            f'<td>{e(", ".join(x["tehnologije"] or []))}</td>'
            f'<td class="mono">{e((x["sadrzaj_hash"] or "")[:16])}</td>'
            f'<td>{x["embedding_dim"] or "—"}</td><td>{e(x["greska"])}</td></tr>'
            for x in povijest)
        sadrzaj = f"""<h1>{e(domena)}</h1>
<span class="oznaka">{e(r['kategorija'])}</span>
<span class="status-oznaka s-{r['status'] or 'bez'}">HTTP {r['status'] or 'bez odgovora'}</span>
<span class="oznaka">robots: {'dopušta' if r['robots_dopusteno'] else 'zabranjuje'}</span>
<span class="oznaka">snapshot {e(str(r['ts'])[:16])}</span>
{f'<p class="greska">{e(r["greska"])}</p>' if r['greska'] else ''}
{nav}
<div class="detalji" style="margin-top:1.4rem">
<div class="panel"><h2>Stranica</h2><table>
<tr><td><strong>URL</strong></td><td><a href="{e(r['url'])}" target="_blank" rel="noopener">{e(r['url'])}</a></td></tr>
<tr><td><strong>Naslov</strong></td><td>{e(r['naslov'])}</td></tr>
<tr><td><strong>Opis</strong></td><td>{e(r['opis'])}</td></tr>
<tr><td><strong>Jezik</strong></td><td>{e(r['jezik'])}</td></tr>
<tr><td><strong>Poslužitelj</strong></td><td>{e(r['server'])}</td></tr>
<tr><td><strong>Tehnologije</strong></td><td>{e(', '.join(r['tehnologije'] or []))}</td></tr>
<tr><td><strong>Hash sadržaja</strong></td><td class="mono">{e(r['sadrzaj_hash'])}</td></tr>
<tr><td><strong>Embedding</strong></td><td>{f"bge-m3, {r['embedding_dim']} dimenzija" if r['embedding_dim'] else 'nema'}</td></tr>
</table></div>
<div class="panel"><h2>TLS i DNS</h2><table>
<tr><td><strong>TLS</strong></td><td>{e(r['tls'])}</td></tr>
<tr><td><strong>Certifikat do</strong></td><td>{e(r['cert'])}</td></tr>{dns_redovi}</table></div>
<div class="panel"><h2>WHOIS (anonimizirano)</h2><pre>{e(r['whois'])}</pre></div>
<div class="panel"><h2>Anonimizirani tekst ({len(r['tekst_anon'] or '')} znakova)</h2>
<div class="tekst-okvir">{e(r['tekst_anon'])}</div></div>
</div>
<div class="panel" style="margin-top:1.4rem"><h2>Povijest snapshotova ({len(povijest)})</h2>
<div class="tab-omot"><table><tr><th>Vrijeme</th><th>Status</th><th>Robots</th><th>TLS</th>
<th>Tehnologije</th><th>Hash</th><th>Embedding dim.</th><th>Greška</th></tr>{pov_redovi}</table></div></div>
{nav}"""
        self._posalji(self._okvir(ime, domena, sadrzaj, "/pobiranje", sve, odg))

    def _pobiranje_statistika(self, ime, sve, odg):
        svi, greska = snapshot_svi()
        najnoviji = najnoviji_po_domeni(svi)
        st = statistika_pobiranja(svi, najnoviji)
        def tablica(naslov, brojac):
            return (f'<div class="panel"><h2>{naslov}</h2><table>'
                    + "".join(f"<tr><td>{e(k)}</td><td><strong>{v}</strong></td></tr>"
                              for k, v in brojac.most_common()) + "</table></div>")
        kartice = "".join(
            f'<div class="kartica-stat"><div class="naziv">{n}</div>'
            f'<div class="veliki">{v}</div></div>' for n, v in [
                ("Domene", st["domena"]), ("Snapshotova", st["snapshotova"]),
                ("Dana pobiranja", st["dana"]), ("HTTP 200", st["http200"]),
                ("TLS 1.3", st["tls13"]), ("S embeddingom", st["embedding"])])
        sadrzaj = f"""<h1>Statistika pobiranja</h1>
{f'<p class="greska">{e(greska)}</p>' if greska else ''}
<div class="kartice">{kartice}</div>
<div class="detalji">{tablica('Po kategoriji', st['kategorije'])}
{tablica('Tehnologije', st['tehnologije'])}{tablica('HTTP statusi', st['statusi'])}
{tablica('Jezici', st['jezici'])}{tablica('Snapshotovi po danu', st['po_danu'])}</div>"""
        self._posalji(self._okvir(ime, "Statistika pobiranja", sadrzaj,
                                  "/pobiranje", sve, odg))

    def _pobiranje_izvoz(self, par, csv_format):
        svi, _ = snapshot_svi()
        rez = filtriraj_pobiranje(najnoviji_po_domeni(svi), par.get("q", ""),
                                  par.get("kategorija", ""), par.get("status", ""),
                                  par.get("robots", ""), par.get("tehnologija", ""))
        stupci = ["ts", "domena", "kategorija", "url", "status", "naslov", "opis", "jezik",
                  "tls", "cert", "server", "tehnologije", "dns", "whois", "sadrzaj_hash",
                  "tekst_anon", "embedding_dim", "robots_dopusteno", "greska"]
        if csv_format:
            izlaz = io.StringIO()
            pisac = csv.writer(izlaz)
            pisac.writerow(stupci)
            for r in rez:
                pisac.writerow([json.dumps(r[c], ensure_ascii=False)
                                if isinstance(r[c], (list, dict)) else r[c] for c in stupci])
            self._posalji(izlaz.getvalue(), tip="text/csv; charset=utf-8",
                          zaglavlja={"Content-Disposition":
                                     "attachment; filename=praprod-pobiranje.csv"})
        else:
            podaci = [{c: (str(r[c]) if c == "ts" else r[c]) for c in stupci} for r in rez]
            self._posalji(json.dumps(podaci, ensure_ascii=False, indent=1),
                          tip="application/json; charset=utf-8",
                          zaglavlja={"Content-Disposition":
                                     "attachment; filename=praprod-pobiranje.json"})

    def _statistika(self, ime, sve, odg):
        st = statistika(sve, odg)
        c = baza()
        po_strucnjaku = c.execute(
            "SELECT strucnjak,odluka,COUNT(*) FROM odgovori GROUP BY strucnjak,odluka "
            "ORDER BY strucnjak").fetchall()
        redovi = "".join(f"<tr><td>{e(r[0])}</td><td>{ODLUKE.get(r[1], r[1])}</td>"
                         f"<td><strong>{r[2]}</strong></td></tr>" for r in po_strucnjaku)
        podrucja = {}
        for t in sve:
            p = podrucja.setdefault(t.get("podrucje", "—"), Counter())
            p[status(t, odg)] += 1
        redovi_p = "".join(
            f"<tr><td>{e(p)}</td><td>{sum(b.values())}</td><td>{b['tocno']}</td>"
            f"<td>{b['netocno']}</td><td>{b['ispravak']}</td><td>{b['neobradeno']}</td></tr>"
            for p, b in sorted(podrucja.items()))
        sadrzaj = f"""<h1>Statistika</h1>
<div class="kartice">{''.join(
    f'<div class="kartica-stat"><div class="naziv">{n}</div><div class="veliki">{v}</div></div>'
    for n, v in [("Ukupno", st['ukupno']), ("Obrađeno", st['obradeno']),
                 ("Točno", st['tocno']), ("Netočno", st['netocno']),
                 ("Ispravci", st['ispravak']), ("Preostalo", st['neobradeno'])])}</div>
<div class="raspored"><div class="panel"><h2>Po području</h2>
<table><tr><th>Područje</th><th>Ukupno</th><th>Točno</th><th>Netočno</th><th>Ispravci</th>
<th>Preostalo</th></tr>{redovi_p}</table></div>
<div class="panel"><h2>Po stručnjaku</h2>
<table><tr><th>Stručnjak</th><th>Odluka</th><th>Broj</th></tr>{redovi}</table></div></div>"""
        self._posalji(self._okvir(ime, "Statistika", sadrzaj, "/statistika", sve, odg))

    def do_POST(self):
        duljina = int(self.headers.get("Content-Length", 0))
        podaci = urllib.parse.parse_qs(self.rfile.read(duljina).decode("utf-8"))
        if self.path == "/prijava":
            if KOD and podaci.get("kod", [""])[0] != KOD:
                self._posalji(self._prijava_stranica("Pogrešan kod za pristup."), 403)
                return
            ime = podaci.get("ime", [""])[0].strip()[:80]
            if not ime:
                self._posalji(self._prijava_stranica("Upišite ime i prezime."), 400)
                return
            self._posalji("", 303, {"Location": "/",
                                    "Set-Cookie": f"strucnjak={urllib.parse.quote(ime)}; "
                                                  "Path=/; HttpOnly; SameSite=Lax"})
            return
        if self.path == "/odgovor":
            ime = self._ime()
            if not ime:
                self._posalji("", 303, {"Location": "/"})
                return
            tid = int(podaci["id"][0])
            odluka = podaci.get("odluka", [""])[0]
            if odluka not in ODLUKE:
                self._posalji("Nepoznata odluka", 400)
                return
            c = baza()
            c.execute("INSERT OR REPLACE INTO odgovori(tvrdnja_id,strucnjak,odluka,ispravak) "
                      "VALUES (?,?,?,?)",
                      (tid, ime, odluka, podaci.get("ispravak", [""])[0].strip()))
            c.commit()
            kontekst = podaci.get("kontekst", [""])[0]
            if not re.fullmatch(r"(\?[A-Za-z0-9_=&%+.-]*)?", kontekst):
                kontekst = ""
            sve, odg = tvrdnje(), odgovori(ime)
            par = {k: v[0] for k, v in
                   urllib.parse.parse_qs(kontekst.lstrip("?")).items()}
            rez = filtriraj(sve, odg, par.get("q", ""), par.get("status", ""),
                            par.get("podrucje", ""), par.get("kategorija", ""))
            sljedeca = next((t for t in rez if t["id"] > tid), None) or \
                next((t for t in sve if status(t, odg) == "neobradeno"), None)
            cilj = f"/tvrdnja/{sljedeca['id']}{kontekst}" if sljedeca else "/"
            self._posalji("", 303, {"Location": cilj})
            return
        self._posalji("Nema", 404)

if __name__ == "__main__":
    print(f"PRAPROD tvrdnje na portu {PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
