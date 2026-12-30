# ADR 0003: Sirovi HTML i datoteke uvijek na disk

Status: prihvaćena (vlasnik, 2026-12-30)

## Kontekst

textcontent nije HTML; bez sirovog sadržaja nema ponovne analize ni dokaza.

## Odluka

Sirovi HTML i sve datoteke uvijek na disk, content-addressed po SHA-256 (/opt/praprod/podaci/html|resursi). Isti sadržaj fizički jednom; deduplikacija resursa unutar vala, red po pojavljivanju.
