"""Embedding text_chunk redova modelom bge-m3 (korak 4, ADR 0051).

Chunkovi nastaju tijekom pobiranja (stranice i dokumenti); ovaj posao
puni embedding vector(1024) i biljezi embedding_model. Idempotentno:
obradjuju se samo redovi bez embeddinga, pa se moze pokretati vise
puta i nastaviti nakon prekida.

Ubrzanje (ADR 0051, izmjereno 2026-12-31 na ffosaiju): stari put
Ollama /api/embed batch 32 davao je ~2.500 chunkova/min, a veci batch
i paralelni zahtjevi na istu Ollamu nisu pomagali (jedan runner).
Zato:
- zadani backend je sentence-transformers (BAAI/bge-m3, FP16) izravno
  na jednoj L40 u zasebnom venvu (/opt/praprod/venv-embedding),
  batch 8 sortiran po duljini
  (izmjereno najbrze: batch 8 ~14.300/min po GPU, 256 ~5.700/min);
  dva workera, po jedan na svakoj L40, zajedno ~28.900/min;
- kandidati su pravi red poslova embedding_job (ADR 0093), FIFO po
  pobiranju pa chunku, preuzimanje FOR UPDATE SKIP LOCKED;
- deduplikacija po hashu teksta radi se samo za preuzetu stranicu:
  isti chunk embedda se jednom, a vec izracunati vektor istog teksta
  trazi se hash indeksom, bez prolaza kroz cijelu tablicu chunkova;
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


def _hash(tekst):
    return hashlib.sha256(tekst.encode()).digest()


def _oporavi_zaglavljene(conn):
    """Running bez heartbeat-a 20 min vraca u red (ADR 0093)."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE embedding_job SET "
            "status = CASE WHEN attempts >= 3 THEN 'failed' "
            "ELSE 'queued' END, "
            "next_attempt_at = now(), heartbeat_at = NULL, "
            "last_error = 'worker bez heartbeat-a 20 minuta', "
            "updated_at = now() "
            "WHERE status = 'running' AND heartbeat_at < "
            "now() - interval '20 minutes'")
        oporavljeno = cur.rowcount
    conn.commit()
    return oporavljeno


def _preuzmi(conn, val_id, limit):
    """Preuzima stranicu poslova FIFO; pauza/nacrt se ne diraju."""
    with conn.cursor() as cur:
        cur.execute(
            "WITH kandidati AS ("
            "SELECT j.id, j.crawling_id, j.text_chunk_id "
            "FROM embedding_job j "
            "JOIN crawling c ON c.id = j.crawling_id "
            "JOIN text_chunk tc ON tc.id = j.text_chunk_id "
            "WHERE j.status = 'queued' AND j.next_attempt_at <= now() "
            "AND tc.embedding IS NULL AND c.job_embedding "
            "AND c.status NOT IN ('paused','draft') "
            "AND (%s::int IS NULL OR j.crawling_id = %s) "
            "ORDER BY j.crawling_id, j.text_chunk_id LIMIT %s "
            "FOR UPDATE OF j SKIP LOCKED) "
            "UPDATE embedding_job j SET status = 'running', "
            "attempts = j.attempts + 1, heartbeat_at = now(), "
            "updated_at = now() FROM kandidati k "
            "JOIN text_chunk tc ON tc.id = k.text_chunk_id "
            "WHERE j.id = k.id "
            "RETURNING j.id, j.crawling_id, j.text_chunk_id, "
            "j.attempts, tc.chunk_text",
            (val_id, val_id, limit))
        redovi = cur.fetchall()
    conn.commit()
    return sorted(redovi, key=lambda r: (r[1], r[2]))


def _postojece_vektore(conn, hashevi):
    """Vektori istih tekstova iz baze, samo za hashove stranice."""
    if not hashevi:
        return {}
    with conn.cursor() as cur:
        cur.execute(
            "SELECT DISTINCT ON (sha256(convert_to(chunk_text, 'UTF8'))) "
            "sha256(convert_to(chunk_text, 'UTF8')), embedding, "
            "embedding_model FROM text_chunk "
            "WHERE embedding IS NOT NULL "
            "AND sha256(convert_to(chunk_text, 'UTF8')) = ANY(%s) "
            "ORDER BY sha256(convert_to(chunk_text, 'UTF8')), id",
            (list(hashevi),))
        return {bytes(h): (vektor, model)
                for h, vektor, model in cur.fetchall()}


def _zavrsi(conn, upis, job_ids):
    """Upisuje vektore i uklanja poslove iste stranice."""
    with conn.cursor() as cur:
        if upis:
            cur.executemany(
                "UPDATE text_chunk SET embedding = %s::vector, "
                "embedding_model = %s WHERE id = %s", upis)
        if job_ids:
            cur.execute("DELETE FROM embedding_job WHERE id = ANY(%s)",
                        (list(job_ids),))
    conn.commit()


