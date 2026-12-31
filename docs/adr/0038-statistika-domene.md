# ADR 0038: Statistika domene iz crawling_domain

Datum: 2026-12-31. Odluka vlasnika.

Detalji domene na pobiranju na vrhu imaju show/hide panel
„Statistika domene" (zatvoren na početku) sa svim podacima tablice
`crawling_domain`, grupirano: posao pobiranja, HTTP telemetrija,
WHOIS i DNS. Hr/en.

Ta polja dosad je punila samo stara ručna skripta koju nitko nije
pokretao. Sada ih puni trajni worker `praprod-statistika-domene`
(`scripts/statistika_domene.py`, samo standardna biblioteka: urllib,
socket DNS upiti, WHOIS port 43) za domene završenih poslova
pobiranja. Pauzirano i nacrt pobiranje se ne obrađuje, završeno
smije dovršiti (ADR 0022). Oznaka `domain_stats_checked_at`
(migracija 013) sprječava vrtenje; noviji `enddate` domene traži
novu provjeru, pa se postojeća pobiranja obrađuju retroaktivno.
Worker ne dira status, početak ni kraj posla pobiranja.
