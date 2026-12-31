# ADR 0022: Pauza pobiranja vrijedi za sve vrste poslova

Datum: 2026-12-31. Odluka vlasnika.

Pauzirano pobiranje i pobiranje u nacrtu ne obrađuje se ni u jednoj
vrsti posla: pobiranju domena, embeddingu chunkova, OCR/visionu
dokumenata, snimkama ni Lighthouse/WCAG-u. Ploča poslova takva
pobiranja ne broji u red čekanja. Završeno pobiranje smije dovršiti
preostale poslove obrade. Trenutni posao koji je već u tijeku završava
tekuću stranicu/dokument/batch, novi se ne uzima dok se pobiranje ne
nastavi.
