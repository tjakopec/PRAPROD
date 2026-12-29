# Registracija PRAPROD usluge u AAI@EduHr (koraci za voditelja)

Prijava preko AAI@EduHr implementirana je kao SAML SP
(`tvrdnje/saml_prijava.py`). Dok registracija ne prođe, radi prijava
kodom; gumb „Prijava preko AAI@EduHr“ javlja da SP čeka registraciju.

## Preduvjet: javna HTTPS adresa

SAML traži javno dostupnu HTTPS adresu sustava. Trenutno sustav radi
samo preko Tailscalea (port 3100), a `praprod.ffos.hr` vodi na Open
WebUI. Prije registracije treba javno usmjeravanje, npr.
`https://praprod.ffos.hr/tvrdnje/` (reverse proxy prema portu 3100)
ili domena `praprod.hr` kad se kupi. Tada se na poslužitelju u
`/etc/praprod/tvrdnje.env` postavi `SAML_BASE_URL` na tu adresu.

## Podaci za Registar resursa (https://registar.aaiedu.hr/)

Prijaviti se vlastitim AAI@EduHr identitetom, Registracija resursa:

- Naziv resursa: PRAPROD — potvrda tvrdnji o .hr domeni
- Opis: Informacijski sustav projekta PRAPROD (581-UNIOS-66,
  Filozofski fakultet Osijek) za stručnjake projekta: potvrda tvrdnji,
  pregled pobiranja i promjena na .hr domeni.
- Vrsta resursa: produkcija
- Matična ustanova: Filozofski fakultet Osijek
- Web adresa: vrijednost `SAML_BASE_URL` (vidi gore)
- Kontakti: voditelj proizvoda, tehnička podrška i podrška
  korisnicima — Tomislav Jakopec (e-pošta voditelja)
- Autentikacijski modul: SAML, AuthModule: Univerzalni
- entityID: `<SAML_BASE_URL>/saml/metadata`
- assertionConsumerService: `<SAML_BASE_URL>/saml/acs`
- NameIDFormat: `urn:oasis:names:tc:SAML:2.0:nameid-format:persistent`
- NameIDAttribute: `hrEduPersonPersistentID` (ili hrEduPersonUniqueID)
- SAML metadata XML: sadržaj adrese `<SAML_BASE_URL>/saml/metadata`

## Atributi koje usluga traži i namjena

| Atribut | Obavezan | Namjena |
| --- | --- | --- |
| hrEduPersonUniqueID | da | Jedinstveni identifikator za prepoznavanje stručnjaka |
| mail | da | Prepoznavanje stručnjaka projekta i kontakt |
| eduPersonPrincipalName | ne | Prepoznavanje stručnjaka projekta |
| displayName | ne | Prikaz imena prijavljenog stručnjaka |
| givenName, sn | ne | Prikaz imena i prezimena |
| hrEduPersonOIB | ne | Jednoznačno prepoznavanje stručnjaka projekta |

Pristup imaju samo stručnjaci projekta (Jakopec, Hasenay, Velagić,
Dukić, Selthofer, Hocenski, Horvat, Volner); ostali AAI@EduHr
korisnici nakon prijave dobivaju poruku da nisu na popisu.

## Nakon odobrenja

1. Na poslužitelju provjeriti da su u `/etc/praprod/tvrdnje.env`
   postavljeni `SAML_BASE_URL`, `SAML_IDP_X509CERT` (certifikat
   AAI@EduHr IdP-a iz metapodataka
   https://login.aaiedu.hr/edugain/saml2/idp/metadata.php) i po
   potrebi `SAML_MAPIRANJE` (JSON e-pošta/OIB → slug stručnjaka).
2. Restartati servis `praprod-tvrdnje`.
3. Testirati prijavu svakog stručnjaka; prijava kodom ostaje rezerva.
4. Po potrebi javiti se na aai@srce.hr oko provjere metapodataka.
