"""Dnevni snapshot uzorka .hr domena: DNS, WHOIS, stranica, TLS, tehnologije, embedding.

Postuje robots.txt, rate limit 2 s po hostu, anonimizira tekst prije pohrane.
Pohrana: PostgreSQL tablica praprod_snapshot. Embedding: lokalna Ollama bge-m3.
"""
import csv, hashlib, json, os, re, socket, ssl, subprocess, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html.parser import HTMLParser

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))
from utils.anonimizator import anonimiziraj
from utils.etika import EtikaPobiranja, USER_AGENT

OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
DB = os.environ.get("DATABASE_URL", "dbname=praprod_db user=praprod host=127.0.0.1")

TEHNOLOGIJE = {
    "WordPress": r"wp-content|wp-includes", "Drupal": r"sites/default/files|Drupal\.settings",
    "Joomla": r"/media/jui/|Joomla!", "React": r"data-reactroot|react",
    "Next.js": r"__NEXT_DATA__", "Vue": r"data-v-[0-9a-f]{8}|vue\.js", "Angular": r"ng-version",
    "jQuery": r"jquery[.-]", "Bootstrap": r"bootstrap(\.min)?\.(css|js)",
    "Tailwind": r"tailwind", "Google Analytics": r"googletagmanager|google-analytics",
    "Cloudflare": r"cloudflare", "WebP": r"\.webp", "AVIF": r"\.avif",
}

class Parser(HTMLParser):
    def __init__(self):
        super().__init__(); self.naslov=""; self.opis=""; self.jezik=""; self.tekst=[]; self._u=False
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag=="title": self._u=True
        if tag=="html": self.jezik=a.get("lang","")
        if tag=="meta" and a.get("name","").lower()=="description": self.opis=a.get("content","")
    def handle_endtag(self, tag):
        if tag=="title": self._u=False
    def handle_data(self, d):
        if self._u: self.naslov+=d
        if d.strip(): self.tekst.append(d.strip())

def dns_podaci(domena):
    out={}
    try: out["A"]=sorted({x[4][0] for x in socket.getaddrinfo(domena,443,socket.AF_INET)})
    except Exception as e: out["greska"]=str(e)
    for tip in ("AAAA","MX","NS","TXT"):
        try:
            r=subprocess.run(["dig","+short",tip,domena],capture_output=True,text=True,timeout=10)
            if r.stdout.strip(): out[tip]=r.stdout.strip().splitlines()
        except Exception: pass
    return out

def whois_podaci(domena):
    try:
        with socket.create_connection(("whois.dns.hr",43),timeout=10) as s:
            s.sendall((domena+"\r\n").encode()); podaci=b""
            while True:
                dio=s.recv(4096)
                if not dio: break
                podaci+=dio
        return anonimiziraj(podaci.decode("utf-8","ignore"))[:4000]
    except Exception as e:
        return f"greska: {e}"

def tls_podaci(domena):
    try:
        ctx=ssl.create_default_context()
        with socket.create_connection((domena,443),timeout=10) as sock:
            with ctx.wrap_socket(sock,server_hostname=domena) as ss:
                return ss.version(), ss.getpeercert().get("notAfter","")
    except Exception as e:
        return "", f"greska: {e}"

def embedding(tekst):
    try:
        req=urllib.request.Request(OLLAMA+"/api/embeddings",
            data=json.dumps({"model":"bge-m3","prompt":tekst[:4000]}).encode(),
            headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=120) as r:
            return json.load(r).get("embedding")
    except Exception:
        return None

def obradi(red, etika):
    url, domena, kategorija = red["url"], red["domena"], red["kategorija"]
    z={"domena":domena,"kategorija":kategorija,"url":url,"status":None,"naslov":"","opis":"",
       "jezik":"","tls":"","cert":"","server":"","tehnologije":[],"dns":{},"whois":"",
       "hash":"","tekst":"","embedding":None,"robots":True,"greska":""}
    z["dns"]=dns_podaci(domena); z["whois"]=whois_podaci(domena)
    z["tls"],z["cert"]=tls_podaci(domena)
    if not etika.smije_pobirati(url):
        z["robots"]=False; z["greska"]="robots.txt zabranjuje"; return z
    etika.cekaj_red(url)
    try:
        req=urllib.request.Request(url,headers={"User-Agent":USER_AGENT})
        with urllib.request.urlopen(req,timeout=20) as r:
            z["status"]=r.status; z["server"]=r.headers.get("Server","")
            html=r.read(2_000_000).decode(r.headers.get_content_charset() or "utf-8","ignore")
        p=Parser(); p.feed(html)
        z["naslov"]=p.naslov.strip()[:500]; z["opis"]=p.opis.strip()[:1000]; z["jezik"]=p.jezik
        tekst=anonimiziraj(" ".join(p.tekst))[:20000]
        z["tekst"]=tekst; z["hash"]=hashlib.sha256(tekst.encode()).hexdigest()
        z["tehnologije"]=[ime for ime,uz in TEHNOLOGIJE.items() if re.search(uz,html,re.I)]
        z["embedding"]=embedding(tekst)
    except Exception as e:
        z["greska"]=str(e)[:500]
    return z

def main():
    uzorak=sys.argv[1] if len(sys.argv)>1 else "uzorak/uzorak-100.csv"
    with open(uzorak,encoding="utf-8") as f: redovi=list(csv.DictReader(f))
    etika=EtikaPobiranja(min_razmak_s=2.0)
    with ThreadPoolExecutor(max_workers=10) as ex:
        rezultati=list(ex.map(lambda r: obradi(r,etika), redovi))
    import psycopg
    ts=datetime.now(timezone.utc)
    with psycopg.connect(DB) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS praprod_snapshot(
            id bigserial PRIMARY KEY, ts timestamptz NOT NULL, domena text, kategorija text,
            url text, status int, naslov text, opis text, jezik text, tls text, cert text,
            server text, tehnologije jsonb, dns jsonb, whois text, sadrzaj_hash text,
            tekst_anon text, embedding jsonb, robots_dopusteno boolean, greska text)""")
        for z in rezultati:
            conn.execute("""INSERT INTO praprod_snapshot(ts,domena,kategorija,url,status,naslov,opis,
                jezik,tls,cert,server,tehnologije,dns,whois,sadrzaj_hash,tekst_anon,embedding,
                robots_dopusteno,greska) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (ts,z["domena"],z["kategorija"],z["url"],z["status"],z["naslov"],z["opis"],z["jezik"],
                 z["tls"],z["cert"],z["server"],json.dumps(z["tehnologije"]),json.dumps(z["dns"]),
                 z["whois"],z["hash"],z["tekst"],json.dumps(z["embedding"]) if z["embedding"] else None,
                 z["robots"],z["greska"]))
    ok=sum(1 for z in rezultati if z["status"]==200)
    print(f"snapshot {ts.isoformat()}: {len(rezultati)} domena, HTTP 200: {ok}, "
          f"embedding: {sum(1 for z in rezultati if z['embedding'])}")
    # Dnevni puls i u tablice pobiranja (val Dnevni puls -> page, korak 5)
    try:
        import povezi_puls
        with psycopg.connect(DB) as conn:
            print("povezi_puls:", povezi_puls.povezi(conn))
    except Exception as e:
        print(f"povezi_puls nije uspio: {e}")

if __name__=="__main__":
    main()
