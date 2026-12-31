"""Procjena DNS sigurnosti pošte domene iz mjerenja (ADR 0099).

Čista funkcija nad zapisima statistike domene (MX, SPF, DMARC, DKIM
selektori, MTA-STS, TLS-RPT, BIMI, DNSSEC, CAA): ocjena + nalazi
(kritično / upozorenje / dobro) s razlogom zašto je nešto slaba
točka i konkretnim korakom što napraviti, hr/en. Edukativna
komponenta kao postkvantna spremnost (ADR 0087).

Osnova: RFC 7208 (SPF), RFC 6376 (DKIM), RFC 7489 (DMARC),
RFC 8461 (MTA-STS), RFC 8460 (TLS-RPT), RFC 8659 (CAA),
RFC 4033-4035 (DNSSEC) i BIMI (draft, uz VMC/CMC certifikat).
"""
import re
from collections import Counter

IZVORI = {
    "spf": "RFC 7208 (SPF)",
    "dkim": "RFC 6376 (DKIM)",
    "dmarc": "RFC 7489 (DMARC)",
    "mta_sts": "RFC 8461 (MTA-STS)",
    "tls_rpt": "RFC 8460 (TLS-RPT)",
    "caa": "RFC 8659 (CAA)",
    "dnssec": "RFC 4033-4035 (DNSSEC)",
    "bimi": "BIMI draft (VMC/CMC)",
    "mx": "RFC 5321 (SMTP/MX)",
}

OCJENE = {
    "dobra": {"hr": "Dobra", "en": "Good"},
    "djelomicna": {"hr": "Djelomična", "en": "Partial"},
    "slaba": {"hr": "Slaba", "en": "Weak"},
    "nepoznato": {"hr": "Nepoznato (nema mjerenja)",
                  "en": "Unknown (no measurement)"},
}

RAZINE = {
    "kriticno": {"hr": "Kritično", "en": "Critical"},
    "upozorenje": {"hr": "Upozorenje", "en": "Warning"},
    "dobro": {"hr": "Dobro", "en": "Good"},
}

