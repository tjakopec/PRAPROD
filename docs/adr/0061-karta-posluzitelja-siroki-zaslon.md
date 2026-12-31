# ADR 0061 — Karta poslužitelja u novom programu na širokom zaslonu

Datum: 2026-12-31. Odluka vlasnika: karta poslužitelja po pobiranju
otvara se u novom programu na širokom zaslonu i karta se mora vidjeti;
u uskom show/hide panelu (ADR 0060) nije se vidjela/prepoznavala.

- Panel pobiranja ima poveznicu „Karta poslužitelja — otvori na
  širokom zaslonu“ koja u novoj kartici otvara
  `/podaci/pobiranje/{id}/karta`.
- Novi program prikazuje kartu preko cijele širine sadržaja: more,
  pojednostavljeni obrisi kopna (Europa) i istaknuta Hrvatska,
  mreža lon/lat, točke s oznakama gradova i brojem poslužitelja,
  legenda i popis lokacija. Bez vanjskih pločica (lokalni sadržaj,
  CSP); obrisi su približni, za prepoznavanje, ne za mjerenje.
- Ako je ijedna lokacija u Hrvatskoj/blizu, okvir obuhvaća cijelu
  Hrvatsku. Boja i veličina točke i dalje prema broju poslužitelja
  (ADR 0060), lokacije iz `ip_geolocation` (ADR 0059). Oznake hr/en.
- Bez geolokacija zaslon pokazuje poruku da ih još nema.
