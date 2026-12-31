# ADR 0037: Tipizirani parametri pobiranja u upitima

Datum: 2026-12-31. Odluka vlasnika (prijava greške na nadzornoj ploči).

Ploča poslova javljala je "could not determine data type of parameter
$4" kad je pobiranje odabrano (isključeno pobiranje je None), odnosno
$2 kad pobiranja nema. Obrazac `(%s IS NULL OR c.id=%s)` s None
parametrom PostgreSQL ne može tipizirati.

Svi takvi parametri (ploča poslova, aplikacija, API upravljanja) pišu
se `(%s::int IS NULL OR ...)`. Usput vrsta Tehnologije na ploči dobiva
isti filtar odabranog/isključenog pobiranja kao ostale vrste.
