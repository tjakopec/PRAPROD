# ADR 0080 — Uloge operatera i program „Operateri“

Datum: 2026-12-31. Status: prihvaćeno (odluka vlasnika).

## Kontekst

Sustav je imao samo dvije razine: voditelj (admin) i stručnjaci.
Suradnici projekta nisu svi predmetni stručnjaci: tu su i asistenti
i administrativno osoblje, a voditelj mora moći upravljati svim
operaterima i njihovim ovlastima na jednom mjestu.

## Odluka

Četiri uloge (šifrarnik `operator_role` s popisom ovlasti, migracija
023; operater je tablica `expert` proširena ulogom, titulom, e-poštom
i LDAP korisničkim imenom):

- **Voditelj projekta** (Tomislav Jakopec): sve ovlasti — upravljanje
  operaterima i ulogama, pobiranja, brisanje, šifrarnici, poslužitelj.
- **Predmetni stručnjak**: tvrdnje svog područja, pregled podataka,
  RAG pretraga, izvoz.
- **Asistent**: pregled, tvrdnje po dodjeli, priprema pobiranja
  (nacrt: novo/uredi/uvoz/vrste poslova) bez pokretanja i brisanja.
- **Administrativno osoblje**: pregled, statistika i izvještaji,
  izvoz, javni dio; bez tehničkih postavki.

Program **Operateri** (samo voditelj) uređuje uloge (naziv hr/en,
opis hr/en, ovlasti, redoslijed, aktivna) i operatere (slug, ime,
titula, područje, e-pošta, LDAP korisničko ime, uloga, aktivan) uz
pretraživanje, filtar uloge i straničenje po 10. Promjene se bilježe
u `upravljanje_log`. Zaštite: voditelj ne može sam sebe degradirati
ni deaktivirati, sustav ne smije ostati bez aktivnog voditelja,
neaktivan operater ne može se prijaviti. Hr/en.

## Posljedice

- Ovlasti se provjeravaju u `tvrdnje/uloge.py` (baza, predmemorija
  30 s, pričuva zadane uloge); `je_admin` znači uloga voditelj.
- Navigacija i ekrani prate ovlasti: RAG vide stručnjaci i voditelj,
  ostali upravljački ekrani i Operateri samo voditelj; POST akcije
  pripreme pobiranja smije i asistent.
- Asistentica Nikolina Begović i administrativna podrška Bruno Eržić
  postaju operateri sustava (LDAP prijava po punom imenu).
- `expert.is_admin` ostaje usklađen s ulogom voditelja za stari kod.
