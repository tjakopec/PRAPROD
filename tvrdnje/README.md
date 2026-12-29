# Potvrda tvrdnji

Jednostavna aplikacija za stručnjake: jedna tvrdnja, dokaz, veliki gumbi
Točno / Netočno / Ispravi, napredak. Samo Python standardna biblioteka.

Pokretanje: `TVRDNJE_KOD=<kod> python3 tvrdnje/app.py` (port 3100).
Tvrdnje se čitaju iz `tvrdnje/tvrdnje-pilot.jsonl`, odgovori u SQLite
`tvrdnje/odgovori.db`, izvoz JSONL na `/izvoz`.

Prijava je privremeno kodom. Za AAI@EduHr treba registrirati pružatelja
usluge (SP) kod Srca (SAML/OIDC, metadata, atributi ime i e-pošta) pa
provjeru koda zamijeniti federiranom prijavom.
