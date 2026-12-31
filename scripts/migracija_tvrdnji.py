"""Migracija tvrdnji i odgovora u bazu (korak 7).

Postojecih 548 tvrdnji (tvrdnje/tvrdnje-sve.jsonl, paketi po strucnjaku)
ulazi u claim (legacy_id = stari id), dokaz u claim_evidence s FK na
page (preko praprod_snapshot.page_id) i crawling_domain domene, a
odgovori iz SQLite (tvrdnje/odgovori.db) u claim_answer. Idempotentno:
ponovno pokretanje ne stvara duplikate (legacy_id unique, dokaz se
ne umnozava, odgovor se azurira).

Primjer (ffosai):
  set -a; . /etc/praprod/praprod.env; set +a
  /opt/praprod/venv/bin/python scripts/migracija_tvrdnji.py
"""
import argparse
import json
import os
import sqlite3
import sys


def migriraj(conn, tvrdnje, odgovori):
    statistika = {"tvrdnji": 0, "novih": 0, "dokaza": 0, "odgovora": 0,
                  "po_strucnjaku": {}}
    with conn.cursor() as cur:
        for t in tvrdnje:
            slug = t.get("strucnjak") or "jakopec"
            cur.execute("SELECT id FROM expert WHERE slug = %s", (slug,))
            red = cur.fetchone()
            if not red:
                continue
            expert_id = red[0]
            cur.execute(
                "SELECT cd.crawling_id FROM crawling_domain cd "
                "JOIN domain_history dh ON dh.id = cd.domain_history_id "
                "JOIN domains d ON d.id = dh.domain_id "
                "WHERE d.domainname = %s ORDER BY cd.id DESC LIMIT 1",
                (t.get("domena"),))
            red = cur.fetchone()
            if not red:
                continue  # tvrdnja bez pobiranja se ne uvozi (ADR 0032)
            cur.execute(
                "INSERT INTO claim (legacy_id, expert_id, area, domain_name, "
                "url, claim_text, evidence_text, source, status, crawling_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'pending',%s) "
                "ON CONFLICT (legacy_id) DO UPDATE SET "
                "expert_id = EXCLUDED.expert_id, area = EXCLUDED.area, "
                "domain_name = EXCLUDED.domain_name, url = EXCLUDED.url, "
                "claim_text = EXCLUDED.claim_text, "
                "evidence_text = EXCLUDED.evidence_text, "
                "source = EXCLUDED.source, crawling_id = EXCLUDED.crawling_id RETURNING id, (xmax = 0)",
                (t["id"], expert_id, t.get("podrucje"), t.get("domena"),
                 t.get("url"), t.get("tvrdnja"), t.get("dokaz"),
                 t.get("izvor_tip"), red[0]))
            claim_id, je_nova = cur.fetchone()
            statistika["tvrdnji"] += 1
            statistika["novih"] += 1 if je_nova else 0
            statistika["po_strucnjaku"][slug] = \
                statistika["po_strucnjaku"].get(slug, 0) + 1
            # Dokaz s FK: page preko snapshota, posao preko domene
            page_id = None
            if t.get("snapshot_id"):
                cur.execute("SELECT page_id FROM praprod_snapshot "
                            "WHERE id = %s", (t["snapshot_id"],))
                red = cur.fetchone()
                page_id = red[0] if red else None
            cd_id = None
            cur.execute(
                "SELECT cd.id FROM crawling_domain cd "
                "JOIN domain_history dh ON dh.id = cd.domain_history_id "
                "JOIN domains d ON d.id = dh.domain_id "
                "WHERE d.domainname = %s ORDER BY cd.id DESC LIMIT 1",
                (t.get("domena"),))
            red = cur.fetchone()
            cd_id = red[0] if red else None
            cur.execute("SELECT count(*) FROM claim_evidence "
                        "WHERE claim_id = %s", (claim_id,))
            if cur.fetchone()[0] == 0:
                cur.execute(
                    "INSERT INTO claim_evidence (claim_id, page_id, "
                    "crawling_domain_id, evidence_text) VALUES (%s,%s,%s,%s)",
                    (claim_id, page_id, cd_id, t.get("dokaz")))
                statistika["dokaza"] += 1
        for tvrdnja_id, slug, odluka, ispravak in odgovori:
            cur.execute(
                "INSERT INTO claim_answer (claim_id, expert_id, decision, "
                "correction_text) SELECT cl.id, e.id, %s, %s FROM claim cl, "
                "expert e WHERE cl.legacy_id = %s AND e.slug = %s "
                "ON CONFLICT (claim_id, expert_id) DO UPDATE SET "
                "decision = EXCLUDED.decision, "
                "correction_text = EXCLUDED.correction_text, "
                "updated_at = CURRENT_TIMESTAMP",
                (odluka, ispravak, tvrdnja_id, slug))
            statistika["odgovora"] += cur.rowcount
        # Dokaz bez page FK: povezi na pocetnu stranicu domene (puls/val)
        cur.execute(
            "UPDATE claim_evidence ev SET page_id = p.id FROM claim cl, "
            "page p JOIN crawling_domain cd ON cd.id = p.crawling_domain_id "
            "JOIN domain_history dh ON dh.id = cd.domain_history_id "
            "JOIN domains d ON d.id = dh.domain_id "
            "WHERE ev.claim_id = cl.id AND ev.page_id IS NULL "
            "AND d.domainname = cl.domain_name AND p.level = 1")
        cur.execute(
            "UPDATE claim SET status = 'answered' WHERE id IN "
            "(SELECT claim_id FROM claim_answer)")
        # Faza tvrdnji pobiranja (ADR 0043).
        cur.execute(
            "UPDATE crawling SET claims_generated_at = CURRENT_TIMESTAMP "
            "WHERE id IN (SELECT DISTINCT crawling_id FROM claim)")
    conn.commit()
    return statistika


def main(argv=None):
    p = argparse.ArgumentParser(description="Migracija tvrdnji u bazu")
    p.add_argument("--jsonl", default="tvrdnje/tvrdnje-sve.jsonl")
    p.add_argument("--odgovori", default="tvrdnje/odgovori.db")
    args = p.parse_args(argv)
    with open(args.jsonl, encoding="utf-8") as f:
        tvrdnje = [json.loads(r) for r in f if r.strip()]
    odgovori = []
    if os.path.exists(args.odgovori):
        c = sqlite3.connect(args.odgovori)
        try:
            odgovori = c.execute(
                "SELECT tvrdnja_id, strucnjak, odluka, ispravak "
                "FROM odgovori").fetchall()
        except sqlite3.Error:
            odgovori = []
    import psycopg
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        statistika = migriraj(conn, tvrdnje, odgovori)
    print(json.dumps(statistika, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
