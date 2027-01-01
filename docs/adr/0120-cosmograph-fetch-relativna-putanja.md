# ADR 0120 — Cosmograph fetch relativna putanja

Datum: 2027-01-01. Vlasnik prijavio: Cosmograph domene/poddomene
i stranice javljaju `SyntaxError: Unexpected token '<',
"<!doctype "... is not valid JSON`.

## Uzrok

Cosmograph stranica dohvaćala je podatke apsolutnom putanjom
`fetch("/graf-poveznica/cosmograph.json?vrsta=...")`. Sustav
izvana radi iza `/sustav/` prefiksa; nginx `sub_filter`
prepisuje `href`/`src`/`action`, ali ne i `fetch(...)` u
JavaScriptu, pa je zahtjev odlazio na korijen domene i vraćao
HTML početne stranice umjesto JSON-a.

## Odluke

1. **Fetch relativno:** `fetch("cosmograph.json?vrsta=...")`
   radi i iza `/sustav/` prefiksa i izravno.
2. **Bundle relativno:** `../static/cosmograph-2.6.1/cosmograph.js`
   ne ovisi o `sub_filteru`.
3. **Provjera odgovora:** status i `content-type` moraju biti
   JSON; inače jasna poruka hr/en umjesto SyntaxErrora.
4. **Pravilo:** JS fetch u sustavu samo relativnim putanjama
   (zapisano u `AGENTS.md` repozitorija).
