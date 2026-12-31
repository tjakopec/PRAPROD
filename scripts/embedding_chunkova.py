"""Embedding text_chunk redova modelom bge-m3 (korak 4).

Chunkovi nastaju tijekom pobiranja (stranice i dokumenti); ovaj posao
puni embedding vector(1024) preko lokalne Ollame (bge-m3, batch
/api/embed) i biljezi embedding_model. Idempotentno: obradjuju se samo
redovi bez embeddinga, pa se moze pokretati vise puta i nastaviti
nakon prekida. Ollama se samo cita (ne mijenja se konfiguracija).

Primjer (ffosai):
  set -a; . /etc/praprod/praprod.env; set +a
  /opt/praprod/venv/bin/python scripts/embedding_chunkova.py --val-id 4
  /opt/praprod/venv/bin/python scripts/embedding_chunkova.py --limit 100
"""
import argparse
import json
import os
import sys
import urllib.request

MODEL = os.environ.get("PRAPROD_EMBEDDING_MODEL", "bge-m3")
OLLAMA = os.environ.get("PRAPROD_OLLAMA_URL", "http://localhost:11434")


def embed_batch(tekstovi, model=MODEL, ollama=OLLAMA, timeout=300):
    """Batch embedding preko Ollama /api/embed; vraca listu vektora."""
    req = urllib.request.Request(
        ollama + "/api/embed",
        data=json.dumps({"model": model, "input": tekstovi}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["embeddings"]


def vektor_literal(vektor):
    return "[" + ",".join(repr(float(x)) for x in vektor) + "]"


def obradjuj(conn, val_id=None, limit=0, batch=32, embed=embed_batch):
    """Puni embedding chunkovima bez njega; vraca statistiku."""
    # Samo chunkovi pobiranja s uključenim embeddingom (ADR 0019);
    # aktivno i završeno (dovršava obradu, ADR 0022), pauzirano/nacrt ne.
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
    sql = ("SELECT tc.id, tc.chunk_text FROM text_chunk tc "
           "LEFT JOIN page p ON p.id = tc.page_id "
           "LEFT JOIN document_text dt ON dt.id = tc.document_text_id "
           "LEFT JOIN page_resource pr ON pr.id = dt.page_resource_id "
           f"WHERE {uvjet} ORDER BY tc.id")
    if limit:
        sql += f" LIMIT {int(limit)}"
    with conn.cursor() as cur:
        cur.execute(sql, parametri)
        redovi = cur.fetchall()
    statistika = {"kandidata": len(redovi), "upisano": 0, "greske": 0}
    for i in range(0, len(redovi), batch):
        dio = redovi[i:i + batch]
        try:
            vektori = embed([r[1][:4000] for r in dio])
        except Exception as e:
            statistika["greske"] += len(dio)
            print(f"[-] batch {i}: {e}", flush=True)
            continue
        with conn.cursor() as cur:
            for (chunk_id, _tekst), vektor in zip(dio, vektori):
                if len(vektor) != 1024:
                    statistika["greske"] += 1
                    continue
                cur.execute(
                    "UPDATE text_chunk SET embedding = %s::vector, "
                    "embedding_model = %s WHERE id = %s",
                    (vektor_literal(vektor), MODEL, chunk_id))
                statistika["upisano"] += 1
        conn.commit()
        print(f"    embedding {statistika['upisano']}/{len(redovi)}",
              flush=True)
    return statistika


def main(argv=None):
    p = argparse.ArgumentParser(description="Embedding text_chunk (bge-m3)")
    p.add_argument("--val-id", type=int, default=None)
    p.add_argument("--limit", type=int, default=0, help="0 = svi")
    p.add_argument("--batch", type=int, default=32)
    args = p.parse_args(argv)
    import psycopg
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        statistika = obradjuj(conn, args.val_id, args.limit, args.batch)
    print(json.dumps(statistika, ensure_ascii=False))
    return 0 if not statistika["greske"] else 1


if __name__ == "__main__":
    sys.exit(main())
