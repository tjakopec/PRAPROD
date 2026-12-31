"""Šifrarnik vrsta W3C grešaka (ADR 0095).

Svaka greška validatora (vnu) pripada jednoj vrsti u tablici
``w3c_error_type``. Poruka se normalizira u predložak (navedeni
dijelovi, brojevi i kodne točke zamjenjuju se oznakom …), pa se
tisuće konkretnih poruka svodi na nekoliko stotina vrsta. Svaka
vrsta ima naziv, opis kada se greška događa i najčešće rješenje,
na hrvatskom i engleskom — edukativna komponenta projekta: zasad
unutar sustava (s nazivima domena), kasnije javno bez naziva domena.

Nova vrsta na koju sustav naiđe upisuje se automatski; ako za nju
još nema ručno pisanog opisa, dobiva općenit opis i status
``ceka-opis`` pa se opis dopuni u Šifrarnicima.
"""
import hashlib
import re

# (podniz predloška, naziv hr, naziv en, opis hr, opis en,
#  rješenje hr, rješenje en) — redoslijed je važan, prvi pogodak.
POZNATE = [
    ("Malformed byte sequence",
     "Neispravan slijed bajtova u dokumentu",
     "Malformed byte sequence in the document",
     "Događa se kad sadržaj stranice nije valjan UTF-8: najčešće je "
     "stranica spremljena u drugom kodiranju (npr. windows-1250) bez "
     "ispravne deklaracije, ili se binarni sadržaj (datoteka, slika) "
     "poslužuje kao HTML.",
     "Occurs when the page content is not valid UTF-8: usually the "
     "page is saved in another encoding (e.g. windows-1250) without a "
     "correct declaration, or binary content (a file, an image) is "
     "served as HTML.",
     "Spremiti stranicu kao UTF-8 i deklarirati <meta charset=\"utf-8\">; "
     "binarne datoteke posluživati s ispravnim Content-Type zaglavljem.",
     "Save the page as UTF-8 and declare <meta charset=\"utf-8\">; "
     "serve binary files with the correct Content-Type header."),
    ("Forbidden code point",
     "Zabranjeni upravljački znak u dokumentu",
     "Forbidden control character in the document",
     "U dokumentu se nalaze upravljački znakovi (U+0000–U+001F) koji u "
     "HTML-u nisu dopušteni; obično dolaze iz binarnog sadržaja ili "
     "kopiranja iz drugih programa.",
     "The document contains control characters (U+0000–U+001F) that are "
     "not allowed in HTML; they usually come from binary content or "
     "copying from other programs.",
     "Ukloniti upravljačke znakove iz izvora; provjeriti da se binarni "
     "sadržaj ne poslužuje kao HTML.",
     "Remove the control characters from the source; check that binary "
     "content is not served as HTML."),
    ("Saw U+",
     "Nul-znak u dokumentu",
     "Null character in the document",
     "U toku dokumenta pojavio se nul-znak (U+0000), što upućuje na "
     "binarni sadržaj poslužen kao HTML.",
     "A null character (U+0000) appeared in the document stream, "
     "indicating binary content served as HTML.",
     "Posluživati datoteku s ispravnim Content-Type zaglavljem, ne kao "
     "HTML stranicu.",
     "Serve the file with the correct Content-Type header, not as an "
     "HTML page."),
    ("not mappable to XML",
     "Dokument se ne može preslikati u XML 1.0",
     "Document is not mappable to XML 1.0",
     "Dokument sadrži znakove koji nisu legalni u XML-u 1.0 (npr. "
     "prijelom stranice U+000C).",
     "The document contains characters that are not legal in XML 1.0 "
     "(e.g. form feed U+000C).",
     "Ukloniti nedopuštene znakove iz sadržaja.",
     "Remove the illegal characters from the content."),
    ("Trailing slash on void elements",
     "Kosa crta na praznim elementima",
     "Trailing slash on void elements",
     "Prazni elementi (img, br, meta, link, input…) napisani su s "
     "kosom crtom na kraju (<br/>); u HTML-u to nema učinka i može "
     "zbuniti čitanje atributa bez navodnika.",
     "Void elements (img, br, meta, link, input…) are written with a "
     "trailing slash (<br/>); in HTML this has no effect and can "
     "interact badly with unquoted attribute values.",
     "Pisati prazne elemente bez kose crte: <br>, <img …>.",
     "Write void elements without the trailing slash: <br>, <img …>."),
    ("not allowed outside",
     "CSS pravilo izvan dopuštenog konteksta",
     "CSS rule outside an allowed context",
     "CSS pravilo nalazi se na mjestu gdje nije dopušteno, npr. "
     "pravilo stila unutar @media bloka u elementu style ili obrnuto; "
     "često nastaje spajanjem više stilskih listova.",
     "A CSS rule appears where it is not allowed, e.g. a style rule "
     "inside an @media block in a style element or vice versa; often "
     "caused by merging several style sheets.",
     "Premjestiti pravilo u ispravan kontekst ili ga izdvojiti u "
     "zasebnu CSS datoteku.",
     "Move the rule into the correct context or into a separate CSS "
     "file."),
    ("Attribute “…” not allowed on element",
     "Atribut nije dopušten na elementu",
     "Attribute not allowed on the element",
     "Element nosi atribut koji za njega u HTML-u nije definiran "
     "(npr. width na elementu table ili align na odlomku); preglednici "
     "ga ignoriraju ili tumače svaki na svoj način.",
     "The element carries an attribute that HTML does not define for "
     "it (e.g. width on a table or align on a paragraph); browsers "
     "ignore it or interpret it inconsistently.",
     "Ukloniti atribut i izgled riješiti CSS-om, ili upotrijebiti "
     "element na kojem je atribut dopušten.",
     "Remove the attribute and handle presentation with CSS, or use "
     "an element on which the attribute is allowed."),
    ("is unnecessary for JavaScript resources",
     "Nepotreban atribut type na skripti",
     "Unnecessary type attribute on a script",
     "Element script ima atribut type=\"text/javascript\"; u HTML5 "
     "JavaScript je zadani jezik pa atribut nije potreban.",
     "The script element has a type=\"text/javascript\" attribute; in "
     "HTML5 JavaScript is the default, so the attribute is not needed.",
     "Ukloniti atribut type s elementa script.",
     "Remove the type attribute from the script element."),
    ("attribute for the “…” element is not needed",
     "Nepotreban atribut type na elementu style",
     "Unnecessary type attribute on the style element",
     "Element style ima atribut type=\"text/css\"; u HTML5 CSS je "
     "zadani jezik stilova pa atribut nije potreban.",
     "The style element has a type=\"text/css\" attribute; in HTML5 "
     "CSS is the default style language, so the attribute is not "
     "needed.",
     "Ukloniti atribut type s elementa style.",
     "Remove the type attribute from the style element."),
    ("Parse Error",
     "CSS se ne može raščlaniti",
     "CSS parse error",
     "CSS sadrži sintaksnu grešku (nedostaje zagrada, dvotočka ili "
     "točka-zarez, nepoznat zapis) pa preglednik preskače pravilo ili "
     "dio stilskog lista.",
     "The CSS contains a syntax error (a missing brace, colon or "
     "semicolon, an unknown notation), so the browser skips the rule "
     "or part of the style sheet.",
     "Provjeriti CSS oko navedenog retka i ispraviti sintaksu; "
     "vrijednosti pisati prema CSS specifikaciji.",
     "Check the CSS around the reported line and fix the syntax; "
     "write values according to the CSS specification."),
    ("must have an “…” attribute, except under certain conditions",
     "Slika bez alternativnog teksta (alt)",
     "Image without alternative text (alt)",
     "Element img nema atribut alt, pa čitači zaslona i tražilice ne "
     "znaju što slika prikazuje; to je i greška pristupačnosti.",
     "The img element has no alt attribute, so screen readers and "
     "search engines do not know what the image shows; this is also "
     "an accessibility error.",
     "Dodati smislen alt tekst; za ukrasne slike alt=\"\".",
     "Add meaningful alt text; use alt=\"\" for decorative images."),
    ("Section lacks heading",
     "Odjeljak bez naslova",
     "Section without a heading",
     "Element section nema naslov (h2–h6), pa struktura dokumenta "
     "nije jasna ni čitateljima ni pomoćnim tehnologijama.",
     "The section element has no heading (h2–h6), so the document "
     "structure is unclear to readers and assistive technologies.",
     "Dodati naslov odjeljku ili umjesto section upotrijebiti div ako "
     "naslov nije primjeren.",
     "Add a heading to the section, or use a div instead of section "
     "if a heading is not appropriate."),
    ("Article lacks heading",
     "Članak bez naslova",
     "Article without a heading",
     "Element article nema naslov (h2–h6), pa nije jasno što članak "
     "sadrži.",
     "The article element has no heading (h2–h6), so it is unclear "
     "what the article contains.",
     "Dodati naslov članku.",
     "Add a heading to the article."),
    ("Duplicate ID",
     "Duplicirani identifikator (id)",
     "Duplicate ID",
     "Isti id pojavljuje se na više elemenata; id mora biti "
     "jedinstven u dokumentu, inače poveznice, CSS i JavaScript "
     "pogađaju krivi element.",
     "The same id appears on several elements; an id must be unique "
     "in the document, otherwise links, CSS and JavaScript target "
     "the wrong element.",
     "Svaki id upotrijebiti samo jednom; za ponovljene stilove "
     "koristiti klasu (class).",
     "Use each id only once; use a class for repeated styles."),
    ("first occurrence of ID",
     "Prva pojava dupliciranog id-a",
     "First occurrence of a duplicate ID",
     "Ovo je mjesto prve pojave id-a koji se u dokumentu ponavlja; "
     "greška je na kasnijim pojavama.",
     "This is the location of the first occurrence of an id that is "
     "repeated in the document; the error is at the later occurrences.",
     "Preimenovati ponovljene id-ove da svaki bude jedinstven.",
     "Rename the repeated ids so that each one is unique."),
    ("numeric character reference expanded to carriage return",
     "Numerička referenca znaka za povratak kolica",
     "Numeric character reference for carriage return",
     "U tekstu se nalazi &#13; (povratak kolica), što u HTML-u nije "
     "dopušteno; obično dolazi iz Windows prijeloma redaka u sadržaju "
     "iz baze.",
     "The text contains &#13; (carriage return), which is not allowed "
     "in HTML; it usually comes from Windows line breaks in database "
     "content.",
     "Ukloniti &#13; iz sadržaja; prijelome redaka pisati kao običan "
     "novi redak ili <br>.",
     "Remove &#13; from the content; write line breaks as a plain "
     "newline or <br>."),
    ("is not a “…” value",
     "Neispravna vrijednost CSS svojstva",
     "Invalid CSS property value",
     "Vrijednost CSS svojstva nije u obliku koji specifikacija "
     "dopušta (npr. boja bez #, duljina bez jedinice), pa preglednik "
     "deklaraciju odbacuje.",
     "The CSS property value is not in a form the specification "
     "allows (e.g. a colour without #, a length without a unit), so "
     "the browser drops the declaration.",
     "Napisati vrijednost prema specifikaciji svojstva (jedinica, "
     "format boje, dopuštene ključne riječi).",
     "Write the value according to the property specification (unit, "
     "colour format, allowed keywords)."),
    ("must have “…”",
     "Dijete izbornika bez odgovarajuće uloge (role)",
     "Menu child without the required role",
     "Element unutar role=menu/menubar nema ulogu menuitem, group i "
     "slično, pa pomoćne tehnologije izbornik ne mogu ispravno "
     "prikazati.",
     "An element inside role=menu/menubar lacks a menuitem, group or "
     "similar role, so assistive technologies cannot present the "
     "menu correctly.",
     "Dodati odgovarajuću ulogu djeci izbornika ili ukloniti "
     "role=menu ako nije riječ o pravom izborniku aplikacije.",
     "Add the appropriate role to the menu children, or remove "
     "role=menu if it is not a real application menu."),
    ("not allowed as child of element",
     "Element nije dopušten kao dijete",
     "Element not allowed as a child",
     "Element je ugniježđen u roditelja u kojem nije dopušten (npr. "
     "div unutar p ili li izvan ul/ol); preglednik sam premješta "
     "sadržaj pa izgled može biti neočekivan.",
     "The element is nested inside a parent where it is not allowed "
     "(e.g. a div inside a p, or an li outside ul/ol); the browser "
     "rearranges the content itself, so the layout may be unexpected.",
     "Preurediti gniježđenje prema modelu sadržaja elemenata "
     "(npr. zatvoriti p prije div, li staviti u ul/ol).",
     "Rearrange the nesting according to the elements' content "
     "models (e.g. close the p before the div, put li inside ul/ol)."),
    ("is missing one or more of the following attributes",
     "Elementu nedostaje obavezni atribut",
     "Element is missing a required attribute",
     "Element nema obavezni atribut (npr. img bez src/srcset), pa ne "
     "može raditi kako je zamišljeno.",
     "The element lacks a required attribute (e.g. an img without "
     "src/srcset), so it cannot work as intended.",
     "Dodati nedostajući atribut ili ukloniti element.",
     "Add the missing attribute or remove the element."),
    ("Duplicate attribute",
     "Duplicirani atribut",
     "Duplicate attribute",
     "Isti atribut naveden je dvaput na istom elementu; preglednik "
     "uzima prvi, ostali se ignoriraju.",
     "The same attribute is given twice on the same element; the "
     "browser takes the first and ignores the rest.",
     "Ostaviti samo jednu pojavu atributa, s ispravnom vrijednošću.",
     "Keep only one occurrence of the attribute, with the correct "
     "value."),
    ("is obsolete",
     "Zastarjeli atribut ili element",
     "Obsolete attribute or element",
     "Upotrijebljen je atribut ili element iz starih verzija HTML-a "
     "(npr. align, border, font) koji HTML5 više ne podržava.",
     "An attribute or element from old HTML versions is used (e.g. "
     "align, border, font) that HTML5 no longer supports.",
     "Izgled riješiti CSS-om umjesto zastarjelim atributima.",
     "Handle presentation with CSS instead of obsolete attributes."),
    ("can be a “unit”",
     "Broj bez jedinice u CSS-u",
     "Number without a unit in CSS",
     "Duljina u CSS-u napisana je bez jedinice (npr. width: 100); "
     "samo nula smije biti bez jedinice.",
     "A CSS length is written without a unit (e.g. width: 100); only "
     "zero may omit the unit.",
     "Dodati jedinicu: px, em, rem, % i slično.",
     "Add a unit: px, em, rem, % and the like."),
    ("Unrecognized at-rule",
     "Nepoznato CSS at-pravilo",
     "Unrecognized CSS at-rule",
     "CSS sadrži at-pravilo (@…) koje validator ne poznaje — "
     "nestandardno, zastarjelo ili pogrešno napisano.",
     "The CSS contains an at-rule (@…) that the validator does not "
     "recognise — non-standard, obsolete or misspelled.",
     "Ukloniti at-pravilo ili ga zamijeniti standardnim ekvivalentom.",
     "Remove the at-rule or replace it with the standard equivalent."),
    ("Expected a digit but saw",
     "Vrijednost atributa nije broj",
     "Attribute value is not a number",
     "Atribut koji očekuje broj (npr. width, height) sadrži tekst "
     "ili jedinicu (npr. \"100px\").",
     "An attribute that expects a number (e.g. width, height) "
     "contains text or a unit (e.g. \"100px\").",
     "Upisati samo broj, bez jedinice; dimenzije po potrebi zadati "
     "CSS-om.",
     "Enter only the number, without a unit; set dimensions with CSS "
     "if needed."),
    ("Illegal character in path segment",
     "Nedopušten znak u adresi (URL)",
     "Illegal character in the address (URL)",
     "Adresa sadrži razmak ili drugi nedopušten znak; takve poveznice "
     "mogu puknuti u nekim preglednicima i alatima.",
     "The address contains a space or another illegal character; "
     "such links may break in some browsers and tools.",
     "Razmake zamijeniti s %20 ili crticom, a ostale znakove "
     "kodirati prema URL pravilima.",
     "Replace spaces with %20 or a hyphen, and encode other "
     "characters according to URL rules."),
    ("role is unnecessary for element",
     "Nepotrebna uloga (role)",
     "Unnecessary role",
     "Elementu je dodana uloga koju on već ima po svojoj prirodi "
     "(npr. role=\"button\" na elementu button).",
     "The element has a role that it already has by its nature "
     "(e.g. role=\"button\" on a button element).",
     "Ukloniti nepotrebni atribut role.",
     "Remove the unnecessary role attribute."),
    ("Probable cause: Unescaped",
     "Neizbjegnuti znak < u tekstu",
     "Unescaped < character in text",
     "U tekstu se nalazi znak < koji nije početak oznake; preglednik "
     "ga pokušava čitati kao element.",
     "The text contains a < character that does not start a tag; the "
     "browser tries to read it as an element.",
     "Znak < u tekstu pisati kao &lt;.",
     "Write the < character in text as &lt;."),
    ("Too many values or values are not recognized",
     "Previše vrijednosti CSS svojstva",
     "Too many CSS property values",
     "CSS svojstvu dano je više vrijednosti nego što ih prima, ili "
     "vrijednosti nisu prepoznate.",
     "The CSS property is given more values than it accepts, or the "
     "values are not recognised.",
     "Provjeriti koliko vrijednosti svojstvo prima i ispraviti zapis.",
     "Check how many values the property accepts and fix the "
     "notation."),
    ("must not be specified on any",
     "Atribut na nedopuštenom elementu",
     "Attribute on an element where it is not allowed",
     "Atribut (npr. role ili aria-*) naveden je na elementu na kojem "
     "nije dopušten uz zadanu vrijednost.",
     "An attribute (e.g. role or aria-*) is specified on an element "
     "where it is not allowed with the given value.",
     "Ukloniti atribut ili promijeniti element/ulogu prema ARIA "
     "pravilima.",
     "Remove the attribute or change the element/role according to "
     "the ARIA rules."),
    ("must not appear as a descendant",
     "Element na nedopuštenom mjestu u strukturi",
     "Element in a place where it must not appear",
     "Element se nalazi unutar drugog elementa u kojem ne smije biti "
     "(npr. a unutar a, button unutar button, form unutar form).",
     "The element appears inside another element where it must not "
     "be (e.g. a inside a, button inside button, form inside form).",
     "Preurediti strukturu da se interaktivni elementi ne "
     "ugniježđuju jedan u drugi.",
     "Rearrange the structure so interactive elements are not nested "
     "inside each other."),
    ("Unclosed element",
     "Nezatvoreni element",
     "Unclosed element",
     "Element je otvoren, ali nije zatvoren do kraja dokumenta ili "
     "roditelja; preglednik ga zatvara sam, često na krivom mjestu.",
     "The element is opened but not closed before the end of the "
     "document or its parent; the browser closes it itself, often in "
     "the wrong place.",
     "Dodati završnu oznaku elementa na ispravnom mjestu.",
     "Add the element's end tag in the correct place."),
    ("width descriptor",
     "srcset bez atributa sizes",
     "srcset without the sizes attribute",
     "Slika ima srcset s opisnicima širine (npr. 800w), ali nema "
     "atribut sizes, pa preglednik ne zna koju sliku odabrati.",
     "The image has a srcset with width descriptors (e.g. 800w) but "
     "no sizes attribute, so the browser does not know which image "
     "to choose.",
     "Dodati atribut sizes koji opisuje širinu prikaza slike.",
     "Add a sizes attribute describing the displayed image width."),
    ("Stray end tag",
     "Suvišna završna oznaka",
     "Stray end tag",
     "Završna oznaka nema odgovarajuću početnu oznaku (element je već "
     "zatvoren ili nikad nije otvoren).",
     "The end tag has no matching start tag (the element was already "
     "closed or never opened).",
     "Ukloniti suvišnu završnu oznaku ili dodati nedostajuću početnu.",
     "Remove the stray end tag or add the missing start tag."),
    ("seen, but there were open elements",
     "Završna oznaka uz još otvorene elemente",
     "End tag while elements are still open",
     "Roditelj je zatvoren dok su djeca još otvorena; gniježđenje "
     "elemenata nije ispravno zatvoreno.",
     "The parent is closed while children are still open; the "
     "element nesting is not closed correctly.",
     "Zatvoriti unutarnje elemente prije roditelja, obrnutim "
     "redoslijedom od otvaranja.",
     "Close the inner elements before the parent, in reverse order "
     "of opening."),
    ("Empty heading",
     "Prazan naslov",
     "Empty heading",
     "Naslov (h1–h6) nema tekst; čitači zaslona najavljuju prazan "
     "naslov.",
     "The heading (h1–h6) has no text; screen readers announce an "
     "empty heading.",
     "Upisati tekst naslova ili ukloniti prazan element.",
     "Enter the heading text or remove the empty element."),
    ("computed heading level of 1",
     "Dokument bez naslova prve razine (h1)",
     "Document without a level-one heading (h1)",
     "Dokument ima naslove, ali nijedan nije prve razine (h1), pa "
     "glavna tema stranice nije označena.",
     "The document has headings but none of them is level one (h1), "
     "so the main topic of the page is not marked.",
     "Glavni naslov stranice označiti kao h1.",
     "Mark the main page heading as h1."),
    ("is never allowed on the",
     "Atribut nikad nije dopušten na elementu",
     "Attribute never allowed on the element",
     "Atribut se na ovom elementu nikad ne smije pojaviti (npr. "
     "alt na elementu div).",
     "The attribute must never appear on this element (e.g. alt on a "
     "div element).",
     "Ukloniti atribut s elementa.",
     "Remove the attribute from the element."),
    ("not a property of any item",
     "itemprop bez itemscope",
     "itemprop without itemscope",
     "Atribut itemprop naveden je, ali element nije dio nijedne "
     "stavke (nema roditelja s itemscope), pa mikropodaci ne rade.",
     "The itemprop attribute is specified but the element is not "
     "part of any item (no ancestor with itemscope), so the "
     "microdata does not work.",
     "Dodati itemscope (i itemtype) roditelju ili ukloniti itemprop.",
     "Add itemscope (and itemtype) to an ancestor or remove "
     "itemprop."),
    ("Browsing context name must be at least one character",
     "Prazan atribut target",
     "Empty target attribute",
     "Atribut target je prazan; ime konteksta pregledavanja mora "
     "imati barem jedan znak.",
     "The target attribute is empty; a browsing context name must "
     "have at least one character.",
     "Upisati vrijednost (npr. _blank) ili ukloniti atribut target.",
     "Enter a value (e.g. _blank) or remove the target attribute."),
    ("Unknown dimension",
     "Nepoznata jedinica u CSS-u",
     "Unknown unit in CSS",
     "CSS vrijednost koristi jedinicu koju specifikacija ne poznaje "
     "(npr. 10pix umjesto 10px).",
     "The CSS value uses a unit the specification does not know "
     "(e.g. 10pix instead of 10px).",
     "Upotrijebiti standardnu jedinicu (px, em, rem, %, vh…).",
     "Use a standard unit (px, em, rem, %, vh…)."),
    ("Quote “…” in attribute name",
     "Navodnik u nazivu atributa",
     "Quote in an attribute name",
     "U nazivu atributa pojavio se navodnik, što obično znači da "
     "negdje ranije nedostaje završni navodnik vrijednosti.",
     "A quote appeared in an attribute name, which usually means a "
     "closing quote of a value is missing somewhere earlier.",
     "Provjeriti navodnike atributa u elementu i zatvoriti vrijednost.",
     "Check the attribute quotes in the element and close the value."),
    ("Deprecated media feature",
     "Zastarjela značajka medijskog upita",
     "Deprecated media feature",
     "Medijski upit koristi zastarjelu značajku (npr. "
     "min-device-width) umjesto suvremene (min-width).",
     "The media query uses a deprecated feature (e.g. "
     "min-device-width) instead of the modern one (min-width).",
     "Zamijeniti značajku suvremenim ekvivalentom prema Media "
     "Queries specifikaciji.",
     "Replace the feature with the modern equivalent according to "
     "the Media Queries specification."),
    ("Property “…” doesn't exist",
     "Nepoznato CSS svojstvo",
     "Unknown CSS property",
     "CSS svojstvo ne postoji u specifikaciji — pogrešno napisano, "
     "zastarjelo ili izmišljeno; preglednik ga ignorira.",
     "The CSS property does not exist in the specification — "
     "misspelled, obsolete or invented; the browser ignores it.",
     "Ispraviti naziv svojstva prema specifikaciji ili ukloniti "
     "deklaraciju.",
     "Correct the property name according to the specification or "
     "remove the declaration."),
    ("must be the first child of its parent",
     "Element mora biti prvo dijete roditelja",
     "Element must be the first child of its parent",
     "Element (npr. title u head, figcaption u figure, summary u "
     "details) nije prvo dijete svog roditelja.",
     "The element (e.g. title in head, figcaption in figure, summary "
     "in details) is not the first child of its parent.",
     "Premjestiti element na početak roditelja.",
     "Move the element to the beginning of its parent."),
]

