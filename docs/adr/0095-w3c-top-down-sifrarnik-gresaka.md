# ADR 0095 — W3C provjera: top-down domene i šifrarnik vrsta grešaka

Datum: 2026-12-31. Odluka vlasnika (Tomislav Jakopec).

## Odluka

Stranica **W3C provjera valjanosti stranica** prerađena je top-down.
Gornja statistika (agregati odabranog pobiranja) ostaje. Donji popis
svake pojedine greške uklonjen je jer nije koristan; umjesto njega
prikazuju se **domene/poddomene od najmanje ukupnih grešaka prema
najviše** (ukupne greške, ne po stranici), samo za odabrano
pobiranje. Klik na domenu otvara (hide/show panel) popis njezinih
grešaka **grupiranih po vrsti s brojem**.

Dogovoreno s vlasnikom:

- **Šifrarnik vrsta grešaka** (`w3c_error_type`, migracija 028):
  svaka greška validatora vodi se u šifrarniku. Poruka se
  normalizira u predložak (navedeni dijelovi, brojevi i kodne točke
  zamjenjuju se oznakom …), pa se tisuće konkretnih poruka svodi na
  nekoliko stotina vrsta. `page_w3c_error.error_type_id` veže grešku
  na vrstu.
- **Opis i rješenje hr/en**: svaka vrsta ima naziv, opis **kada se
  greška događa** i **najčešće rješenje**, na hrvatskom i engleskom.
  Time se potiče **edukativna komponenta projekta**. Za najčešće
  vrste opisi su pisani ručno (`api/w3c_greske.py`); nova vrsta na
  koju sustav naiđe upisuje se automatski s općenitim opisom i
  statusom „čeka opis“, a opis se dopuni u Šifrarnicima (uređivanje
  uz bilježenje u `upravljanje_log`).
- **Zasad unutar sustava**, s nazivima domena. Kasnije vjerojatno
  javno, ali **bez prikaza naziva domene** (javni dio i dalje samo
  agregati).
- Postojeće greške popunjene su u šifrarnik skriptom
  `scripts/w3c_greske_sifrarnik.py` (idempotentno); W3C worker
  (`scripts/w3c_validacija.py`) svaku novu grešku odmah veže na
  vrstu.
- Popis domena ima pretraživanje hosta, filtre vrsta (html/css) i
  tip (error/warning/info) te straničenje po 10. Spojeni aliasi ne
  navode se.
