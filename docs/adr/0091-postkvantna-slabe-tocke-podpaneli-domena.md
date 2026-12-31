# ADR 0091: Slabe točke postkvantne spremnosti kao hide/show podpaneli s domenama

Datum: 2026-12-31

## Kontekst

Na stranici postkvantne spremnosti panel „Najčešće slabe točke"
pokazivao je samo brojeve po ocjeni i po slaboj točki. Vlasnik je
tražio da tekst svakog kriterija bude hide/show podpanel, a odmah
ispod njega popis domena koje odgovaraju tom kriteriju.

## Odluka

Svaka ocjena domena i svaka slaba točka na postkvantnoj stranici
prijavljenog sustava je zatvoren hide/show podpanel (`details` bez
`open`); otvaranjem se ispod teksta kriterija vidi popis domena
(hostova) koje mu odgovaraju, hr/en. Broj uz kriterij je broj
domena u popisu. Naslovi kriterija čiste se od praznih zagrada i
visećih dvotočaka. Javni dio i dalje nosi samo agregate bez imena
domena.
