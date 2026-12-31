# ADR 0074 — Ikona oka za prikaz lozinke na LDAP prijavi

Datum: 2026-12-31. Odluka vlasnika.

Na prijavnoj stranici (`/sustav/prijava/ldap`, isti obrazac i na
`/tvrdnje/`) uz polje lozinke stoji gumb s ikonom oka (inline SVG,
bez emojija, bez vanjskih asseta). Klik prebacuje lozinku između
skrivene i vidljive; ikona ostaje ista, a `aria-label`/`title` i
`aria-pressed` mijenjaju se hr/en („Prikaži lozinku“ / „Sakrij
lozinku“, „Show password“ / „Hide password“).

Gumb je `type="button"` pa ne šalje obrazac. Autofocus na korisničko
ime, autocomplete i prijava kodom kao rezerva ostaju nepromijenjeni.
Lozinka se i dalje provjerava samo na poslužitelju ustanove (LDAPS,
ADR 0071) i nigdje se ne bilježi; prikaz je samo lokalna promjena
tipa polja u pregledniku.