OPCENITO = (
    "Greška valjanosti koju je prijavio W3C validator (Nu Html "
    "Checker). Poruka validatora navedena je kao predložak vrste; "
    "konkretna mjesta vide se na stranici.",
    "A validity error reported by the W3C validator (Nu Html "
    "Checker). The validator message is given as the type template; "
    "the concrete locations are shown on the page.",
    "Ispraviti označeno mjesto prema HTML/CSS specifikaciji; nakon "
    "ispravka ponovno provjeriti stranicu validatorom.",
    "Fix the marked location according to the HTML/CSS "
    "specification; after fixing, check the page with the validator "
    "again.",
)


def normaliziraj_poruku(poruka):
    """Poruka validatora -> predložak vrste greške."""
    tekst = " ".join((poruka or "").split())
    tekst = re.sub(r"“[^”]*”", "“…”", tekst)
    tekst = re.sub(r"U\+[0-9A-Fa-f]{4,6}", "U+…", tekst)
    tekst = re.sub(r"\b\d+\b", "#", tekst)
    return tekst


def kod_vrste(kind, tip, predlozak):
    """Stabilan kod vrste: vrsta-tip-slug-hash predloška."""
    slug = re.sub(r"[^a-z0-9]+", "-",
                  predlozak.lower().replace("…", " "))[:48].strip("-")
    otisak = hashlib.sha1(
        f"{kind}|{tip}|{predlozak}".encode("utf-8")).hexdigest()[:8]
    return f"{kind}-{tip}-{slug}-{otisak}"[:120]


