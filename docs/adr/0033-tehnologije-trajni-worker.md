# ADR 0033: Tehnologije kao vrsta posla s trajnim workerom

Datum: 2026-12-31. Odluka vlasnika.

Identifikacija tehnologija više nije ručna skripta koju nitko ne
pokreće. „Tehnologije“ je vrsta posla pobiranja (`job_technologies`),
zadano uključena jer je analiza lokalna i jeftina (pobrani HTML
naslovnice, URL-ovi resursa, zaglavlja, meta generator). Trajni worker
`praprod-tehnologije` obrađuje završene domene pobiranja s uključenom
vrstom; pauzirano i nacrt se ne obrađuju, završeno smije dovršiti
(ADR 0022). Oznaka `technologies_checked_at` na domeni bilježi provjeru
i kad nema nalaza; ponovno pobiranje domene traži novu analizu, a
zastarjeli nalazi brišu se. U detaljima stranice broj resursa vodi na
popis resursa (nazivi iz `page_resource.resource_url`).