# kod -> (razina, izvor, hr naslov/zasto/sto, en naslov/zasto/sto)
# {x} se zamjenjuje izmjerenom vrijednošću.
NALAZI = {
    "nema_mjerenja": ("upozorenje", "dmarc",
        ("Nema mjerenja DNS sigurnosti pošte",
         "Bez mjerenja ne zna se jesu li SPF, DKIM i DMARC postavljeni, "
         "pa se slabe točke ne mogu utvrditi.",
         "Pričekati prolaz workera statistike domene; mjerenje se radi "
         "za svaku domenu i poddomenu pobiranja."),
        ("No mail DNS security measurement",
         "Without a measurement it is unknown whether SPF, DKIM and "
         "DMARC are set up, so weak points cannot be determined.",
         "Wait for the domain statistics worker; the measurement runs "
         "for every domain and subdomain of the crawling.")),
    "mx_nema": ("upozorenje", "mx",
        ("Nema MX zapisa",
         "Domena ne prima poštu na vlastitim poslužiteljima. Ako se "
         "adrese na ovoj domeni ne koriste, to je u redu, ali bez "
         "SPF/DMARC zaštite netko i dalje može slati poštu u njezino ime.",
         "Ako domena ne šalje poštu, objaviti SPF „v=spf1 -all“ i DMARC "
         "p=reject; ako šalje, dodati MX zapise pružatelja pošte."),
        ("No MX records",
         "The domain does not receive mail on its own servers. That is "
         "fine if its addresses are unused, but without SPF/DMARC "
         "protection anyone can still send mail in its name.",
         "If the domain sends no mail, publish SPF \"v=spf1 -all\" and "
         "DMARC p=reject; if it does, add the mail provider's MX records.")),
    "mx_null": ("dobro", "mx",
        ("Null MX (domena ne prima poštu)",
         "Null MX zapis izričito kaže da domena ne prima poštu, pa "
         "pošiljatelji ne gube vrijeme na pokušaje dostave.",
         "Ništa; uz null MX držati SPF -all i DMARC p=reject."),
        ("Null MX (domain accepts no mail)",
         "A null MX record explicitly states the domain accepts no "
         "mail, so senders do not waste time on delivery attempts.",
         "Nothing; keep SPF -all and DMARC p=reject alongside it.")),
    "spf_nema": ("kriticno", "spf",
        ("Nema SPF zapisa",
         "Bez SPF-a primatelj ne može provjeriti smije li poslužitelj "
         "slati poštu u ime domene, pa je lažiranje pošiljatelja lako.",
         "Objaviti TXT zapis v=spf1 s ovlaštenim poslužiteljima i "
         "završetkom -all (ili ~all dok se ne provjeri)."),
        ("No SPF record",
         "Without SPF a receiver cannot check whether a server may "
         "send mail for the domain, so sender spoofing is easy.",
         "Publish a v=spf1 TXT record listing authorised servers and "
         "ending in -all (or ~all until verified).")),
    "spf_plus_all": ("kriticno", "spf",
        ("SPF dopušta sve (+all)",
         "Završetak +all kaže da svaki poslužitelj na svijetu smije "
         "slati poštu u ime domene — SPF tada ne štiti ništa.",
         "Zamijeniti +all s -all i navesti samo stvarne pošiljatelje."),
        ("SPF allows everyone (+all)",
         "The +all ending says every server in the world may send mail "
         "for the domain — SPF then protects nothing.",
         "Replace +all with -all and list only the real senders.")),
    "spf_neutral": ("upozorenje", "spf",
        ("SPF neutralan ili bez završetka ({x})",
         "Završetak ?all (ili bez all mehanizma) ne daje primatelju "
         "jasnu odluku, pa se lažna pošta teže odbija.",
         "Nakon provjere svih pošiljatelja prijeći na -all."),
        ("SPF neutral or without an ending ({x})",
         "A ?all ending (or no all mechanism) gives the receiver no "
         "clear decision, so forged mail is harder to reject.",
         "After verifying all senders, move to -all.")),
    "spf_softfail": ("upozorenje", "spf",
        ("SPF softfail (~all)",
         "~all samo označava neovlaštenu poštu kao sumnjivu umjesto da "
         "je odbije; dobro je za prijelazno razdoblje, ne trajno.",
         "Kad svi legitimni pošiljatelji prođu provjeru, prijeći na -all."),
        ("SPF softfail (~all)",
         "~all only marks unauthorised mail as suspicious instead of "
         "rejecting it; fine for a transition period, not permanently.",
         "Once all legitimate senders pass, move to -all.")),
    "spf_lookup": ("upozorenje", "spf",
        ("SPF ima {x} DNS lookup mehanizama",
         "SPF dopušta najviše 10 DNS lookupova; iznad toga primatelji "
         "vraćaju permerror i SPF prestaje vrijediti.",
         "Smanjiti include/a/mx mehanizme, spojiti pružatelje i "
         "izbjegavati lančane include zapise."),
        ("SPF has {x} DNS lookup mechanisms",
         "SPF allows at most 10 DNS lookups; beyond that receivers "
         "return permerror and SPF stops working.",
         "Reduce include/a/mx mechanisms, consolidate providers and "
         "avoid chained includes.")),
    "spf_ok": ("dobro", "spf",
        ("SPF postavljen s -all",
         "Samo navedeni poslužitelji smiju slati poštu u ime domene, "
         "ostali se odbijaju.",
         "Ništa; ažurirati zapis pri promjeni pružatelja pošte."),
        ("SPF set up with -all",
         "Only the listed servers may send mail for the domain, "
         "others are rejected.",
         "Nothing; update the record when the mail provider changes.")),
    "dkim_nema": ("upozorenje", "dkim",
        ("DKIM selektor nije pronađen",
         "Među uobičajenim selektorima nije pronađen DKIM javni ključ. "
         "Bez DKIM potpisa DMARC se oslanja samo na SPF, a proslijeđena "
         "pošta lakše padne na provjeri. Selektor može postojati pod "
         "nazivom koji se izvana ne može pogoditi.",
         "Uključiti DKIM potpisivanje kod pružatelja pošte i objaviti "
         "javni ključ na <selektor>._domainkey zapisu."),
        ("No DKIM selector found",
         "No DKIM public key was found under common selectors. Without "
         "a DKIM signature DMARC relies on SPF alone and forwarded "
         "mail fails checks more easily. A selector may exist under a "
         "name that cannot be guessed from outside.",
         "Enable DKIM signing at the mail provider and publish the "
         "public key at <selector>._domainkey.")),
    "dkim_ok": ("dobro", "dkim",
        ("DKIM selektori pronađeni: {x}",
         "Pošta se potpisuje DKIM ključem, pa primatelj može provjeriti "
         "da sadržaj nije mijenjan i da dolazi od domene.",
         "Ništa; rotirati ključeve prema preporuci pružatelja."),
        ("DKIM selectors found: {x}",
         "Mail is signed with a DKIM key, so the receiver can verify "
         "the content was not altered and comes from the domain.",
         "Nothing; rotate keys as the provider recommends.")),
    "dmarc_nema": ("kriticno", "dmarc",
        ("Nema DMARC zapisa",
         "Bez DMARC-a primatelj ne zna što učiniti s poštom koja padne "
         "na SPF/DKIM provjeri, a vlasnik domene ne dobiva izvješća o "
         "lažiranju.",
         "Objaviti _dmarc TXT zapis, početi s p=none i rua adresom za "
         "izvješća, pa postupno prijeći na quarantine i reject."),
        ("No DMARC record",
         "Without DMARC the receiver does not know what to do with mail "
         "failing SPF/DKIM checks, and the domain owner gets no reports "
         "about spoofing.",
         "Publish a _dmarc TXT record, start with p=none and a rua "
         "reporting address, then move to quarantine and reject.")),
    "dmarc_none": ("upozorenje", "dmarc",
        ("DMARC politika je p=none",
         "p=none samo prikuplja izvješća i ne štiti: lažna pošta i "
         "dalje stiže u sandučiće.",
         "Nakon razdoblja praćenja izvješća prijeći na p=quarantine, "
         "pa na p=reject."),
        ("DMARC policy is p=none",
         "p=none only collects reports and does not protect: forged "
         "mail still reaches inboxes.",
         "After a period of monitoring reports, move to p=quarantine, "
         "then p=reject.")),
    "dmarc_quarantine": ("upozorenje", "dmarc",
        ("DMARC politika je p=quarantine",
         "Lažna pošta ide u neželjenu poštu umjesto da se odbije; "
         "dobra prijelazna faza, ali ne i konačna zaštita.",
         "Kad izvješća pokažu da legitimna pošta prolazi, prijeći na "
         "p=reject."),
        ("DMARC policy is p=quarantine",
         "Forged mail goes to the spam folder instead of being "
         "rejected; a good transition phase, but not final protection.",
         "When reports show legitimate mail passing, move to p=reject.")),
    "dmarc_reject": ("dobro", "dmarc",
        ("DMARC politika je p=reject",
         "Pošta koja ne prođe SPF/DKIM usklađenost odbija se — "
         "najjača DMARC zaštita od lažiranja domene.",
         "Ništa; i dalje pratiti DMARC izvješća."),
        ("DMARC policy is p=reject",
         "Mail failing SPF/DKIM alignment is rejected — the strongest "
         "DMARC protection against domain spoofing.",
         "Nothing; keep monitoring DMARC reports.")),
    "dmarc_pct": ("upozorenje", "dmarc",
        ("DMARC vrijedi za {x} % pošte (pct)",
         "Politika se primjenjuje samo na dio pošte, pa dio lažne "
         "pošte i dalje prolazi bez posljedica.",
         "Postupno podići pct na 100."),
        ("DMARC applies to {x}% of mail (pct)",
         "The policy applies to only part of the mail, so some forged "
         "mail still passes without consequences.",
         "Gradually raise pct to 100.")),
    "dmarc_bez_rua": ("upozorenje", "dmarc",
        ("DMARC bez rua adrese za izvješća",
         "Bez agregatnih izvješća vlasnik ne vidi tko šalje poštu u "
         "ime domene niti zašto legitimna pošta pada na provjeri.",
         "Dodati rua=mailto: adresu u DMARC zapis."),
        ("DMARC without a rua reporting address",
         "Without aggregate reports the owner cannot see who sends mail "
         "for the domain or why legitimate mail fails checks.",
         "Add a rua=mailto: address to the DMARC record.")),
    "mta_sts_nema": ("upozorenje", "mta_sts",
        ("Nema MTA-STS zapisa",
         "Bez MTA-STS-a pošiljatelj može biti prisiljen na nešifriranu "
         "dostavu (downgrade napad) i pošta putuje u čistom tekstu.",
         "Objaviti _mta-sts TXT zapis i policy datoteku na "
         "https://mta-sts.<domena>/.well-known/mta-sts.txt s mode: enforce."),
        ("No MTA-STS record",
         "Without MTA-STS a sender can be forced into unencrypted "
         "delivery (downgrade attack) and mail travels in plain text.",
         "Publish a _mta-sts TXT record and a policy file at "
         "https://mta-sts.<domain>/.well-known/mta-sts.txt with mode: enforce.")),
    "mta_sts_testing": ("upozorenje", "mta_sts",
        ("MTA-STS policy je u načinu testing",
         "U testing načinu pošiljatelji samo prijavljuju probleme, ali "
         "i dalje dostavljaju nešifrirano kad TLS ne uspije.",
         "Kad izvješća budu čista, promijeniti mode u enforce i "
         "povećati id u _mta-sts zapisu."),
        ("MTA-STS policy is in testing mode",
         "In testing mode senders only report problems but still "
         "deliver unencrypted when TLS fails.",
         "When reports are clean, change mode to enforce and bump the "
         "id in the _mta-sts record.")),
    "mta_sts_bez_policy": ("upozorenje", "mta_sts",
        ("MTA-STS zapis postoji, policy datoteka nije dohvaćena",
         "Bez policy datoteke pošiljatelj ne zna koji MX poslužitelji "
         "i TLS certifikat su očekivani, pa MTA-STS ne štiti.",
         "Poslužiti https://mta-sts.<domena>/.well-known/mta-sts.txt s "
         "valjanim certifikatom i tekstualnim sadržajem."),
        ("MTA-STS record exists, policy file not fetched",
         "Without the policy file the sender does not know which MX "
         "servers and TLS certificate to expect, so MTA-STS does not protect.",
         "Serve https://mta-sts.<domain>/.well-known/mta-sts.txt with "
         "a valid certificate and plain-text content.")),
    "mta_sts_ok": ("dobro", "mta_sts",
        ("MTA-STS enforce",
         "Pošiljatelji moraju dostavljati šifrirano na navedene MX "
         "poslužitelje, što sprječava downgrade i presretanje.",
         "Ništa; ažurirati policy pri promjeni MX poslužitelja."),
        ("MTA-STS enforce",
         "Senders must deliver encrypted to the listed MX servers, "
         "preventing downgrade and interception.",
         "Nothing; update the policy when MX servers change.")),
    "tls_rpt_nema": ("upozorenje", "tls_rpt",
        ("Nema TLS-RPT zapisa",
         "Bez TLS izvješća vlasnik ne saznaje kad dostava pošte pada "
         "zbog TLS grešaka ili napada na šifriranje.",
         "Objaviti _smtp._tls TXT zapis s rua adresom za izvješća."),
        ("No TLS-RPT record",
         "Without TLS reports the owner never learns when mail delivery "
         "fails due to TLS errors or encryption attacks.",
         "Publish a _smtp._tls TXT record with a rua reporting address.")),
    "tls_rpt_ok": ("dobro", "tls_rpt",
        ("TLS-RPT postavljen",
         "Pošiljatelji šalju izvješća o TLS dostavi, pa se problemi s "
         "šifriranjem vide na vrijeme.",
         "Ništa; pratiti izvješća."),
        ("TLS-RPT set up",
         "Senders report on TLS delivery, so encryption problems are "
         "seen in time.",
         "Nothing; monitor the reports.")),
    "dnssec_nema": ("upozorenje", "dnssec",
        ("DNSSEC nije uključen",
         "Bez DNSSEC potpisa odgovori DNS-a mogu se krivotvoriti "
         "(cache poisoning), pa i MX/SPF/DMARC zapisi mogu biti lažni.",
         "Uključiti DNSSEC kod registrara/DNS pružatelja i objaviti DS "
         "zapis u nadređenoj zoni."),
        ("DNSSEC is not enabled",
         "Without DNSSEC signatures DNS answers can be forged (cache "
         "poisoning), so even MX/SPF/DMARC records may be fake.",
         "Enable DNSSEC at the registrar/DNS provider and publish the "
         "DS record in the parent zone.")),
    "dnssec_ok": ("dobro", "dnssec",
        ("DNSSEC uključen",
         "DNS odgovori su kriptografski potpisani i mogu se provjeriti, "
         "što štiti i zapise sigurnosti pošte.",
         "Ništa; pratiti rotaciju ključeva kod pružatelja."),
        ("DNSSEC enabled",
         "DNS answers are cryptographically signed and verifiable, "
         "protecting the mail security records as well.",
         "Nothing; follow key rotation at the provider.")),
    "caa_nema": ("upozorenje", "caa",
        ("Nema CAA zapisa",
         "Bez CAA pravila svaki certifikacijski autoritet smije izdati "
         "certifikat za domenu, pa je rizik lažnog certifikata veći.",
         "Objaviti CAA zapis s ovlaštenim autoritetima (issue/issuewild) "
         "i iodef adresom za prijave."),
        ("No CAA records",
         "Without CAA rules any certificate authority may issue a "
         "certificate for the domain, raising the risk of a rogue certificate.",
         "Publish CAA records with authorised authorities "
         "(issue/issuewild) and an iodef reporting address.")),
    "caa_ok": ("dobro", "caa",
        ("CAA pravila postavljena: {x}",
         "Samo navedeni autoriteti smiju izdavati certifikate za "
         "domenu, što sužava prostor za lažne certifikate.",
         "Ništa; ažurirati pri promjeni autoriteta."),
        ("CAA rules set: {x}",
         "Only the listed authorities may issue certificates for the "
         "domain, narrowing the space for rogue certificates.",
         "Nothing; update when the authority changes.")),
    "bimi_ok": ("dobro", "bimi",
        ("BIMI zapis postavljen",
         "Uz DMARC enforce i VMC/CMC certifikat primatelji mogu "
         "prikazati logotip pošiljatelja uz poruku, što pomaže "
         "prepoznavanju legitimne pošte.",
         "Ništa; pratiti valjanost VMC/CMC certifikata."),
        ("BIMI record set up",
         "With DMARC enforce and a VMC/CMC certificate, receivers can "
         "show the sender logo next to the message, helping users "
         "recognise legitimate mail.",
         "Nothing; monitor VMC/CMC certificate validity.")),
}


