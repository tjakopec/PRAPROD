# ADR 0027: Red poslova prikazuje samo aktivno

Datum: 2026-12-31. Odluka vlasnika.

U programu Red poslova (Red poslova · Uživo) glavni prikaz sadrži
samo poslove trenutno aktivnog pobiranja. Pauzirano pobiranje je u
jednom sklopivom (hide) panelu, gotovo pobiranje u drugom; ukupne
brojke svih vremena također su u panelu Gotovo.

Isto vrijedi za ploču Poslovi u redu čekanja na nadzornoj ploči:
glavne brojke, procjena do kraja i grafovi računaju se samo iz
aktivnog pobiranja, a pauzirano i gotovo prikazuju se u zasebnim
sklopivim panelima. Obrada završenog pobiranja (embedding, OCR,
snimke, Lighthouse) i dalje smije dovršiti posao (ADR 0022), samo
se više ne miješa u glavni prikaz reda.
