# ADR 0031: Trajni workeri za snimke i Lighthouse

Datum: 2026-12-31. Odluka vlasnika.

Snimke i Lighthouse više ne rade iz dnevnog crona. Svaka vrsta ima
trajni systemd worker (`praprod-snimke`, `praprod-lighthouse`) koji
neprestano provjerava red (30 s) i uzima stranice pobiranja s
uključenom tom vrstom posla, poštujući opseg (naslovnice/sve stranice).

Pravila, ista kao kod crawler workera (ADR 0024) i pauze (ADR 0022):
aktivno pobiranje se obrađuje, završeno smije dovršiti obradu,
pauzirano i nacrt se ne obrađuju — pauza se provjerava i prije svake
stranice u tijeku batcha. Stranica s greškom ponovno se pokušava tek
nakon sat vremena, da trajni worker ne vrti neuspjele stranice u krug.
Pauzirani cronovi za snimke i Lighthouse uklanjaju se da nema
dvostrukog rada; dnevni puls (snapshot) nije dio ove odluke.
