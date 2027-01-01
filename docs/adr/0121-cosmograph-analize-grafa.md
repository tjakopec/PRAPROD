# ADR 0121 — Cosmograph analize grafa poveznica

Datum: 2027-01-01. Vlasnik: klik na čvor u Cosmographu mora
istaknuti njegove veze; dodati više mogućnosti analize na grafu,
sve, uz kvalitetu UI/UX.

## Odluke

1. **Klik čvora/oznake** ističe veze i susjede
   (`selectPointOnClick`), ostali čvorovi i veze prigušeni su;
   klik veze pokazuje vezu i njezinu jačinu; klik na prazno
   ili Esc poništava odabir.
2. **Panel analize** (desno): odabrani čvor, vrsta (.hr/vanjski),
   ukupno poveznica, izlazne i ulazne veze sa susjedima
   sortiranim po jačini, klik susjeda prelazi na njega,
   „Prikaži još“. Bez odabira: uputa i 20 najjačih čvorova.
3. **Alatna traka:** tražilica čvora po dijelu naziva (Enter
   bira najjači pogodak, `/` fokusira), filtri .hr/vanjski i
   najmanja jačina veze s Primijeni/Poništi, oznake čvorova
   uklj./isklj., Cijeli graf.
4. **Izvoz PNG/CSV/JSON:** odabrani čvor sa susjedima, inače
   filtrirani čvorovi, inače cijeli graf; CSV s `;` i BOM-om.
5. **UI/UX:** Knjiga grafičkih standarda (crvena `#cc2229`,
   velike kontrole, vidljiv fokus, responzivni panel), hr/en
   oznake u `tvrdnje/i18n.py`, JS u
   `tvrdnje/static/cosmograph-analize.js` s relativnim fetchom
   (ADR 0120), lokalno bez CDN-a (ADR 0119); nazivi samo u
   sustavu, javno i dalje agregati.
