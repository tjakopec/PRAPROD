# ADR 0094 — PRAPROD domena: nagrada za najbolju domenu

Datum: 2026-12-31. Odluka vlasnika (Tomislav Jakopec).

## Odluka

Pokreće se **PRAPROD nagrada za najbolju domenu**. Najbolja domena je
ona s najboljim karakteristikama po svim podacima koje sustav
prikuplja. Program se zove **PRAPROD domena** i za odabrano pobiranje
prikazuje popis prvih 10 domena po rezultatima, tablično, s
rezultatom po svakom kriteriju.

Dogovoreno s vlasnikom:

- **Težine u bazi**: postavke kriterija žive u bazi
  (`award_criterion`, migracija 027) i ljudi ih mogu mijenjati;
  početne težine postavlja sustav kako smatra najbolje. Težine
  uređuje voditelj projekta, poredak vide svi prijavljeni operateri.
- **Domene i poddomene**: svaka domena/poddomena ocjenjuje se
  zasebno. Spojeni aliasi ne dupliciraju se.
- **Zasad samo sustav**: nagrada nije javna; javni dio i dalje
  prikazuje samo agregate bez imena domena.
- **Bez sadržaja**: ne ulazi se u sadržaj, držimo se tehnologija.
- **Lokacija poslužitelja** je kriterij: Hrvatska najveća težina
  bodova, Europa manja, ostatak svijeta najmanja (početno
  100/60/25, mijenja se u postavkama). Lokacija iza cloud sustava
  je nepoznata (anycast IP nije lokacija poslužitelja, ADR 0070).
- **Nedostaje li mjerenje, domena se izostavlja** iz poretka (ne
  dobiva 0), da nepotpuna mjerenja ne pobijede potpuna. Program
  prikazuje koliko je kandidata izostavljeno.

## Kriteriji i početne težine (zbroj 100)

| Kriterij | Težina | Izvor |
| --- | ---: | --- |
| Sigurnost TLS-a i postkvantna spremnost | 20 | zadnje `domain_pq_tls` mjerenje: hibridna ML-KEM grupa, TLS verzija, cipher, certifikat |
| Dostupnost i brzina odgovora | 15 | HTTP status i vrijeme odgovora naslovnice |
| Lighthouse performanse | 15 | Lighthouse naslovnice |
| Pristupačnost / WCAG | 15 | Lighthouse pristupačnost naslovnice |
| Najbolje prakse i SEO | 10 | prosjek Lighthouse ocjena |
| W3C valjanost | 10 | HTML/CSS greške i upozorenja naslovnice |
| Lokacija poslužitelja | 10 | geolokacija IP-a (HR 100, Europa 60, svijet 25) |
| Tehnologije naslovnice | 5 | pouzdanost prepoznavanja i pokrivenost kategorija |

Svaki kriterij normalizira se na 0–100, ukupna ocjena je ponderirani
prosjek; težine se normaliziraju pa zbroj ne mora biti 100.
Kriterij se može deaktivirati — tada više ne izostavlja domene bez
tog mjerenja. Promjene postavki bilježe se u `upravljanje_log`, a
poredak se preračunava pri svakom prikazu (rezultati se ne
pohranjuju, pa promjena težina odmah vrijedi).

## Posljedice

- Za poredak pobiranje mora imati uključene vrste poslova koje
  pune kriterije (Lighthouse, W3C, postkvantna, tehnologije);
  inače su sve domene izostavljene i program to jasno kaže.
- Javna nagrada (objava pobjednika) kasnija je odluka vlasnika;
  prije objave treba provjeriti metodologiju i pravnu stranu.
