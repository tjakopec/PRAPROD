# ADR 0071 — LDAP prijava suradnika preko ldap.ffos.hr

Datum: 2026-12-31. Status: prihvaćeno (vlasnikova odluka: AAI
registracija ne treba jer su svi suradnici s institucije ffos.hr,
koja ima svoj LDAP koji ide na AAI; implementirati njegov PHP
algoritam tehnologijama PRAPROD-a).

## Kontekst

Prijava je bila kodom stručnjaka, uz pripremljen AAI@EduHr SAML SP
koji čeka registraciju resursa. Svi suradnici projekta zaposlenici
su Filozofskog fakulteta u Osijeku (ffos.hr), pa se mogu prijaviti
institucionalnim korisničkim imenom i lozinkom preko LDAP-a
ustanove; zasebna SAML registracija time ne treba.

## Odluka

- `tvrdnje/ldap_prijava.py`, samo standardna biblioteka (bez nove
  ovisnosti): uid iz dijela prije `@`, DN iz domene
  (`pero@ffos.hr` → `uid=pero,dc=ffos,dc=hr`; bez domene zadano
  ffos.hr), bind pa pretraga `(uid=...)`, atributi cn/displayName,
  mail, hrEduPersonPrimaryAffiliation, hrEduPersonGroupMember.
- Sigurnosno iznad PHP primjera: LDAPS (636) s provjerom
  certifikata (lozinka ne ide u čistom tekstu), prazna lozinka se
  odbija, uid escapean za DN i filtar, dopuštene samo domene iz
  env `LDAP_DOMENE` (zadano ffos.hr), ograničenje neuspjelih
  pokušaja po IP-u i korisničkom imenu, generička poruka greške
  hr/en, lozinka se nikad ne bilježi ni sprema.
- Pristup samo suradnicima projekta: mapiranje env
  `LDAP_MAPIRANJE` (JSON uid/e-pošta → slug, u `/etc/praprod`) ili
  puno ime iz cn/displayName. Ostali zaposlenici ffos.hr, iako se
  mogu bindati, odbijeni su. Uloga/admin ostaju po slugu.
- Sučelje prijave: obrazac korisničko ime + lozinka umjesto AAI
  gumba; prijava kodom ostaje rezerva ispod. SAML kod ostaje u
  repozitoriju neaktivan (bez gumba) dok vlasnik ne kaže da se
  uklanja cijeli; registracija na registar.aaiedu.hr ne treba.

## Posljedice

Suradnici se prijavljuju istim računom kao za ostale sustave
ustanove. Ako se suradnik izvan ffos.hr ikad pridruži, trebat će
kod, proširenje `LDAP_DOMENE` ili povratak na SAML.