def opis_vrste(predlozak):
    """(naziv_hr, naziv_en, opis_hr, opis_en, rjesenje_hr,
    rjesenje_en, status_opisa) za predložak poruke."""
    for podniz, naziv_hr, naziv_en, opis_hr, opis_en, rj_hr, rj_en \
            in POZNATE:
        if podniz in predlozak:
            return (naziv_hr, naziv_en, opis_hr, opis_en, rj_hr, rj_en,
                    "potpun")
    naziv = predlozak[:120]
    return (naziv, naziv, OPCENITO[0], OPCENITO[1], OPCENITO[2],
            OPCENITO[3], "ceka-opis")


def osiguraj_vrstu(conn, kind, tip, poruka):
    """Upisuje vrstu greške u šifrarnik ako je nova i vraća njezin
    id. Ručno dopunjeni opisi u šifrarniku ne prepisuju se."""
    predlozak = normaliziraj_poruku(poruka)
    kod = kod_vrste(kind, tip, predlozak)
    naziv_hr, naziv_en, opis_hr, opis_en, rj_hr, rj_en, status = \
        opis_vrste(predlozak)
    red = conn.execute(
        "INSERT INTO w3c_error_type (code, kind, type, "
        "message_template, name_hr, name_en, description_hr, "
        "description_en, solution_hr, solution_en, description_status) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
        "ON CONFLICT (code) DO UPDATE SET "
        "last_seen_at = CURRENT_TIMESTAMP RETURNING id",
        (kod, kind, tip, predlozak, naziv_hr, naziv_en, opis_hr,
         opis_en, rj_hr, rj_en, status)).fetchone()
    return red[0]
