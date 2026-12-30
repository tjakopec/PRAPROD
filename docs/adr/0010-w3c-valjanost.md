# ADR 0010: W3C provjera valjanosti lokalnim validatorom

Status: prihvaćena (vlasnik, 2026-12-30)

## Kontekst

Shema je imala page_technical_metrics.w3c_* polja, ali bez validatora i
bez zapisa pojedinih grešaka; tablica je bila prazna.

## Odluka

Lokalni Nu Html Checker (vnu 26.12.22) na ffosaiju
(/opt/praprod/validator, OpenJDK 21), bez vanjskog W3C servisa. HTML iz
sirovog HTML-a na disku, CSS iz preuzetih .css resursa. Rezultat u
page_w3c_result, svaka greška u page_w3c_error (vrsta html/css, tip,
poruka, redak/stupac), sažetak i u page_technical_metrics. Ekran /w3c s
agregatima i filtrima po vrsti/tipu, API list_w3c_* i w3c_aggregates.
