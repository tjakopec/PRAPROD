# ADR 0100: Dodatne analize kao vrste poslova pobiranja

Status: prihvaćena (2026-12-31, odluka vlasnika)

## Odluka

Tri dodatne mogućnosti prikupljanja podataka idu kao opcije u
pobiranje, u vrste poslova, zadano isključene:

- **Semantika i licence** (`job_semantics`): JSON-LD/microdata/RDFa
  tipovi, autor i datumi, licence, trajni identifikatori
  (DOI/Handle/URN/ORCID/ROR), jezične verzije/hreflang, feedovi i
  javni API-ji, iz već pobranog HTML-a naslovnice.
- **Sigurnost i privatnost** (`job_security_privacy`): pasivna
  analiza sigurnosnih zaglavlja, kolačića (samo naziv i oznake,
  vrijednost se nikad ne pohranjuje), trećih usluga, miješanog
  sadržaja, SRI-ja, obrazaca prijave, obavijesti o kolačićima i
  zastarjelih biblioteka. Bez aktivnog traženja ranjivosti —
  PRAPROD je sustav mjerenja, ne skener ranjivosti.
- **Graf poveznica** (`job_link_graph`): čvor je domena/poddomena,
  strelica je poveznica (`external_link` agregiran u bridove s
  relacijom). Program Graf poveznica prikazuje top čvorove i
  bridove odabranog pobiranja; nazivi domena samo u sustavu, javno
  samo agregati bez naziva domena.

WARC arhiviranje se ne radi: zadatak projekta je praćenje
karakteristika i promjena, dokaz su hashovi i metapodaci.
Promjena kao zaseban događaj radi se tek nakon prvog uspješnog
pobiranja (backlog).

## Šifrarnici i statistike

Svaka nova vrijednost upisuje se u šifrarnik (`semantic_type`,
`security_finding_type`, `third_party_service`, `link_relation`)
kao „čeka opis“, naziv/opis (i rješenje kod sigurnosnih nalaza)
hr/en dopunjuje se u Šifrarnicima, ručni opisi ne prepisuju se.
Svi nalazi prikazuju se u Statistici domene, hr/en.

## Provedba

Migracija 031, trajni worker `scripts/dodatne_analize.py`
(`praprod-dodatne-analize.service`): završene domene pobiranja s
uključenom vrstom, pauza/nacrt se ne obrađuje, završeno smije
dovršiti, FIFO po pobiranju, greška jedne domene ne ruši worker.
Nadzorna ploča i automatski završetak pobiranja broje nove vrste
kao ostale (Čeka samo queued, ADR 0098).
