# ADR 0077 — LDAP prijava: ldap.ffos.hr nema LDAPS, pričuva 389

Datum: 2026-12-31. Status: prihvaćeno (popravak ADR 0071 nakon
vlasnikovog neuspjelog pokušaja prijave istim danom).

## Kontekst

Prijava ispravnim podacima vraćala je generičku grešku. Provjera s
ffosaija: `ldap.ffos.hr` port 636 prihvaća TCP, ali zatvara vezu na
TLS ClientHello (openssl: unexpected EOF, bez certifikata), a
rootDSE `supportedExtension` ne sadrži StartTLS OID
1.3.6.1.4.1.1466.20037. Dakle poslužitelj ne nudi ni LDAPS ni
StartTLS; radi samo običan LDAP na 389, kao u vlasnikovom PHP
primjeru. Ranija tvrdnja da je LDAPS certifikat verificiran bila je
pogrešna (openssl "Verify return code: 0" i bez certifikata).

## Odluka

- Bez env `LDAP_PORT`: prvo LDAPS 636 s provjerom certifikata; ako
  veza/TLS padne prije binda, pričuva je običan LDAP 389. Kad
  ustanova jednom uključi LDAPS, koristi se sam od sebe.
- Env `LDAP_PORT` izričito bira jedan port (636 = samo LDAPS).
- Razlog neuspjeha (veza, bind kod, zapis) bilježi se u journal
  servisa bez lozinke, da se sljedeći kvar vidi bez nagađanja.
- Mapiranje po punom imenu podnosi cn "Prezime, Ime" i titule.

## Posljedice

Lozinka između ffosaija i ldap.ffos.hr ide nešifrirano istom
fakultetskom mrežom, kao u PHP-u; to je ograničenje poslužitelja
ustanove. Preporuka ustanovi: uključiti LDAPS/StartTLS.