def _odgodi(conn, job_ids, greska, sekundi=60, broji_pokusaj=False):
    """Prolazna greška backenda: posao se vraća, ne visi running."""
    if not job_ids:
        return
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE embedding_job SET "
            "status = CASE WHEN %s AND attempts >= 3 THEN 'failed' "
            "ELSE 'queued' END, "
            "attempts = CASE WHEN %s THEN attempts "
            "ELSE greatest(attempts - 1, 0) END, "
            "next_attempt_at = now() + CASE "
            "WHEN %s AND attempts >= 3 THEN interval '0 seconds' "
            "WHEN %s AND attempts = 2 THEN interval '6 hours' "
            "WHEN %s THEN interval '1 hour' "
            "ELSE (%s * interval '1 second') END, "
            "heartbeat_at = NULL, last_error = left(%s, 500), "
            "updated_at = now() WHERE id = ANY(%s)",
            (broji_pokusaj, broji_pokusaj, broji_pokusaj,
             broji_pokusaj, broji_pokusaj, sekundi, str(greska),
             list(job_ids)))
    conn.commit()


def _embedaj(tekstovi, batch, workera, embed):
    """Embedda jedinstvene tekstove; vraca listu vektora istim redom."""
    # Sortiranje po duljini smanjuje padding (ADR 0051).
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
    """Puni embedding chunkovima iz reda; vraca statistiku."""
    statistika = {"kandidata": 0, "upisano": 0, "kopirano": 0,
                  "jedinstvenih": 0, "greske": 0}
    _oporavi_zaglavljene(conn)
    preostalo = limit
    while True:
        velicina = stranica if not limit else min(stranica, preostalo)
        if velicina <= 0:
            break
        redovi = _preuzmi(conn, val_id, velicina)
        if not redovi:
            break
        statistika["kandidata"] += len(redovi)
        job_ids = [r[0] for r in redovi]
        hashevi = [_hash(r[4]) for r in redovi]
        try:
            postojeci = _postojece_vektore(conn, set(hashevi))
        except Exception as e:
            conn.rollback()
            _odgodi(conn, job_ids, e)
            statistika["greske"] += len(redovi)
            print(f"[-] deduplikacija stranice: {e}", flush=True)
            break

        upis, gotovi_jobovi, kopirano = [], [], 0
        jedinstveni, cekaju = {}, []
        for red, kljuc in zip(redovi, hashevi):
            if kljuc in postojeci:
                vektor, model = postojeci[kljuc]
                upis.append((vektor, model, red[2]))
                gotovi_jobovi.append(red[0])
                kopirano += 1
            else:
                jedinstveni.setdefault(kljuc, red[4])
                cekaju.append((red, kljuc))
        tekstovi = list(jedinstveni.values())
        statistika["jedinstvenih"] += len(tekstovi)
        vektori = []
        if tekstovi:
            try:
                vektori = _embedaj(tekstovi, batch, workera, embed)
            except Exception as e:
                # Vec kopirani vektori se ipak upisuju; ostatak se
                # vraca u red s kratkom odgodom i pokusaj se ne broji
                # jer je uzrok backend/infrastruktura, ne chunk.
                _zavrsi(conn, upis, gotovi_jobovi)
                statistika["kopirano"] += kopirano
                statistika["upisano"] += len(upis)
                _odgodi(conn, [r[0] for r, _ in cekaju], e)
                statistika["greske"] += len(cekaju)
                print(f"[-] embedding stranice: {e}", flush=True)
                break
        po_kljucu = dict(zip(jedinstveni.keys(), vektori))
        neispravni = []
        for red, kljuc in cekaju:
            vektor = po_kljucu.get(kljuc)
            if not vektor or len(vektor) != 1024:
                neispravni.append(red[0])
                statistika["greske"] += 1
                continue
            upis.append((vektor_literal(vektor), MODEL, red[2]))
            gotovi_jobovi.append(red[0])
        _zavrsi(conn, upis, gotovi_jobovi)
        if neispravni:
            # Neispravan vektor je greska sadrzaja/modela za taj chunk:
            # odgoda raste s pokusajima, nakon treceg je zavrsna.
            _odgodi(conn, neispravni, "neispravan vektor embeddinga",
                    sekundi=3600, broji_pokusaj=True)
        statistika["kopirano"] += kopirano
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
    """Trajni worker: rad nastavlja brzo, prazan red ceka poll."""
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
            # Novi chunkovi nastaju stalno tijekom pobiranja/OCR-a.
            # Prije se i nakon obradjenih 42 chunka spavalo punih
            # 30 s pa je red izgledao kao da visi. Kratka pauza skuplja
            # sljedeci mali batch; puni poll vrijedi samo kad nema posla.
            spavaj(min(2, poll_s) if obradjeno else poll_s)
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
