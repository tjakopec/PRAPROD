# ADR 0049: Postkvantna spremnost kao vrsta posla pobiranja

Status: prihvaćena (2026-12-31, odluka vlasnika).

Spremnost servera domena za postkvantnu kriptografiju (ADR 0011,
mjerenje u `domain_pq_tls`) postaje vrsta posla pobiranja kao i
ostale vrste (ADR 0019): stupac `crawling.job_post_quantum`
(migracija 016), zadano isključeno, vlasnik uključuje pri kreiranju
ili naknadno na pauziranom/nacrtu.

Trajni worker `praprod-postkvantna`
(`scripts/postkvantna_provjera.py --trajni`) mjeri domene aktivnih i
završenih pobiranja s uključenom vrstom koje još nemaju mjerenje;
pauzirano i nacrt se ne obrađuju, završeno smije dovršiti obradu
(ADR 0022). Ploča poslova broji domene bez mjerenja i tempo iz
`domain_pq_tls.measured_at`, a automatski završetak pobiranja
(ADR 0044) čeka i ovu vrstu kad je uključena.

Uz to checkboxi vrsta poslova u obrascu pobiranja stoje u istom redu
kao labela (CSS: labela je red bez preloma, checkbox fiksne širine;
prije je `.obrazac input{width:100%}` checkbox razvlačio na cijelu
širinu pa je labela padala u sljedeći red).
