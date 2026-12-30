# ADR 0007: Ekran Poslužitelj: mjerenja u bazi

Status: prihvaćena (vlasnik, 2026-12-30)

## Kontekst

Vlasnik traži fizičko stanje ffosaija uživo s poviješću: disk, CPU/RAM, obje GPU L40, modeli Ollama/vLLM, AI zahtjevi, servisi/cron, uptime, mreža.

## Odluka

Tablica server_metric + scripts/mjerenje_servera.py (cron), API latest/list. Mjerenje tolerantno, bez tajni, Ollama/vLLM se samo čitaju.
