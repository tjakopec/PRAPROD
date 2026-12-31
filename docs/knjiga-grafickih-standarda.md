# Knjiga grafičkih standarda PRAPROD

Kanonski dokument za izgled informacijskog sustava, javnog dashboarda,
prijave, izvoza i izvještaja. Svi ekrani rade se prema ovoj knjizi;
odstupanje se bilježi kao ADR u `docs/adr/`. Implementacija boja i
logotipova: `tvrdnje/branding.py`. Jezik sučelja: `tvrdnje/i18n.py`
(hr/en, prekidač jezika, EU logotip prema jeziku).

## 1. Logotip PRAPROD.HR

Službeni logotip: „praPROD.HR — Praćenje i analiza promjena na .hr
domeni“, crveno-sivi. Poslužuje se na `/static/praprod_logo.png`,
favicon (izveden iz slova „p“) na `/favicon.png`.

- Mjesta: lijevi izbornik (zaglavlje na užim ekranima), prijava, javni
  dashboard. Uvijek na bijeloj podlozi (logotip ima bijelu pozadinu),
  u zaobljenom okviru, bez rastezanja (omjer stranica se čuva).
- Širina: izbornik do 230 px, prijava i javni dashboard do 320 px.
- Zaštitni prostor: najmanje 0,5 rem oko logotipa; ništa se ne lijepi uz njega.
- Ne mijenjati boje, ne dodavati sjene/efekte, ne rezati podnaslov.

## 2. Paleta

Boje iz logotipa, EU plava samo za EU amblem i povezane oznake
financiranja (ne kao opća boja sučelja).

| Uloga | Boja | Uporaba |
|---|---|---|
| Primarna crvena | `#cc2229` | aktivna navigacija, poveznice, naglasci, napredak |
| Tamna siva | `#3c3f41` | lijevi izbornik, zaglavlja tablica, naslovi |
| Tamnija siva | `#26282a` | tekst, gradijent izbornika |
| Siva | `#929496` | sekundarni elementi, okviri |
| Svijetla siva | `#f4f4f5` | pozadina stranice |
| Bijela | `#ffffff` | paneli, kartice, podloga logotipova |
| EU plava | `#003399` | samo EU amblem/oznake financiranja |
| EU žuta | `#ffcc00` | samo zvjezdice EU amblema |
| Uspjeh | `#1a7f37` | točno/gotovo (semantički, ne brend) |
| Greška | `#c1271b` | netočno/palo (semantički) |
| Upozorenje | `#e8890c` | ispravak/pauza (semantički) |

Kontrast: tekst na bijelom najmanje 4,5:1; bijeli tekst na tamnoj sivoj
i na crvenoj za velike/gumbe. Fokus vidljiv: obris 3 px crvena.

## 3. Tipografija

- Sustavni font: `system-ui, -apple-system, "Segoe UI", sans-serif`.
  Bez vanjskih fontova (brzina, privatnost, arhiva).
- Osnovna veličina 18 px, visina retka 1,5 (starije oči stručnjaka).
- Naslovi: h1 2 rem, h2 1,4 rem, podebljano; brojke u statistikama
  2,6 rem podebljano. Tablične brojke desno poravnate.
- Hrvatski navodnici i dijakritika uvijek; engleski prijevod ravnopravan.

## 4. Komponente

- **Okvir**: lijevi izbornik 250 px (tamna siva, logotip na bijelom,
  navigacija s aktivnim stanjem crveno, brojači u pilulama), glavni
  dio s ljepljivim zaglavljem (pretraga, napredak, prekidač HR | EN,
  korisnik, odjava), podnožje s EU vidljivošću.
- **Paneli/kartice**: bijeli, radijus 18 px, lagana sjena, padding 1,6 rem.
- **Gumbi**: radijus 14 px, podebljani, font 1,15 rem, visina najmanje
  3,5 rem, odvojeni; primarni (submit) crven/bijeli tekst, sekundarni
  svijetlosiv s crvenim hoverom, opasni (brisanje) bijeli s crvenim
  okvirom, semantički prema značenju odluke (ADR 0023).
- **Tablice**: zaglavlje tamna siva/bijeli tekst, redovi odvojeni
  svijetlosivom crtom, statusi kao pilule u semantičkim bojama.
- **Obrasci**: unosna polja velika (font 1,15 rem, visina najmanje
  3,4 rem), 2 px okvir siva, radijus 14 px, fokus crveni okvir sa
  svijetlocrvenom sjenom, oznaka iznad polja; checkbox 1,5 rem crven;
  select s više od 7 stavki postaje autocomplete; klik na tekst datuma
  otvara kalendar; search/filter/pagination na svakom popisu.
- **Statusi**: queued siva, running crvena (napredak), paused
  upozorenje, done uspjeh, failed greška, cancelled tamna siva.
  Oznake uvijek na jeziku sučelja (`status_oznaka`).
- **Grafovi**: crvena i sive nijanse; EU plava samo za EU podatke;
  svaki graf ima tablični ekvivalent (pristupačnost).
- **Spinner**: za duge radnje (npr. brisanje pobiranja, ADR 0035)
  kružni indikator, svijetlosivi prsten s crvenim lukom `#cc2229`,
  vrtnja 1 s, uz tekst što se događa; gumb radnje onemogućen dok
  traje. `prefers-reduced-motion` usporava vrtnju.

## 5. EU vidljivost (obavezno)

Pravila NPOO/NextGenerationEU (Naputak 2025-12-08, 1-VIDLJIVOST):

- Amblem „Financira Europska unija – NextGenerationEU“ (hr) /
  „Funded by the European Union – NextGenerationEU“ (en), POS RGB
  varijanta prema jeziku sučelja, na `/static/eu-financira-hr.png` i
  `/static/eu-funded-en.png`.
- Barem jednako istaknut i vidljiv kao PRAPROD logotip: zaseban bijeli
  blok, zaštitni prostor 1 rem, širina 230–320 px, bez dodavanja
  oznaka/brendova/teksta na amblem.
- Ispod obavezan tekst financiranja i odricanja (hr/en, točan tekst u
  `tvrdnje/branding.py: EU_TEKST`).
- Mjesta: prijava, podnožje svakog ekrana sustava, javni dashboard,
  izvozi i izvještaji (metapodaci/komentar s tekstom financiranja;
  u tiskanim/PDF izvještajima amblem + tekst na naslovnoj ili zadnjoj
  stranici, najmanje 40 mm širine).

## 6. i18n

Hrvatski i engleski od početka: svaka oznaka/poruka/izvoz na oba jezika
kroz `tvrdnje/i18n.py`, prekidač HR | EN, kolačić `jezik`. EU logotip i
tekst prate jezik. Novi ekran bez oba jezika ne ide u produkciju.

## 7. Pristupačnost

WCAG 2.1 AA cilj: kontrast, vidljiv fokus, aria oznake navigacije i
napretka, alt tekst logotipova, preskoči-poveznica na javnom
dashboardu, tablični ekvivalenti grafova, rad tipkovnicom.

## 8. CSS datoteka

Stil sučelja živi u vanjskoj datoteci `tvrdnje/static/praprod.css`
(ADR 0025), ne inline u HTML-u. Poveznica nosi hash sadržaja, cache je
dug i immutable. Nova pravila idu u tu datoteku.
