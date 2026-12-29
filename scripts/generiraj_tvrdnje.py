"""Generira pilot tvrdnje iz zadnjeg snapshota za potvrdu strucnjaka (JSONL)."""
import json, os, sys
import psycopg
DB=os.environ.get("DATABASE_URL","dbname=praprod_db user=praprod host=127.0.0.1")
def main(izlaz="tvrdnje/tvrdnje-pilot.jsonl"):
    with psycopg.connect(DB) as conn:
        redovi=conn.execute("""SELECT domena,kategorija,url,status,naslov,opis,jezik,tls,cert,server,tehnologije
            FROM praprod_snapshot WHERE ts=(SELECT max(ts) FROM praprod_snapshot) ORDER BY domena""").fetchall()
    tvrdnje=[]
    for i,(domena,kat,url,status,naslov,opis,jezik,tls,cert,server,teh) in enumerate(redovi):
        vrste=[
            (f"Stranica {domena} koristi HTTPS s protokolom {tls or 'nepoznatim'}.", f"TLS: {tls}, certifikat istice: {cert}"),
            (f"Stranica {domena} koristi tehnologije: {', '.join(teh) if teh else 'nisu prepoznate'}.", f"Prepoznato u HTML-u: {teh}"),
            (f"Naslov stranice {domena} je: {naslov or '(bez naslova)'}", f"Opis: {opis or '(bez opisa)'}"),
            (f"Stranica {domena} je na jeziku '{jezik or 'nije naveden'}' i kategorije {kat}.", f"lang atribut: {jezik}, HTTP status: {status}, server: {server}"),
        ]
        tekst,dokaz=vrste[i%len(vrste)]
        tvrdnje.append({"id":i+1,"podrucje":"tehnicka-analiza","kategorija":kat,"domena":domena,"url":url,
                         "tvrdnja":tekst,"dokaz":dokaz})
    with open(izlaz,"w",encoding="utf-8") as f:
        for t in tvrdnje: f.write(json.dumps(t,ensure_ascii=False)+"\n")
    print(f"{len(tvrdnje)} tvrdnji -> {izlaz}")
if __name__=="__main__":
    main(*sys.argv[1:])
