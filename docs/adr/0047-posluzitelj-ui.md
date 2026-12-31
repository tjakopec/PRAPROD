# ADR 0047 — Stranica Poslužitelj: grupirani prikaz umjesto sirovih podataka

Datum: 2026-12-31. Odluka vlasnika: „Stranica server ima dobre podatke
ali su nepregledni. Razmisli o boljem UI/UX pa složi bolje.“

## Kontekst

Ekran Poslužitelj ispisivao je prvih 14 ključeva zadnjeg mjerenja kao
kartice sa sirovim nazivima (`cpu_percent`, `ram_used_bytes`…) i JSON
vrijednostima odrezanima na 600 znakova; povijest je imala samo
CPU/RAM/load, 50 redova po stranici.

## Odluka

- Vrh: ime stroja, vrijeme zadnjeg mjerenja, vrijeme rada i pet
  sažetnih kartica (CPU, RAM, disk glavne particije, GPU, aktivni
  servisi) s trakama zauzeća (zelena < 70 %, upozorenje 70–90 %,
  crvena > 90 %).
- Cjeline u panelima po Knjizi standarda: Procesor i memorija
  (opterećenje 1/5/15, RAM, swap), Disk (particije s trakama i
  direktoriji pobiranja po veličini), GPU (svaka kartica: iskorištenost,
  VRAM, temperatura, snaga), AI modeli i aktivnost (vLLM, Ollama učitani,
  dostupni u sklopivom popisu, zahtjevi), Servisi (statusne pilule),
  Mreža (sučelja, cron sklopivo).
- Povijest mjerenja: tablica po 10 (vrijeme, CPU %, RAM %, load, disk %,
  GPU %) sa straničenjem.
- Sve oznake hr/en u `tvrdnje/i18n.py`, stil u `praprod.css`
  (klase `srv-*`), brojke desno poravnate. Podaci i mjerenje se ne
  mijenjaju; JSON stupci čitaju se i kao string (pričuva).
