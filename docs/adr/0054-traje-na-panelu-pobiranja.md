# ADR 0054: Koliko pobiranje u tijeku do sada radi

Datum: 2026-12-31. Odluka vlasnika: „Na panelu pobiranja ako je u
tijeku umjesto: u tijeku stavi koliko dugo do sada radi.“

## Odluka

Panel aktivnog pobiranja bez kraja umjesto „Kraj: u tijeku“
prikazuje „Traje: …“ hr/en („Running for“), koliko je prošlo od
početka do trenutka prikaza, u istom formatu kao ukupno trajanje
(ADR 0053): `2d 12:45`, kraće od dana samo sati i minute (`0:37`).
Vremena u bazi su UTC pa se i trenutak prikaza uzima u UTC-u.
Završeno pobiranje i dalje prikazuje kraj i ukupno trajanje;
pauzirano i nacrt bez kraja i dalje prikazuju „Kraj: u tijeku“
jer ne rade. Neispravan ili budući početak vraća se na „u tijeku“.
