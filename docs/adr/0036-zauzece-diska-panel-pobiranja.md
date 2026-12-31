# ADR 0036: Zauzeće diska na panelu pobiranja

Datum: 2026-12-31. Odluka vlasnika.

U Podacima u bazi svaki panel pobiranja uz statistiku (domene,
poddomene, stranice, dokumenti, resursi, razine) pokazuje i koliko je
pobiranje zauzelo na disku, formatirano (B/kB/MB/GB), hr/en.

Zauzeće se računa u `api/podaci.py` (`list_crawlings`) iz veličina
zapisanih u bazi, bez pregledavanja datotečnog sustava pri svakom
učitavanju: zbroj različitih datoteka pobiranja — HTML stranica
(`page.html_bytes`), resursa i dokumenata
(`page_resource.file_size_bytes` gdje postoji `local_path`) i snimki
(`praprod_snimka.velicina`). Datoteke su content-addressed, pa se ista
putanja unutar jednog pobiranja broji jednom; datoteka dijeljena s
drugim pobiranjem broji se u svakom pobiranju koje je referencira, jer
bi njezino brisanje oslobodilo prostor tek kad nestane zadnja
referenca. Baza podataka sama nije uključena — prikaz je zauzeće
datoteka pobiranja na disku.
