# ADR 0119 — Cosmograph pregled grafa poveznica

Datum: 2027-01-01. Vlasnik: uz postojeće podatke za graf
poveznica upogoniti Cosmograph lokalno; na vrhu programa Graf
poveznica poveznica koja otvara pregled u novoj kartici pune
širine, bez programa lijevo; gore podaci o pobiranju. Dva gumba:
domene/poddomene i stranice.

## Odluke

1. **Lokalno, bez CDN-a:** `@cosmograph/cosmograph` 2.6.1
   spakiran esbuildom u jedan bundle
   `tvrdnje/static/cosmograph-2.6.1/cosmograph.js` (2,3 MB,
   licenca CC-BY-NC-4.0 uz bundle — nekomercijalna
   istraživačka uporaba projekta; obnova:
   `ops/napravi-cosmograph-bundle.sh`).
2. **Dva gumba** na vrhu programa Graf poveznica:
   „Cosmograph: domene/poddomene“ (čvorovi iz
   `domain_link_edge`, agregirano po izvoru i ciljnom hostu) i
   „Cosmograph: stranice“ (čvorovi iz `page_link`, URL stranice
   → ciljni URL). Oba otvaraju novu karticu
   (`/graf-poveznica/cosmograph?vrsta=...`).
3. **Puna širina bez izbornika:** stranica nema lijevi program;
   gore su podaci o pobiranju (naziv, status, početak/kraj,
   razine, niti, broj čvorova i bridova), ispod graf preko
   cijelog zaslona s oznakama čvorova. .hr čvorovi crveni
   (`#cc2229`), vanjski sivi; veličina čvora i debljina brida
   prema broju poveznica.
4. **Podaci samo sustav:** nazivi domena/URL-ovi vide se samo
   prijavljenima u sustavu (kao dosad, ADR 0100); javno i dalje
   samo agregati. Strop 200.000 najjačih bridova štiti
   preglednik; skraćivanje se javlja na stranici.
