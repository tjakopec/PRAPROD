# ADR 0098: Čeka i U tijeku na ploči poslova

Status: prihvaćena (2026-12-31, odluka vlasnika)

## Odluka

Na nadzornoj ploči stupac **Čeka** broji samo poslove u redu
(`queued`), a stupac **U tijeku** samo poslove koji rade
(`running`), jednako za sve vrste poslova. Preostali posao vrste je
čeka + u tijeku i iz njega se računaju procjena vremena, graf
preostalog i zbrojevi hide panela.

## Zašto

Vlasnik je primijetio da Pobiranje domena stalno pokazuje isti broj
u oba stupca (27 / 27). Uzrok: za pobiranje domena „čeka“ se
računalo kao `queued + running`, dok su ostale vrste brojile samo
`queued`. Kad je red prazan, oba stupca moraju biti jednaka.
Ista greška napuhivala je upravljač opterećenja, koji željeni broj
crawler instanci računa kao čeka + radi, pa je držao dvostruko više
instanci od poslova u tijeku.

## Provedba

- `tvrdnje/poslovi_ploca.py`: pobiranje domena čeka samo `queued`;
  procjena i tempo ne padaju na „gotovo“/0 dok poslovi još rade,
  iako ništa ne čeka; minimum tempa snimki/Lighthousea vrijedi i
  kad je posao samo u tijeku.
- Upravljač opterećenja bez izmjene: njegova formula čeka + radi
  sada dobiva istinite brojeve.
- Regresijski test `test_ceka_ne_ukljucuje_u_tijeku` (čeka 0, u
  tijeku 27, procjena iz preostalog posla, prikaz hr/en).
