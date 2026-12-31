# ADR 0065 — Alias se ne pobire dvaput u istom pobiranju

Datum: 2026-12-31. Odluka vlasnika: „ideja je da ne pobiremo dva
puta jedno te istu domenu (alias) u jednom pobiranju“, uz napomenu
da netko ima www, a netko nema — normalizacija mora paziti na to.

## Kontekst

ADR 0040 otkriva aliase i ne pobire isti sadržaj dvaput po konačnom
URL-u i hashu, ali posao se mogao duplicirati: popis s `unios.hr` i
`ffos.hr` stvara posao poddomene `ffos.unios.hr` i posao `ffos.hr`
koji preusmjerava na isti sadržaj. Deduplikacija poddomena gledala
je točan `realurl`, pa je `www.ffos.unios.hr` i `ffos.unios.hr`
prolazilo kao dvoje.

## Odluka

- `crawling_domain.normalized_host`: host malim slovima, bez
  sheme/porta i **bez www** (`www.ffos.hr` == `ffos.hr`,
  `www.ffos.unios.hr` == `ffos.unios.hr`), migracija 019.
- Jedinstveni parcijalni indeks `(crawling_id, normalized_host)`
  za poslove koji nisu spojeni alias (`alias_of_id IS NULL`).
- Stvaranje posla (uvoz, `stavi_u_red`, otkrivena poddomena)
  provjerava normalizirani host i poznate aliase pobiranja;
  duplikat se ne stvara.
- Pri potvrdi aliasa poslovi se spajaju: drugi posao za alias ili
  cilj dobiva `alias_of_id` čuvara i status `skipped` (gotov ostaje
  `done` za audit, ali se ne broji i ne obrađuje dalje). Čuvar je
  gotov posao, inače tekući, inače najstariji. Tekući posao spojen
  u gotovog ne širi stablo.
- Red poslova i panel pobiranja spojene aliase ne uzimaju/ne broje.
