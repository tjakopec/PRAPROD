# ADR 0068 — Karta poslužitelja: „Vidi sve“ otvara modal

Datum: 2026-12-31. Popravak ADR 0066: vlasnik je prijavio da klik
na poveznicu „Vidi sve“ u popupu kruga ne radi ništa.

Uzrok: modalni HTML (`#karta-modal`) bio je u stranici **iza**
`<script src="/static/karta-posluzitelja.js">`. Skripta se izvršava
odmah pri učitavanju i tada `document.getElementById("karta-modal")`
vraća `null` jer element još nije parsiran, pa je `otvoriModal`
tiho izlazio. Popup i poveznica radili su jer nastaju tek na klik.

- Modalni HTML sada je prije skripti karte u `tvrdnje/podaci_ui.py`,
  pa radi i sa starom JS verzijom iz cachea preglednika.
- JS modalne elemente traži lijeno, pri svakom otvaranju
  (`modalElementi()`), i zatvaranje veže jednom — redoslijed u
  stranici više nije kritičan.
- URL JS-a karte nosi hash sadržaja (`?v=…`, kao CSS po ADR 0025),
  pa promjena JS-a automatski zaobilazi cache preglednika.
- Test karte provjerava redoslijed (modal prije skripte), hash u
  URL-u i lijeno traženje modala u JS-u.
