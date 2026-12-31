# ADR 0034: W3C valjanost HTML i CSS kao vrsta posla pobiranja

Datum: 2026-12-31. Odluka vlasnika.

W3C valjanost HTML i CSS nova je vrsta posla pobiranja, uz pobiranje
domena, embedding, OCR/vision, snimke i Lighthouse/WCAG. Zadano je
isključena; vlasnik je uključuje pri kreiranju pobiranja ili naknadno
dok je pobiranje pauzirano ili u nacrtu. Opseg je isti kao kod snimki
i Lighthousea: samo naslovnice ili sve stranice.

Provjeru radi trajni worker (`praprod-w3c`, lokalni Nu Html Checker,
bez vanjskog W3C servisa) nad sirovim HTML-om i preuzetim CSS
resursima stranice. Obrađuje samo pobiranja s uključenom vrstom,
poštuje pauzu i nacrt (provjera i prije upisa svake stranice),
završeno pobiranje smije dovršiti provjeru. Svaka greška i
upozorenje zapisuje se s detaljima (vrsta html/css, tip, poruka,
redak/stupac, isječak, CSS resurs) u `page_w3c_error`, sažetak u
`page_w3c_result`; detalji se vide u detaljima stranice u Podacima
u bazi, a vrsta se broji u Redu poslova i ploči poslova.
