# ADR 0001: Shema baze: vlasnikov database.sql izvor istine

Status: prihvaćena (vlasnik, 2026-12-30)

## Kontekst

Baza je imala 16 vlasnikovih tablica bez page_digital_continuity_security i bez pgvector ekstenzije; rola praprod imala je samo SELECT.

## Odluka

database.sql ostaje izvor istine. Promjene idu idempotentnim migracijama u migracije/ (001 shema, 002 upravljanje/poslužitelj), primjena kao postgres uz prethodni pg_dump. Nove tablice: domain_category, document_text, text_chunk vector(1024) HNSW, expert/claim/claim_evidence/claim_answer, server_metric, upravljanje_log.
