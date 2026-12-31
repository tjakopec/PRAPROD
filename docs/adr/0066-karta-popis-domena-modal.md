# 0066 Karta poslužitelja: popis domena lokacije i modal „Vidi sve“

Datum: 2026-12-31. Status: prihvaćeno.

## Kontekst

Karta poslužitelja (ADR 0060–0062) na klik kruga pokazivala je samo
brojeve poslužitelja i domena/poddomena na lokaciji, ne i koje su to
domene. Vlasnikov zahtjev: klik na krug pokazuje popis
domena/poddomena na toj lokaciji; ako ih je više od tri, poveznica
„Vidi sve“ otvara modalni panel s cijelim popisom, a u zaglavlju
modalnog panela naziv je lokacije.

## Odluka

- `api.lokacije_pobiranja` uz brojeve vraća i `domene_popis`:
  nazive domena/poddomena na lokaciji (`normalized_host`, bez www,
  ADR 0065), sortirane; spojeni alias poslovi (`alias_of_id`) ne
  broje se ni ne navode.
- Podaci lokacija u JSON-u stranice karte nose `naziv` lokacije,
  `domene` i oznaku `vidi_sve` (hr/en).
- Popup kruga: opis lokacije i do tri domene; kod više od tri
  poveznica „Vidi sve“ / „See all“ otvara modalni panel.
- Modalni panel: zaglavlje s nazivom lokacije, cijeli popis
  domena/poddomena, zatvaranje gumbom ×, klikom izvan panela i
  tipkom Escape. Nazivi se upisuju `textContent`-om, ne HTML-om.
- Popis lokacija ispod karte ostaje i bez JavaScripta.

## Posljedice

Jedan upit više ne treba: popis dolazi iz istog grupiranja po
koordinatama. Velike lokacije nose cijeli popis u stranici, što je
prihvatljivo za upravljački sustav.
