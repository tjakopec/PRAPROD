# ADR 0018: Brisanje pobiranja iz web sučelja

Datum: 2026-12-31. Odluka vlasnika: tijekom testiranja treba moći
obrisati sve podatke pojedinog pobiranja u bazi i na disku.

- Brisati se smije samo zaustavljeno (draft/paused) ili završeno
  (done) pobiranje; aktivno se ne može brisati.
- Potvrda je upis točnog naziva pobiranja u obrascu u Podacima u bazi.
- Brišu se poslovi, stranice, resursi, tekstovi dokumenata, chunkovi,
  W3C/Lighthouse/snimke/tehnologije/postkvantni podaci i tvrdnje čiji
  su svi dokazi iz tog pobiranja. Registar domena (domains) ostaje.
- Datoteke su content-addressed i mogu biti dijeljene; s diska se
  uklanjaju samo datoteke bez preostale reference, i to samo ispod
  /opt/praprod/podaci/.
- Brisanje se bilježi u upravljanje_log s brojkama obrisanog.
