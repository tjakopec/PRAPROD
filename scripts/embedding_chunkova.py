"""Embedding text_chunk redova modelom bge-m3 (korak 4, ADR 0050).

Chunkovi nastaju tijekom pobiranja (stranice i dokumenti); ovaj posao
puni embedding vector(1024) i biljezi embedding_model. Idempotentno:
obradjuju se samo redovi bez embeddinga, pa se moze pokretati vise
puta i nastaviti nakon prekida.

Ubrzanje (ADR 0050, izmjereno 2026-12-31 na ffosaiju): stari put
Ollama /api/embed batch 32 davao je ~2.500 chunkova/min, a veci batch
i paralelni zahtjevi na istu Ollamu nisu pomagali (jedan runner).
Zato:
- zadani backend je sentence-transformers (BAAI/bge-m3, FP16) izravno
  na jednoj L40 u zasebnom venvu (/opt/praprod/venv-embedding),
  batch 8 sortiran po duljini
  (izmjereno najbrze: batch 8 ~14.300/min po GPU, 256 ~5.700/min);
  dva workera, po jedan na svakoj L40, zajedno ~28.900/min;
- deduplikacija po hashu teksta: isti chunk (izbornici, podnozja,
  predlosci) embedda se jednom, vektor se kopira ostalima, ukljucujuci
  kopiranje vec izracunatog vektora istog teksta iz baze;
- kandidati se dohvacaju u stranicama (ne fetchall svih), upis je
  bulk (executemany), commit po stranici;
- Ollama ostaje pricuvni backend (PRAPROD_EMBEDDING_BACKEND=ollama),
  s vise endpointova (PRAPROD_OLLAMA_URLS, zarezom) i paralelnim
  workerima koji se rasporedjuju po endpointovima.

Primjer (ffosai):
  set -a; . /etc/praprod/praprod.env; set +a
  /opt/praprod/venv-embedding/bin/python scripts/embedding_chunkova.py --trajni
  /opt/praprod/venv/bin/python scripts/embedding_chunkova.py --limit 100
"""
import argparse
import hashlib
import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

MODEL = os.environ.get("PRAPROD_EMBEDDING_MODEL", "bge-m3")
ST_MODEL = os.environ.get("PRAPROD_EMBEDDING_ST_MODEL", "BAAI/bge-m3")
BACKEND = os.environ.get("PRAPROD_EMBEDDING_BACKEND", "sentence-transformers")
OLLAMA = os.environ.get("PRAPROD_OLLAMA_URL", "http://localhost:11434")
OLLAMA_URLS = [u.strip() for u in os.environ.get(
    "PRAPROD_OLLAMA_URLS", OLLAMA).split(",") if u.strip()]


