# ADR 0029: RAG pretraga samo po završenim pobiranjima sa završenim embeddingom

Datum: 2026-12-31. Odluka vlasnika.

RAG pretraga ima opciju pretraživanja podataka iz svih pobiranja ili
samo iz jednog odabranog pobiranja. Pretraga je moguća samo na
pobiranjima koja su završena (status done) i na kojima su svi poslovi
embedinga završeni, tj. nijedan chunk tog pobiranja više nema
embedding IS NULL, a barem jedan chunk embedding ima. Opcija "Sva
pobiranja" znači sva takva dostupna pobiranja. Isto ograničenje
vrijedi za vektorsku pretragu i tekstualnu rezervu; odabir pobiranja
koje nije dostupno ne vraća rezultate.
