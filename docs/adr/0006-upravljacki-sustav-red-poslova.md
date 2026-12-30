# ADR 0006: Puni upravljački sustav; red poslova sa statusima

Status: prihvaćena (vlasnik, 2026-12-30)

## Kontekst

Vlasnik: sustav mora biti upravljački preko UI/UX sučelja, ne samo pregled (korak 6).

## Odluka

Valovi draft/active/paused/done, poslovi queued/running/paused/done/failed/cancelled/blocked_robots/skipped, FOR UPDATE SKIP LOCKED worker, pauza/otkazivanje djeluje na sljedećoj stranici, API api/upravljanje.py (CRUD/uvoz/search/filter/pagination), audit upravljanje_log.
