# ADR 0107 — Tvrdnje se ne kreiraju tijekom pobiranja

Datum: 2027-01-01. Odluka vlasnika.

## Kontekst

Trenutni način kreiranja tvrdnji nije dobar: OCR/vision worker je
za svaki obrađeni dokument automatski stvarao tvrdnju stručnjaku
(zastavica --tvrdnje u systemd jedinicama). Sustav tvrdnji treba puno
pomnije osmisliti.

## Odluka

- Tijekom pobiranja ne kreiraju se nove tvrdnje. Funkcija
  kreiranja tvrdnje uklonjena je iz OCR workera, zastavica
  --tvrdnje ostaje prihvaćena radi kompatibilnosti, ali bez
  učinka, a systemd jedinice je više ne prosljeđuju.
- Postojeće tvrdnje i ocjene stručnjaka ostaju nedirnute.
- Brisanje datoteka nakon obrade (ADR 0043) više ne čeka fazu
  tvrdnji (claims_generated_at), inače završena pobiranja bez
  tvrdnji nikad ne bi bila spremna za brisanje.
- Ručni alati izvan pobiranja (generiranje paketa, migracija
  tvrdnji) nisu dio pobiranja i ovim se ne mijenjaju.

## Posljedice

Broj tvrdnji ne raste tijekom aktivnog pobiranja. Novi sustav
tvrdnji osmislit će se zasebno, prije ponovnog uključivanja.
