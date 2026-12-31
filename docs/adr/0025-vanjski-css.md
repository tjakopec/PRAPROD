# ADR 0025: Stil sučelja u vanjskoj CSS datoteci

Datum: 2026-12-31. Odluka vlasnika.

Stil sučelja više nije inline `<style>` u HTML-u nego vanjska datoteka
`tvrdnje/static/praprod.css`, poslužena na `/static/praprod.css`.
Sadržaj je točno dosadašnji inline stil (glavni stil, EU vidljivost i
pravila javne stranice, istim redoslijedom), pa izgled ostaje
nepromijenjen.

Poveznica u `<head>` nosi hash sadržaja (`?v=<sha256 prvih 12>`), pa
promjena CSS-a automatski daje novi URL i odgovor smije imati dug
`Cache-Control: public, max-age=31536000, immutable`. Manji HTML,
preglednik CSS skida jednom i drži u cacheu, stil se uređuje kao
datoteka, ne kao Python konstanta.
