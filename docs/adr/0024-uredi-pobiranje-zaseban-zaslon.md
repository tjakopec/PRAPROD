# ADR 0024: Uredi pobiranje na zasebnom zaslonu

Datum: 2026-12-31. Odluka vlasnika.

Detalji jednog pobiranja (Podaci u bazi) nemaju dio „Uredi
pobiranje“. Uređivanje je na zasebnom zaslonu
`/podaci/pobiranje/{id}/uredi` s mogućnošću odustanka, a dolazi se
opcijom „Uredi pobiranje“ u akcijama kad je pobiranje u nacrtu ili
pauzirano (ADR 0021). Aktivno ili završeno pobiranje na tom zaslonu
vidi napomenu da se podaci mogu mijenjati samo kad je pobiranje
pauzirano ili u nacrtu.
