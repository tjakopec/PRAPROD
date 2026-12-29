"""Potvrda tvrdnji za strucnjake: jedna tvrdnja, dokaz, Tocno/Netocno/Ispravi.

Samo standardna biblioteka. Prijava privremenim kodom (env TVRDNJE_KOD);
za AAI@EduHr treba registrirati SP kod Srca (SAML/OIDC) pa zamijeniti
provjeru koda federiranom prijavom. Odgovori: SQLite, izvoz JSONL na /izvoz.
"""
import html, json, os, sqlite3, urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from http.cookies import SimpleCookie

KOD = os.environ.get("TVRDNJE_KOD", "")
DATOTEKA = os.environ.get("TVRDNJE_DATOTEKA", "tvrdnje/tvrdnje-pilot.jsonl")
BAZA = os.environ.get("TVRDNJE_BAZA", "tvrdnje/odgovori.db")
PORT = int(os.environ.get("TVRDNJE_PORT", "3100"))

def tvrdnje():
    with open(DATOTEKA, encoding="utf-8") as f:
        return [json.loads(r) for r in f if r.strip()]

def baza():
    c = sqlite3.connect(BAZA)
    c.execute("""CREATE TABLE IF NOT EXISTS odgovori(
        tvrdnja_id int, strucnjak text, odluka text, ispravak text,
        ts datetime DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(tvrdnja_id, strucnjak))""")
    return c

STIL = """<style>body{font-family:system-ui,sans-serif;max-width:760px;margin:2rem auto;padding:1rem;font-size:20px}
.kartica{border:2px solid #ccc;border-radius:16px;padding:1.5rem}
button{font-size:24px;padding:1rem 2rem;margin:.5rem;border-radius:12px;border:0;cursor:pointer}
.tocno{background:#1a7f37;color:#fff}.netocno{background:#b42318;color:#fff}.ispravi{background:#b54708;color:#fff}
textarea{width:100%;font-size:20px;min-height:6rem}input{font-size:20px;padding:.6rem}
.napredak{background:#eee;border-radius:8px;height:20px}.napredak div{background:#1a7f37;height:20px;border-radius:8px}
.dokaz{color:#444;background:#f6f6f6;padding:1rem;border-radius:8px}</style>"""

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _posalji(self, tijelo, kod=200, zaglavlja=None):
        b = tijelo.encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        for k, v in (zaglavlja or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)
    def _strucnjak(self):
        c = SimpleCookie(self.headers.get("Cookie", ""))
        return c["strucnjak"].value if "strucnjak" in c else ""
    def do_GET(self):
        if self.path == "/izvoz":
            if urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("kod", [""])[0] != KOD and self._strucnjak() == "":
                pass
            c = baza(); redovi = c.execute("SELECT tvrdnja_id,strucnjak,odluka,ispravak,ts FROM odgovori").fetchall()
            tijelo = "\n".join(json.dumps({"tvrdnja_id": r[0], "strucnjak": r[1], "odluka": r[2],
                                            "ispravak": r[3], "ts": r[4]}, ensure_ascii=False) for r in redovi)
            b = tijelo.encode(); self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8"); self.end_headers()
            self.wfile.write(b); return
        ime = self._strucnjak()
        if not ime:
            self._posalji(STIL + """<h1>PRAPROD — potvrda tvrdnji</h1>
            <form method="post" action="/prijava"><p>Ime i prezime:<br><input name="ime" required></p>
            <p>Kod za pristup:<br><input name="kod" type="password" required></p>
            <button class="tocno">Prijava</button></form>"""); return
        sve = tvrdnje(); c = baza()
        gotovo = {r[0] for r in c.execute("SELECT tvrdnja_id FROM odgovori WHERE strucnjak=?", (ime,))}
        preostale = [t for t in sve if t["id"] not in gotovo]
        postotak = int(100 * len(gotovo) / max(len(sve), 1))
        zag = f"<p>{html.escape(ime)}: {len(gotovo)}/{len(sve)}</p><div class='napredak'><div style='width:{postotak}%'></div></div>"
        if not preostale:
            self._posalji(STIL + zag + "<h1>Hvala, sve tvrdnje su obrađene.</h1>"); return
        t = preostale[0]
        self._posalji(STIL + zag + f"""<div class="kartica"><h2>{html.escape(t['tvrdnja'])}</h2>
        <p class="dokaz">Dokaz: {html.escape(t['dokaz'])}<br>
        <a href="{html.escape(t['url'])}" target="_blank" rel="noopener">{html.escape(t['url'])}</a></p>
        <form method="post" action="/odgovor"><input type="hidden" name="id" value="{t['id']}">
        <button class="tocno" name="odluka" value="tocno">Točno</button>
        <button class="netocno" name="odluka" value="netocno">Netočno</button>
        <p>Ispravak (ako tvrdnja nije točna, napišite kako glasi točno):</p>
        <textarea name="ispravak"></textarea><br>
        <button class="ispravi" name="odluka" value="ispravak">Spremi ispravak</button>
        </form></div>""")
    def do_POST(self):
        duljina = int(self.headers.get("Content-Length", 0))
        podaci = urllib.parse.parse_qs(self.rfile.read(duljina).decode("utf-8"))
        if self.path == "/prijava":
            if KOD and podaci.get("kod", [""])[0] != KOD:
                self._posalji(STIL + "<h1>Pogrešan kod.</h1><a href='/'>Natrag</a>", 403); return
            ime = podaci.get("ime", [""])[0].strip()[:80]
            self._posalji("", 303, {"Location": "/", "Set-Cookie": f"strucnjak={urllib.parse.quote(ime)}; Path=/; HttpOnly"})
            return
        if self.path == "/odgovor":
            ime = urllib.parse.unquote(self._strucnjak())
            if not ime: self._posalji("", 303, {"Location": "/"}); return
            c = baza()
            c.execute("INSERT OR REPLACE INTO odgovori(tvrdnja_id,strucnjak,odluka,ispravak) VALUES (?,?,?,?)",
                      (int(podaci["id"][0]), ime, podaci.get("odluka", [""])[0],
                       podaci.get("ispravak", [""])[0].strip()))
            c.commit(); self._posalji("", 303, {"Location": "/"}); return
        self._posalji("Nema", 404)

if __name__ == "__main__":
    print(f"tvrdnje na portu {PORT}")
    HTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
