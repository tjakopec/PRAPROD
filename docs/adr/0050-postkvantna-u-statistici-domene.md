# ADR 0050: Postkvantni rezultati u statistici domene

Datum: 2026-12-31. Odluka vlasnika: „Na statistici domene na
pobiranju stavi postkvantne rezultate“.

## Odluka

Panel „Statistika domene“ na detalju domene u pobiranju (Podaci u
bazi, ADR 0038) dobiva grupu „Postkvantna spremnost (zadnje
mjerenje)“ hr/en: podržana postkvantna grupa (da/ne tekstom
Podržano/Nije podržano), podržane i ispitivane grupe, dogovorena
grupa, TLS verzija i cipher, mjereni host i port, vrijeme i broj
mjerenja, certifikat (subjekt, izdavatelj, vrijedi od/do, algoritam
potpisa, algoritam i veličina javnog ključa, SAN) i greška
mjerenja. Podatak je zadnje mjerenje iz `domain_pq_tls` za taj
`crawling_domain` (LEFT JOIN LATERAL, najnovije po measured_at);
bez mjerenja prikazuje se „Nema mjerenja“, ne niz crtica. Povijest
svih mjerenja ostaje na zaslonu Postkvantna spremnost.
