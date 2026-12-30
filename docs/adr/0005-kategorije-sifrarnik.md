# ADR 0005: Kategorije domena: šifrarnik u bazi

Status: prihvaćena (vlasnik, 2026-12-30)

## Kontekst

Kategorije su bile slobodan tekst u tvrdnjama/snapshotu.

## Odluka

domain_category šifrarnik (code, nazivi hr/en/uk, redoslijed, aktivna), crawling_domain.category_id FK, CRUD kroz API/sučelje.