def _tagovi(zapis):
    """Razloži zapis oblika v=...; p=reject; rua=mailto:... u dict."""
    rez = {}
    for dio in (zapis or "").split(";"):
        if "=" in dio:
            kljuc, vrijednost = dio.split("=", 1)
            rez[kljuc.strip().lower()] = vrijednost.strip()
    return rez


def _nalaz(kod, lang, x=""):
    razina, izvor, hr, en = NALAZI[kod]
    naslov, zasto, sto = (hr if lang == "hr" else en)
    return {"kod": kod, "razina": razina,
            "razina_tekst": RAZINE[razina][lang],
            "naslov": naslov.format(x=x), "zasto": zasto.format(x=x),
            "sto": sto.format(x=x), "izvor": IZVORI[izvor]}


def procjeni(domena, lang="hr"):
    """Ocjena DNS sigurnosti pošte iz polja statistike domene.

    Ulaz: dict s mx_records, spf_record, dmarc_record, dkim_selectors,
    mta_sts_record, mta_sts_policy, tls_rpt_record, bimi_record,
    caa_records, dnssec_enabled, mail_security_checked_at.
    """
    if not domena.get("mail_security_checked_at"):
        return {"ocjena": "nepoznato",
                "ocjena_tekst": OCJENE["nepoznato"][lang],
                "nalazi": [_nalaz("nema_mjerenja", lang)]}
    nalazi = []
    mx = domena.get("mx_records") or []
    null_mx = len(mx) == 1 and mx[0].split()[-1] in (".", "")
    if null_mx:
        nalazi.append(_nalaz("mx_null", lang))
    elif not mx:
        nalazi.append(_nalaz("mx_nema", lang))

    spf = (domena.get("spf_record") or "").strip()
    if not spf:
        nalazi.append(_nalaz("spf_nema", lang))
    else:
        mehanizmi = spf.lower().split()
        lookups = sum(1 for m in mehanizmi
                      if re.match(r"^[+\-~?]?(include|a|mx|ptr|exists)[:/]?"
                                  r"|redirect=", m))
        if "+all" in mehanizmi or "all" in mehanizmi:
            nalazi.append(_nalaz("spf_plus_all", lang))
        elif "-all" in mehanizmi:
            nalazi.append(_nalaz("spf_ok", lang))
        elif "~all" in mehanizmi:
            nalazi.append(_nalaz("spf_softfail", lang))
        else:
            nalazi.append(_nalaz("spf_neutral", lang,
                                 "?all" if "?all" in mehanizmi else "—"))
        if lookups > 10:
            nalazi.append(_nalaz("spf_lookup", lang, lookups))

    dkim = domena.get("dkim_selectors") or []
    if dkim:
        nalazi.append(_nalaz("dkim_ok", lang, ", ".join(dkim)))
    elif mx and not null_mx:
        nalazi.append(_nalaz("dkim_nema", lang))

    dmarc = (domena.get("dmarc_record") or "").strip()
    if not dmarc:
        nalazi.append(_nalaz("dmarc_nema", lang))
    else:
        tagovi = _tagovi(dmarc)
        politika = tagovi.get("p", "none").lower()
        kod = {"reject": "dmarc_reject", "quarantine": "dmarc_quarantine"}.get(
            politika, "dmarc_none")
        nalazi.append(_nalaz(kod, lang))
        pct = tagovi.get("pct")
        if pct and pct.isdigit() and int(pct) < 100:
            nalazi.append(_nalaz("dmarc_pct", lang, pct))
        if not tagovi.get("rua"):
            nalazi.append(_nalaz("dmarc_bez_rua", lang))

    if not domena.get("mta_sts_record"):
        if mx and not null_mx:
            nalazi.append(_nalaz("mta_sts_nema", lang))
    else:
        policy = domena.get("mta_sts_policy") or ""
        # policy je oblika "version: STSv1\nmode: enforce\nmx: ..."
        m = re.search(r"(?im)^mode:\s*(\w+)", policy)
        mode = m.group(1).lower() if m else ""
        if not policy:
            nalazi.append(_nalaz("mta_sts_bez_policy", lang))
        elif mode == "enforce":
            nalazi.append(_nalaz("mta_sts_ok", lang))
        else:
            nalazi.append(_nalaz("mta_sts_testing", lang))

    if domena.get("tls_rpt_record"):
        nalazi.append(_nalaz("tls_rpt_ok", lang))
    elif mx and not null_mx:
        nalazi.append(_nalaz("tls_rpt_nema", lang))

    nalazi.append(_nalaz("dnssec_ok" if domena.get("dnssec_enabled")
                         else "dnssec_nema", lang))
    caa = domena.get("caa_records") or []
    if caa:
        nalazi.append(_nalaz("caa_ok", lang, "; ".join(caa)))
    else:
        nalazi.append(_nalaz("caa_nema", lang))
    if domena.get("bimi_record"):
        nalazi.append(_nalaz("bimi_ok", lang))

    razine = Counter(n["razina"] for n in nalazi)
    if razine["kriticno"]:
        ocjena = "slaba"
    elif razine["upozorenje"]:
        ocjena = "djelomicna"
    else:
        ocjena = "dobra"
    return {"ocjena": ocjena, "ocjena_tekst": OCJENE[ocjena][lang],
            "nalazi": nalazi}


def agregat(redovi, lang="hr"):
    """Agregat za javni dio i nadzornu ploču: ocjene + slabe točke
    (samo brojevi, bez naziva domena)."""
    ocjene = Counter()
    slabe = Counter()
    for red in redovi:
        p = procjeni(red, lang)
        ocjene[p["ocjena"]] += 1
        for n in p["nalazi"]:
            if n["razina"] in ("kriticno", "upozorenje"):
                slabe[n["kod"]] += 1
    return {"mjereno": len(redovi),
            "ocjene": {k: ocjene.get(k, 0) for k in OCJENE if ocjene.get(k)},
            "slabe_tocke": [{"kod": kod, "n": broj}
                            for kod, broj in slabe.most_common()]}


def naslov_kriterija(kod, lang="hr"):
    hr_en = NALAZI[kod][2 if lang == "hr" else 3]
    return hr_en[0].format(x="")
