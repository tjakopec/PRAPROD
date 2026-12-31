# ADR 0035: Asinkrono brisanje pobiranja sa spinnerom

Datum: 2026-12-31. Odluka vlasnika.

Brisanje velikog pobiranja (deseci tisuća stranica, stotine tisuća
chunkova s embeddingom, datoteke na disku) traje minutama. Dok se
brisalo u samom POST zahtjevu, obrnuti proxy ga je nakon zadanih
60 s prekidao s `504 Gateway Time-out`, iako je brisanje u pozadini
nastavljalo raditi i držalo brave u bazi — korisnik nije znao radi
li sustav ili je pao.

Zato POST `val-brisi` samo sinkrono provjeri potvrdu i status
(kriva potvrda i aktivno pobiranje i dalje su greška odmah), pokrene
brisanje u pozadinskoj dretvi i preusmjeri na zaslon stanja
`/podaci/brisanje/{id}`. Zaslon dok brisanje radi pokazuje spinner
(Knjiga grafičkih standarda, crvena `#cc2229`), proteklo vrijeme i
sam se osvježava svake 3 s; na kraju pokazuje sažetak obrisanog,
odnosno grešku ako brisanje nije uspjelo. Obrazac brisanja pri
slanju onemogućuje gumb i pokazuje spinner uz njega. Drugo pokretanje
za isto pobiranje dok brisanje radi ne pokreće novo brisanje.

Uz to proxy za `/tvrdnje/` dobiva `proxy_read_timeout` i
`proxy_send_timeout` od 600 s kao zaštitu za ostale duge zahtjeve;
konfiguracija proxyja odsad je i u repozitoriju
(`ops/proxy/nginx.conf`), živa kopija je
`/opt/praprod/proxy/nginx.conf` na ffosaiju.