def embed_batch(tekstovi, model=MODEL, ollama=OLLAMA, timeout=300):
    """Batch embedding preko Ollama /api/embed; vraca listu vektora."""
    req = urllib.request.Request(
        ollama + "/api/embed",
        data=json.dumps({"model": model, "input": tekstovi}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["embeddings"]


_st_model = None


def embed_st(tekstovi, batch=8):
    """Embedding sentence-transformers modelom na GPU (FP16, L40)."""
    global _st_model
    if _st_model is None:
        import torch
        from sentence_transformers import SentenceTransformer
        uredjaj = os.environ.get("PRAPROD_EMBEDDING_DEVICE", "cuda:1")
        if not torch.cuda.is_available():
            uredjaj = "cpu"
        _st_model = SentenceTransformer(
            ST_MODEL, device=uredjaj,
            model_kwargs={"torch_dtype": torch.float16}
            if uredjaj.startswith("cuda") else {})
    vektori = _st_model.encode(
        tekstovi, batch_size=batch, normalize_embeddings=True,
        show_progress_bar=False)
    return [v.tolist() for v in vektori]


def vektor_literal(vektor):
    return "[" + ",".join(repr(float(x)) for x in vektor) + "]"


def _uvjet(val_id):
    """Uvjet kandidata: ukljucen embedding, ne pauzirano/nacrt (ADR 0019/0022)."""
    uvjet = ("tc.embedding IS NULL AND ("
             "p.crawling_domain_id IN (SELECT cd.id FROM crawling_domain cd "
             "JOIN crawling c ON c.id = cd.crawling_id WHERE c.job_embedding AND c.status NOT IN ('paused','draft')) "
             "OR pr.crawling_domain_id IN (SELECT cd.id FROM crawling_domain cd "
             "JOIN crawling c ON c.id = cd.crawling_id WHERE c.job_embedding AND c.status NOT IN ('paused','draft')))")
    parametri = []
    if val_id:
        uvjet += (" AND (p.crawling_domain_id IN (SELECT id FROM "
                  "crawling_domain WHERE crawling_id = %s) OR "
                  "pr.crawling_domain_id IN (SELECT id FROM "
                  "crawling_domain WHERE crawling_id = %s))")
        parametri += [val_id, val_id]
    return uvjet, parametri


def _kopiraj_postojece(conn, val_id):
    """Deduplikacija: vektor istog teksta kopira se iz baze (ADR 0050)."""
    uvjet, parametri = _uvjet(val_id)
    # UPDATE ... FROM s LEFT JOIN na ciljnu tablicu nije dopusten; zato
    # uvjet kandidata ide kroz EXISTS podupit nad istim chunkom.
    sql = ("UPDATE text_chunk tc SET embedding = src.embedding, "
           "embedding_model = src.embedding_model "
           "FROM (SELECT DISTINCT ON (chunk_text) chunk_text, embedding, "
           "embedding_model FROM text_chunk WHERE embedding IS NOT NULL "
           "ORDER BY chunk_text, id) src "
           "WHERE src.chunk_text = tc.chunk_text AND tc.embedding IS NULL "
           "AND EXISTS (SELECT 1 FROM text_chunk tc2 "
           "LEFT JOIN page p ON p.id = tc2.page_id "
           "LEFT JOIN document_text dt ON dt.id = tc2.document_text_id "
           "LEFT JOIN page_resource pr ON pr.id = dt.page_resource_id "
           f"WHERE tc2.id = tc.id AND {uvjet.replace('tc.', 'tc2.')})")
    with conn.cursor() as cur:
        cur.execute(sql, parametri)
        kopirano = cur.rowcount
    conn.commit()
    return kopirano


def _embedaj(tekstovi, batch, workera, embed):
    """Embedda jedinstvene tekstove; vraca listu vektora istim redom."""
    # Sortiranje po duljini smanjuje padding (ADR 0050).
    redoslijed = sorted(range(len(tekstovi)), key=lambda i: len(tekstovi[i]))
    sortirani = [tekstovi[i][:4000] for i in redoslijed]
    dijelovi = [sortirani[i:i + batch]
                for i in range(0, len(sortirani), batch)]
    if embed is not None:
        rezultati = [embed(d) for d in dijelovi]
    elif BACKEND == "ollama":
        def posao(par):
            idx, dio = par
            return embed_batch(dio, ollama=OLLAMA_URLS[idx % len(OLLAMA_URLS)])
        with ThreadPoolExecutor(max_workers=max(1, workera)) as ex:
            rezultati = list(ex.map(posao, enumerate(dijelovi)))
    else:
        rezultati = [embed_st(d, batch=batch) for d in dijelovi]
    vektori = [None] * len(tekstovi)
    pozicija = 0
    for dio_rezultat in rezultati:
        for vektor in dio_rezultat:
            vektori[redoslijed[pozicija]] = vektor
            pozicija += 1
    return vektori


def obradjuj(conn, val_id=None, limit=0, batch=8, embed=None,
             workera=4, stranica=4096):
    """Puni embedding chunkovima bez njega; vraca statistiku."""
    statistika = {"kandidata": 0, "upisano": 0, "kopirano": 0,
                  "jedinstvenih": 0, "greske": 0}
    try:
        statistika["kopirano"] = _kopiraj_postojece(conn, val_id)
        statistika["upisano"] += statistika["kopirano"]
    except Exception as e:
        conn.rollback()
        print(f"[-] deduplikacija: {e}", flush=True)
    uvjet, parametri = _uvjet(val_id)
    sql = ("SELECT tc.id, tc.chunk_text FROM text_chunk tc "
           "LEFT JOIN page p ON p.id = tc.page_id "
           "LEFT JOIN document_text dt ON dt.id = tc.document_text_id "
           "LEFT JOIN page_resource pr ON pr.id = dt.page_resource_id "
           f"WHERE {uvjet} ORDER BY tc.id LIMIT %s "
           "FOR UPDATE OF tc SKIP LOCKED")
    preostalo = limit
    while True:
        velicina = stranica if not limit else min(stranica, preostalo)
        if velicina <= 0:
            break
        with conn.cursor() as cur:
            cur.execute(sql, parametri + [velicina])
            redovi = cur.fetchall()
        if not redovi:
            break
        statistika["kandidata"] += len(redovi)
        # Deduplikacija unutar stranice po hashu teksta.
        jedinstveni, kljucevi = {}, []
        for chunk_id, tekst in redovi:
            kljuc = hashlib.sha256(tekst.encode()).hexdigest()
            kljucevi.append(kljuc)
            jedinstveni.setdefault(kljuc, tekst)
        tekstovi = list(jedinstveni.values())
        statistika["jedinstvenih"] += len(tekstovi)
        try:
            vektori = _embedaj(tekstovi, batch, workera, embed)
        except Exception as e:
            conn.rollback()
            statistika["greske"] += len(redovi)
            print(f"[-] embedding stranice: {e}", flush=True)
            break
        po_kljucu = dict(zip(jedinstveni.keys(), vektori))
        upis = []
        for (chunk_id, _tekst), kljuc in zip(redovi, kljucevi):
            vektor = po_kljucu.get(kljuc)
            if not vektor or len(vektor) != 1024:
                statistika["greske"] += 1
                continue
            upis.append((vektor_literal(vektor), MODEL, chunk_id))
        with conn.cursor() as cur:
            cur.executemany(
                "UPDATE text_chunk SET embedding = %s::vector, "
                "embedding_model = %s WHERE id = %s", upis)
        conn.commit()
        statistika["upisano"] += len(upis)
        print(f"    embedding {statistika['upisano']} "
              f"(jedinstvenih {statistika['jedinstvenih']}, "
              f"kopirano {statistika['kopirano']})", flush=True)
        if limit:
            preostalo -= len(redovi)
        if len(redovi) < velicina:
            break
    return statistika


def run_trajan(limit=8192, poll_s=30, batch=8, workera=4,
               max_ciklusa=None, spavaj=time.sleep, obradi=None):
    """Trajni worker (ADR 0050): puna stranica odmah nastavlja."""
    if obradi is None:
        import psycopg

        def obradi():
            with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
                return obradjuj(conn, limit=limit, batch=batch,
                                workera=workera)["upisano"]
    ukupno = ciklusi = 0
    while max_ciklusa is None or ciklusi < max_ciklusa:
        ciklusi += 1
        try:
            obradjeno = obradi() or 0
        except Exception as e:
            print(f"[-] ciklus embeddinga: {e}", flush=True)
            obradjeno = 0
        ukupno += obradjeno
        if limit and obradjeno >= limit:
            continue
        if max_ciklusa is None or ciklusi < max_ciklusa:
            spavaj(poll_s)
    return ukupno


def main(argv=None):
    p = argparse.ArgumentParser(description="Embedding text_chunk (bge-m3)")
    p.add_argument("--val-id", type=int, default=None)
    p.add_argument("--limit", type=int, default=0, help="0 = svi")
    p.add_argument("--batch", type=int, default=8)
    p.add_argument("--workera", type=int, default=4,
                   help="paralelni workeri za Ollama backend")
    p.add_argument("--trajni", action="store_true")
    p.add_argument("--poll-seconds", type=int, default=30)
    args = p.parse_args(argv)
    if args.trajni:
        run_trajan(limit=args.limit or 8192, poll_s=args.poll_seconds,
                   batch=args.batch, workera=args.workera)
        return 0
    import psycopg
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        statistika = obradjuj(conn, args.val_id, args.limit, args.batch,
                              workera=args.workera)
    print(json.dumps(statistika, ensure_ascii=False))
    return 0 if not statistika["greske"] else 1


if __name__ == "__main__":
    sys.exit(main())
