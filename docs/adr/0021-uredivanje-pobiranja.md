# ADR 0021: Uređivanje pobiranja samo kad je zaustavljeno ili u nacrtu

Datum: 2026-12-31. Odluka vlasnika.

Podaci pobiranja (naziv, opis, razine, vrste poslova i opsezi) mogu se
mijenjati samo kad je pobiranje pauzirano ili u nacrtu. Aktivno
pobiranje prvo se mora pauzirati; završeno se ne uređuje. Provjera je
u API-ju (`provjeri_uredanje`), ne samo u sučelju, pa vrijedi i za
izravne pozive. U sučelju je obrazac „Uredi pobiranje“ na ekranu
pobiranja, a poveznica na njega u akcijama panela.
