# ADR 0024: Trajni crawler worker vezan na aktivna pobiranja

Datum: 2026-12-31. Odluka vlasnika.

Aktiviranje pobiranja u sučelju mora stvarno pokrenuti pobiranje.
Prije toga workeri su bili jednokratni (kvota poslova za jedan red),
pa je aktivno pobiranje čekalo bez workera koji bi uzeo poslove.

Trajni worker (`main.py --trajni`, systemd predložak
`praprod-crawler@.service`, instance 1–4) neprestano provjerava red
poslova i uzima posao istim putem kao jednokratni worker. Zato vrijede
sva pravila reda: uzimaju se samo poslovi pobiranja sa statusom
`active` i uključenom vrstom Pobiranje (`job_crawl`), pauza
zaustavlja i posao u tijeku prije sljedeće stranice, razina je razina
pobiranja, robots.txt i 2 s/host ostaju. Kad je red prazan ili su sva
pobiranja pauzirana, worker spava 10 s i provjerava ponovno; ništa se
ne pobire bez aktivnog pobiranja.
