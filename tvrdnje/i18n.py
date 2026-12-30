"""Višejezičnost informacijskog sustava: hrvatski i engleski od početka.

Jezik se bira prekidačem (HR | EN), sprema u kolačić `jezik` i vrijedi za
sučelje, poruke i izvoze; EU logotip prati jezik (HR/EN varijanta).
Sve nove oznake idu kroz ovaj rječnik — ključ postoji na oba jezika.
"""
JEZICI = ("hr", "en")
ZADANI = "hr"

PRIJEVODI = {
    "podlogo": {"hr": "Potvrda tvrdnji o .hr domeni",
                "en": "Confirming claims about the .hr domain"},
    "pretraga": {"hr": "Pretražite tvrdnje, domene, dokaze…",
                 "en": "Search claims, domains, evidence…"},
    "pretraga_oznaka": {"hr": "Pretraga tvrdnji", "en": "Search claims"},
    "obradeno": {"hr": "obrađeno", "en": "processed"},
    "odjava": {"hr": "Odjava", "en": "Log out"},
    "admin": {"hr": "admin", "en": "admin"},
    "projekt": {"hr": "Projekt 581-UNIOS-66<br>Praćenje i analiza promjena<br>na .hr domeni",
                "en": "Project 581-UNIOS-66<br>Tracking and analysing changes<br>on the .hr domain"},
    "prijava_naslov": {"hr": "Prijava — PRAPROD", "en": "Log in — PRAPROD"},
    "prijava_opis": {
        "hr": "Potvrda tvrdnji o .hr domeni za stručnjake projekta. Svaki "
              "stručnjak ima svoj paket tvrdnji po području. Prijavite se "
              "AAI@EduHr identitetom ili kodom koji ste dobili od voditelja projekta.",
        "en": "Confirming claims about the .hr domain for project experts. "
              "Each expert has their own claim package by area. Log in with "
              "your AAI@EduHr identity or the code from the project lead."},
    "prijava_aai": {"hr": "Prijava preko AAI@EduHr",
                    "en": "Log in via AAI@EduHr"},
    "ili_kodom": {"hr": "ili kodom za pristup:", "en": "or with an access code:"},
    "vas_kod": {"hr": "Vaš kod za pristup", "en": "Your access code"},
    "prijava_gumb": {"hr": "Prijava", "en": "Log in"},
    "kod_pomoc": {
        "hr": "Kod ste dobili od voditelja projekta. Ako ga nemate ili ne "
              "radi, javite se voditelju.",
        "en": "You received the code from the project lead. If you do not "
              "have it or it does not work, contact the project lead."},
    "javni_pregled": {"hr": "Javni pregled .hr domene (bez prijave)",
                      "en": "Public overview of the .hr domain (no login)"},
    "glavni_izbornik": {"hr": "Glavni izbornik", "en": "Main menu"},
    "jezik": {"hr": "Jezik", "en": "Language"},
    # navigacija
    "nav_nadzorna": {"hr": "Nadzorna ploča", "en": "Dashboard"},
    "nav_tvrdnje": {"hr": "Tvrdnje", "en": "Claims"},
    "nav_pobiranje": {"hr": "Pobiranje", "en": "Crawling"},
    "nav_promjene": {"hr": "Promjene", "en": "Changes"},
    "nav_statistika": {"hr": "Statistika", "en": "Statistics"},
    "nav_izvoz": {"hr": "Izvoz podataka", "en": "Export data"},
    "nav_valovi": {"hr": "Valovi pobiranja", "en": "Crawling waves"},
    "nav_domene": {"hr": "Domene", "en": "Domains"},
    "nav_red": {"hr": "Red poslova", "en": "Job queue"},
    "nav_stranice": {"hr": "Stranice", "en": "Pages"},
    "nav_dokumenti": {"hr": "Dokumenti", "en": "Documents"},
    "nav_posluzitelj": {"hr": "Poslužitelj", "en": "Server"},
    "nav_sifrarnici": {"hr": "Šifrarnici", "en": "Code lists"},
    "nav_w3c": {"hr": "W3C valjanost", "en": "W3C validity"},
    "nav_postkvantna": {"hr": "Postkvantna spremnost",
                        "en": "Post-quantum readiness"},
    "pq_naslov": {"hr": "Spremnost servera domena za postkvantnu kriptografiju",
                  "en": "Domain server readiness for post-quantum cryptography"},
    "pq_spremne": {"hr": "postkvantno spremne domene",
                   "en": "post-quantum ready domains"},
    "pq_podrzano": {"hr": "Podržano", "en": "Supported"},
    "pq_nije": {"hr": "Nije podržano", "en": "Not supported"},
    "certifikat": {"hr": "Certifikat", "en": "Certificate"},
    "w3c_naslov": {"hr": "W3C provjera valjanosti stranica",
                   "en": "W3C page validity check"},
    "w3c_valjane": {"hr": "valjane stranice", "en": "valid pages"},
    "w3c_greske": {"hr": "greške", "en": "errors"},
    "w3c_upozorenja": {"hr": "upozorenja", "en": "warnings"},
    "vrsta": {"hr": "Vrsta", "en": "Kind"},
    "tip": {"hr": "Tip", "en": "Type"},
    "poruka": {"hr": "Poruka", "en": "Message"},
    "redak_stupac": {"hr": "Redak/stupac", "en": "Line/column"},
    "sve": {"hr": "Sve", "en": "All"},
    # statusi (red poslova / valovi)
    "status_queued": {"hr": "U redu", "en": "Queued"},
    "status_running": {"hr": "U tijeku", "en": "Running"},
    "status_paused": {"hr": "Pauzirano", "en": "Paused"},
    "status_done": {"hr": "Gotovo", "en": "Done"},
    "status_failed": {"hr": "Palo", "en": "Failed"},
    "status_cancelled": {"hr": "Otkazano", "en": "Cancelled"},
    "status_blocked_robots": {"hr": "Blokirano (robots.txt)",
                              "en": "Blocked (robots.txt)"},
    "status_skipped": {"hr": "Preskočeno", "en": "Skipped"},
    "status_draft": {"hr": "Nacrt", "en": "Draft"},
    "status_active": {"hr": "Aktivno", "en": "Active"},
    # odluke stručnjaka
    "odluka_tocno": {"hr": "Točno", "en": "Correct"},
    "odluka_netocno": {"hr": "Netočno", "en": "Incorrect"},
    "odluka_ispravak": {"hr": "Ispravak", "en": "Correction"},

    # upravljanje (korak 6)
    "nav_rag": {"hr": "RAG pretraga", "en": "RAG search"},
    "nav_nove_domene": {"hr": "Nove domene", "en": "New domains"},
    "upravljanje": {"hr": "Upravljanje", "en": "Management"},
    "samo_admin": {"hr": "Upravljački ekrani dostupni su samo voditelju projekta.",
                   "en": "Management screens are available to the project lead only."},
    "novi_val": {"hr": "Novi val", "en": "New wave"},
    "naziv": {"hr": "Naziv", "en": "Name"},
    "razine": {"hr": "Razine", "en": "Levels"},
    "opis": {"hr": "Opis", "en": "Description"},
    "stvori": {"hr": "Stvori", "en": "Create"},
    "pokreni": {"hr": "Pokreni", "en": "Start"},
    "pauziraj": {"hr": "Pauziraj", "en": "Pause"},
    "zavrsi": {"hr": "Završi", "en": "Finish"},
    "poslovi": {"hr": "Poslovi", "en": "Jobs"},
    "uvoz_domena": {"hr": "Uvoz domena (jedna po retku)", "en": "Import domains (one per line)"},
    "uvezi": {"hr": "Uvezi", "en": "Import"},
    "kategorija": {"hr": "Kategorija", "en": "Category"},
    "izvor": {"hr": "Izvor", "en": "Source"},
    "prioritet": {"hr": "Prioritet", "en": "Priority"},
    "status": {"hr": "Status", "en": "Status"},
    "val": {"hr": "Val", "en": "Wave"},
    "domena": {"hr": "Domena", "en": "Domain"},
    "akcije": {"hr": "Akcije", "en": "Actions"},
    "nastavi": {"hr": "Nastavi", "en": "Resume"},
    "otkazi": {"hr": "Otkaži", "en": "Cancel"},
    "preskoci": {"hr": "Preskoči", "en": "Skip"},
    "spremi": {"hr": "Spremi", "en": "Save"},
    "razina": {"hr": "Razina", "en": "Level"},
    "naslov_stranice": {"hr": "Naslov", "en": "Title"},
    "jezik_stranice": {"hr": "Jezik stranice", "en": "Page language"},
    "datoteka": {"hr": "Datoteka", "en": "File"},
    "velicina": {"hr": "Veličina", "en": "Size"},
    "tekst_status": {"hr": "Tekst", "en": "Text"},
    "znakova": {"hr": "znakova", "en": "characters"},
    "rag_upit": {"hr": "Upit za semantičku pretragu sadržaja stranica i dokumenata",
                 "en": "Query for semantic search over page and document content"},
    "slicnost": {"hr": "sličnost", "en": "similarity"},
    "nema_rezultata": {"hr": "Nema rezultata.", "en": "No results."},
    "stranica_od": {"hr": "Stranica", "en": "Page"},
    "ukupno_redova": {"hr": "ukupno", "en": "total"},
    "prethodna": {"hr": "Prethodna", "en": "Previous"},
    "sljedeca": {"hr": "Sljedeća", "en": "Next"},
    "posluzitelj_uzivo": {"hr": "Stanje poslužitelja (zadnje mjerenje)",
                          "en": "Server state (latest measurement)"},
    "posluzitelj_povijest": {"hr": "Povijest mjerenja", "en": "Measurement history"},
    "mjerenje": {"hr": "Mjerenje", "en": "Measurement"},
    "kategorije": {"hr": "Kategorije domena", "en": "Domain categories"},
    "strucnjaci": {"hr": "Stručnjaci", "en": "Experts"},
    "kod": {"hr": "Kod", "en": "Code"},
    "podrucje": {"hr": "Područje", "en": "Area"},
    "aktivan": {"hr": "Aktivan", "en": "Active"},
    "redoslijed": {"hr": "Redoslijed", "en": "Sort order"},
    "uzivo": {"hr": "Uživo", "en": "Live"},
    "zadnje_pobiranje": {"hr": "Zadnje pobiranje", "en": "Last crawl"},
    "greska": {"hr": "Greška", "en": "Error"},
    "poslovi_naslov": {"hr": "Poslovi u redu čekanja", "en": "Jobs in queue"},
    "poslovi_ceka": {"hr": "poslova čeka", "en": "jobs waiting"},
    "poslovi_ceka_stupac": {"hr": "Čeka", "en": "Waiting"},
    "poslovi_procjena": {"hr": "procjena do kraja", "en": "estimated time left"},
    "poslovi_tempo": {"hr": "Završeno zadnji sat", "en": "Finished last hour"},
    "poslovi_napomena": {"hr": "Okvirna procjena iz tempa zadnjeg sata; poslovi rade usporedo, ukupna procjena je najdulja vrsta. Ovisi o veličini domena, opterećenju stroja i novim poslovima koji nastaju radom.", "en": "Rough estimate from the last hour's pace; jobs run in parallel, the total is the longest kind. Depends on domain size, server load and new jobs created by the work itself."},
    "poslovi_nepoznato": {"hr": "nepoznato (nema tempa zadnji sat)", "en": "unknown (no pace last hour)"},
    "poslovi_gotovo": {"hr": "gotovo", "en": "done"},
    "poslovi_dio_nepoznat": {"hr": "(dio vrsta bez procjene)", "en": "(some kinds without an estimate)"},
    "poslovi_graf_preostalo": {"hr": "Preostalo po vrsti", "en": "Remaining by kind"},
    "poslovi_graf_sat": {"hr": "Završeno pobiranje po satu, zadnja 24 sata", "en": "Crawling finished per hour, last 24 hours"},
    "poslovi_nema_podataka": {"hr": "Nema završenog pobiranja u zadnja 24 sata.", "en": "No crawling finished in the last 24 hours."},
    "poslovi_pobiranje": {"hr": "Pobiranje domena", "en": "Domain crawling"},
    "poslovi_embedding": {"hr": "Embedding chunkova", "en": "Chunk embedding"},
    "poslovi_ocr": {"hr": "OCR/vision dokumenata", "en": "Document OCR/vision"},
    "poslovi_snimke": {"hr": "Snimke naslovnica", "en": "Homepage screenshots"},
    "poslovi_lighthouse": {"hr": "Lighthouse/WCAG", "en": "Lighthouse/WCAG"},
    # izvozi
    "izvoz_csv": {"hr": "Izvoz CSV", "en": "Export CSV"},
    "izvoz_json": {"hr": "Izvoz JSON", "en": "Export JSON"},
}


def t(kljuc, lang=ZADANI):
    lang = lang if lang in JEZICI else ZADANI
    zapis = PRIJEVODI.get(kljuc, {})
    return zapis.get(lang) or zapis.get(ZADANI) or kljuc


def jezik_iz_kolacica(vrijednost):
    return vrijednost if vrijednost in JEZICI else ZADANI


def prekidac(lang, putanja="/"):
    """Prekidač jezika HR | EN (poveznice na /jezik/hr i /jezik/en)."""
    dijelovi = []
    for kod in JEZICI:
        aktivno = ' aria-current="true" style="font-weight:800"' if kod == lang else ""
        dijelovi.append(f'<a href="/jezik/{kod}"{aktivno}>{kod.upper()}</a>')
    return (f'<nav aria-label="{t("jezik", lang)}" class="jezik-prekidac">'
            + " | ".join(dijelovi) + "</nav>")
