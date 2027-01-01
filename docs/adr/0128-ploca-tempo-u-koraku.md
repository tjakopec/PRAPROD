# ADR 0128: Ploča poslova — tempo i „u koraku“ umjesto 0 i „gotovo“

Datum: 2027-01-01. Povod: vlasnik je na nadzornoj ploči vidio
0 i „gotovo“ za većinu vrsta poslova (snimke, Lighthouse/WCAG,
tehnologije, W3C, semantika, sigurnost, graf, AI spremnost,
Green Web, sigurnost preglednika, mrežna/DNS) i pitao jesu li
zbilja gotovi.

## Nalaz

Nisu bili gotovi — bili su u koraku, a prikaz je lagao dvostruko:

- Vrste su obradile sve što im je zasad dostupno (npr.
  tehnologije/semantika/sigurnost/graf/AI/Green Web 106/106
  završenih domena, snimke 160/160, W3C 144/144 stranice u
  opsegu). Novi posao nastaje tek kad sljedeća domena završi
  pobiranje, pa je red trenutačno stvarno prazan, ali aktivno
  pobiranje ima preko 1.300 nezavršenih domena.
- U `tvrdnje/poslovi_ploca.py` tempo se namjerno gasio na 0 kad
  ništa ne čeka (`if not _preostalo(v): v["tempo_sat"] = 0`),
  iako je stvarni tempo zadnjeg sata bio npr. snimke 160,
  tehnologije 106, W3C 144. Procjena je za 0 preostalih poslova
  pisala „gotovo“.

## Odluka

- Tempo se više ne gasi na 0 kad je red prazan — prikazuje se
  stvarno završeno zadnji sat.
- Izmišljeni minimumi tempa (rezerva embeddinga, minimum W3C-a
  120/sat, minimumi snimki i Lighthousea) vrijede samo dok vrsta
  ima preostalog posla, ne kad je u koraku; bez posla tempo je
  izmjereni satni broj.
- Kad vrsta nema posla u redu, ali aktivno pobiranje s
  uključenom tom vrstom još ima nezavršenih domena
  (`queued`/`running`/`paused`), procjena piše „u koraku (čeka
  pobiranje)“ / „caught up (waiting for crawling)“ hr/en
  (i18n ključ `poslovi_u_koraku`) umjesto „gotovo“. „Gotovo“
  ostaje samo kad stvarno nema ni posla ni pobiranja u tijeku.
  Isto vrijedi za ukupnu procjenu na vrhu ploče: „u koraku“
  samo kad nijedna vrsta nema procjenu dulju od nule.
- Nezavršene domene po vrsti broje se jednim upitom (prolaz
  kroz nezavršene domene aktivnih pobiranja), važno za cilj od
  150.000 domena i sve njihove poddomene.
