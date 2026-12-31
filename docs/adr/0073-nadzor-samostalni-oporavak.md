# ADR 0073 — Nadzor i samostalni oporavak kad sustav zapne

Datum: 2026-12-31. Status: prihvaćeno (vlasnikova odluka: sustav
sam nastavlja ako i kada zapne, bez čekanja AI agenta).

## Kontekst

Pobiranje „FFOS test #2“ stajalo je iako su svi servisi radili:
tri domene ostale su u statusu `running` bez vlasnika. Uzrok je
restart crawler workera pri deployu (14:58 UTC) usred poslova —
proces koji je posao držao nestao je, a posao je ostao `running`.
Jedini oporavak bio je preuzimanje posla čije je zaključavanje
starije od 6 sati, pa je pobiranje stajalo satima; isto je vrijedilo
za 25 domena pobiranja „Sva HR sveučilišta“. Zaključavanje bez
napretka usto ne razlikuje dugo pobiranje koje radi od nestalog
workera.

## Odluka

- Migracija 021: `crawling_domain.last_progress_at`. Crawler ga
  upisuje pri preuzimanju posla i svakih 30 s tijekom pobiranja
  (heartbeat), pa napredak, a ne starost zaključavanja, odlučuje
  je li posao živ.
- `uzmi_posao` smije preuzeti `running` posao bez napretka dulje
  od 20 minuta (prije: zaključavanje starije od 6 sati).
- Novi trajni worker `praprod-nadzor-oporavak`
  (`scripts/nadzor_oporavak.py`, provjera svakih 60 s):
  - `running` posao bez napretka dulje od 20 minuta vraća u red
    (`queued`), uz razlog u `last_error` i zapis u
    `upravljanje_log` (actor `nadzor-oporavak`); posao pauziranog
    pobiranja prelazi u `paused`; posao s 10 ili više pokušaja
    prelazi u `failed` s razlogom, da se ne vrti u krug;
  - pale praprod servise s dopuštenog popisa (workeri, tvrdnje)
    ponovno pokreće uz hlađenje 10 minuta po servisu; stari
    jednokratni workeri poddomena namjerno se ne oživljavaju.
- Sigurno preuzimanje: worker koji primijeti da posao više nije
  njegov staje i ne dira status; završetak i greška upisuju se
  samo za posao koji worker još drži (`locked_by`).

## Posljedice

Restart ili pad workera više ne zaustavlja pobiranje dulje od
praga nadzora (20 minuta + provjera svake minute); posao se
nastavlja iz reda, već pobrane stranice ne rade se dvaput
(deduplikacija po URL-u). Dugo pobiranje koje napreduje ne
preuzima se. Pali servis sam se vraća, uz hlađenje protiv restart
petlje. Svaka radnja nadzora vidljiva je u `upravljanje_log` i
journalu servisa `praprod-nadzor-oporavak`.
