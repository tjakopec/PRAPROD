# ADR 0075 — Nadzorna ploča prikazuje sva aktivna pobiranja

Datum: 2026-12-31. Status: prihvaćeno (vlasnikova primjedba).

## Kontekst

Ploča poslova na nadzornoj ploči brojila je samo globalno odabrano
pobiranje (ADR 0032). Kad je odabrano bilo završeno pobiranje,
ploča je pokazivala 0 poslova iako su dva aktivna pobiranja imala
stotine poslova u redu; aktivna pobiranja nisu bila ni u glavnom ni
u sklopivim panelima (oni obuhvaćaju pauzirano i gotovo).

## Odluka

Nadzorna ploča je operativni izuzetak od globalnog odabira:
glavni panel zbraja poslove svih aktivnih pobiranja zajedno, bez
obzira na odabrano pobiranje, jer je red poslova globalan i FIFO
(ADR 0072). Pauzirano i gotovo ostaju u sklopivim panelima ispod,
sada bez izuzimanja odabranog. Graf završenog po satu također
prati aktivna pobiranja. Ostali ekrani i dalje rade na odabranom
pobiranju (ADR 0032). Napomena ispod naslova to kaže hr/en.
