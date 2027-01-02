"""Višejezičnost informacijskog sustava: hrvatski i engleski od početka.

Jezik se bira prekidačem (HR | EN), sprema u kolačić `jezik` i vrijedi za
sučelje, poruke i izvoze; EU logotip prati jezik (HR/EN varijanta).
Sve nove oznake idu kroz ovaj rječnik — ključ postoji na oba jezika.
"""
JEZICI = ("hr", "en")
ZADANI = "hr"

PRIJEVODI = {
    "pretraga": {"hr": "Pretražite tvrdnje, domene, dokaze…",
                 "en": "Search claims, domains, evidence…"},
    "pretraga_oznaka": {"hr": "Pretraga tvrdnji", "en": "Search claims"},
    "trazi": {"hr": "Traži", "en": "Search"},
    "odjava": {"hr": "Odjava", "en": "Log out"},
    "admin": {"hr": "admin", "en": "admin"},
    "projekt": {"hr": "Projekt 581-UNIOS-66<br>Praćenje i analiza promjena<br>na .hr domeni",
                "en": "Project 581-UNIOS-66<br>Tracking and analysing changes<br>on the .hr domain"},
    "prijava_naslov": {"hr": "Prijava — PRAPROD", "en": "Log in — PRAPROD"},
    "prijava_opis": {
        "hr": "Potvrda tvrdnji o .hr domeni za stručnjake projekta. Svaki "
              "stručnjak ima svoj paket tvrdnji po području. Prijavite se "
              "korisničkim imenom i lozinkom ustanove (ffos.hr) ili kodom "
              "koji ste dobili od voditelja projekta.",
        "en": "Confirming claims about the .hr domain for project experts. "
              "Each expert has their own claim package by area. Log in with "
              "your institutional username and password (ffos.hr) or the "
              "code from the project lead."},
    "prijava_ldap": {"hr": "Prijava korisničkim imenom ustanove (ffos.hr)",
                     "en": "Log in with your institutional account (ffos.hr)"},
    "korisnicko_ime": {"hr": "Korisničko ime ili e-pošta (ffos.hr)",
                       "en": "Username or e-mail (ffos.hr)"},
    "lozinka": {"hr": "Lozinka", "en": "Password"},
    "prikazi_lozinku": {"hr": "Prikaži lozinku", "en": "Show password"},
    "sakrij_lozinku": {"hr": "Sakrij lozinku", "en": "Hide password"},
    "ldap_greska": {
        "hr": "Prijava nije uspjela. Provjerite korisničko ime i lozinku "
              "ustanove; pristup imaju samo suradnici projekta.",
        "en": "Log-in failed. Check your institutional username and "
              "password; access is limited to project collaborators."},
    "ldap_pomoc": {
        "hr": "Korisničko ime i lozinka isti su kao za ostale sustave "
              "ustanove. Lozinka se provjerava na poslužitelju ustanove "
              "i ovdje se ne sprema.",
        "en": "Your username and password are the same as for other "
              "institutional systems. The password is checked on the "
              "institutional server and is not stored here."},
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
    "nav_domene": {"hr": "Domene", "en": "Domains"},
    "nav_red": {"hr": "Red poslova", "en": "Job queue"},
    "nav_stranice": {"hr": "Stranice", "en": "Pages"},
    "nav_dokumenti": {"hr": "Dokumenti", "en": "Documents"},
    "nav_posluzitelj": {"hr": "Poslužitelj", "en": "Server"},
    "nav_sifrarnici": {"hr": "Šifrarnici", "en": "Code lists"},
    "nav_operateri": {"hr": "Operateri", "en": "Operators"},
    "operateri_opis": {
        "hr": "Uloge i ovlasti operatera sustava. Voditelj projekta ima "
              "sve ovlasti i upravlja ostalim operaterima.",
        "en": "Roles and permissions of system operators. The project "
              "lead has all permissions and manages the other operators."},
    "uloge_operatera": {"hr": "Uloge operatera", "en": "Operator roles"},
    "uloga": {"hr": "Uloga", "en": "Role"},
    "ovlasti": {"hr": "Ovlasti", "en": "Permissions"},
    "operatera_broj": {"hr": "Operatera", "en": "Operators"},
    "titula": {"hr": "Titula / radno mjesto", "en": "Title / position"},
    "e_posta": {"hr": "E-pošta", "en": "E-mail"},
    "ldap_korisnik": {"hr": "LDAP korisničko ime",
                      "en": "LDAP username"},
    "tvrdnji_broj": {"hr": "Tvrdnji", "en": "Claims"},
    "sve_uloge": {"hr": "Sve uloge", "en": "All roles"},
    "novi_operator": {"hr": "Dodaj / uredi operatera",
                      "en": "Add / edit operator"},
    "nova_uloga": {"hr": "Dodaj / uredi ulogu", "en": "Add / edit role"},
    "ovlast_sve": {"hr": "Sve ovlasti", "en": "All permissions"},
    "ovlast_pregled": {"hr": "Pregled podataka", "en": "Data overview"},
    "ovlast_tvrdnje": {"hr": "Tvrdnje po dodjeli",
                       "en": "Assigned claims"},
    "ovlast_rag": {"hr": "RAG pretraga", "en": "RAG search"},
    "ovlast_izvoz": {"hr": "Izvoz podataka", "en": "Data export"},
    "ovlast_izvjestaji": {"hr": "Statistika i izvještaji",
                          "en": "Statistics and reports"},
    "ovlast_priprema_pobiranja": {
        "hr": "Priprema pobiranja (nacrt)",
        "en": "Preparing crawlings (draft)"},
    "ovlast_upravljanje_pobiranjima": {
        "hr": "Upravljanje pobiranjima (pokretanje, pauza, brisanje)",
        "en": "Managing crawlings (start, pause, delete)"},
    "ovlast_sifrarnici": {"hr": "Šifrarnici", "en": "Code lists"},
    "ovlast_posluzitelj": {"hr": "Poslužitelj", "en": "Server"},
    "ovlast_operateri": {"hr": "Upravljanje operaterima",
                         "en": "Managing operators"},
    "nav_w3c": {"hr": "W3C valjanost", "en": "W3C validity"},
    "nav_postkvantna": {"hr": "Postkvantna spremnost",
                        "en": "Post-quantum readiness"},
    "nav_praprod_domena": {"hr": "PRAPROD domena",
                           "en": "PRAPROD domain"},
    "praprod_domena_opis": {
        "hr": "Nagrada za najbolju domenu: prvih 10 domena/poddomena "
              "odabranog pobiranja po tehničkim karakteristikama koje "
              "sustav prikuplja. Sadržaj se ne ocjenjuje.",
        "en": "Best domain award: the top 10 domains/subdomains of "
              "the selected crawling by the technical characteristics "
              "the system collects. Content is not assessed."},
    "praprod_domena_metodologija": {
        "hr": "Svaki kriterij vrijedi 0–100 bodova, ukupna ocjena je "
              "ponderirani prosjek prema težinama. Domena kojoj "
              "nedostaje mjerenje bilo kojeg aktivnog kriterija "
              "izostavlja se iz poretka. Lokacija iza cloud sustava "
              "je nepoznata, pa se i takva domena izostavlja dok je "
              "kriterij lokacije aktivan. Domena bez standardne "
              "postkvantne (ML-KEM) razmjene ključa ili s drugom "
              "kritičnom TLS slabom točkom ne može ukupno dobiti "
              "više od 80 bodova (samo zastarjela draft grupa: 85), "
              "pa ostali kriteriji ne mogu nadoknaditi nespremnost.",
        "en": "Each criterion is worth 0–100 points and the total is "
              "the weighted average by criterion weights. A domain "
              "missing a measurement for any active criterion is "
              "omitted from the ranking. Location behind a cloud "
              "system is unknown, so such a domain is also omitted "
              "while the location criterion is active. A domain "
              "without standard post-quantum (ML-KEM) key exchange, "
              "or with another critical TLS weak point, cannot score "
              "more than 80 points in total (obsolete draft group "
              "only: 85), so other criteria cannot compensate for "
              "not being ready."},
    "praprod_domena_izostavljeno": {
        "hr": "Kandidata: {ukupno} · u poretku: {poredak} · "
              "izostavljeno zbog nepotpunih mjerenja: {izostavljeno}",
        "en": "Candidates: {ukupno} · ranked: {poredak} · "
              "omitted due to incomplete measurements: {izostavljeno}"},
    "praprod_domena_nema": {
        "hr": "Nijedna domena ovog pobiranja nema sva mjerenja "
              "aktivnih kriterija, pa poretka još nema.",
        "en": "No domain in this crawling has measurements for all "
              "active criteria yet, so there is no ranking."},
    "praprod_domena_kriteriji": {
        "hr": "Kriteriji i težine", "en": "Criteria and weights"},
    "praprod_domena_tezina": {"hr": "Težina", "en": "Weight"},
    "praprod_domena_ukupno": {"hr": "Ukupno", "en": "Total"},
    "praprod_domena_mjesto": {"hr": "Mjesto", "en": "Rank"},
    "praprod_domena_lokacija_bodovi": {
        "hr": "Bodovi lokacije: Hrvatska / Europa / ostatak svijeta",
        "en": "Location points: Croatia / Europe / rest of the world"},
    "praprod_domena_spremi": {
        "hr": "Spremi težine", "en": "Save weights"},
    "praprod_domena_pq_spremna": {
        "hr": "postkvantno spremna", "en": "post-quantum ready"},
    "praprod_domena_pq_djelomicno": {
        "hr": "postkvantno djelomično (draft)",
        "en": "post-quantum partial (draft)"},
    "praprod_domena_pq_nije": {
        "hr": "nije postkvantno spremna",
        "en": "not post-quantum ready"},
    "praprod_domena_ograda": {
        "hr": "ograda {ograda:g} (bez ograde {bez:.2f})",
        "en": "cap {ograda:g} (uncapped {bez:.2f})"},
    "praprod_domena_samo_voditelj": {
        "hr": "Težine i kriterije mijenja voditelj projekta.",
        "en": "Weights and criteria are changed by the project lead."},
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
    "novo_pobiranje": {"hr": "Novo pobiranje", "en": "New crawling"},
    "naziv": {"hr": "Naziv", "en": "Name"},
    "razine": {"hr": "Razine", "en": "Levels"},
    "zadnja_razina_samo_poddomene": {
        "hr": "Zadnja razina samo traženje poddomena",
        "en": "Last level only searches for subdomains"},
    "dokument_pronaden": {"hr": "Pronađen", "en": "Found"},
    "dokument_pojavljivanja": {"hr": "Pojavljivanja u pobiranju",
                               "en": "Occurrences in crawl"},
    "broj_niti": {"hr": "Broj niti (domena istodobno, najviše 128)",
                  "en": "Threads (domains at once, max 128)"},
    "niti": {"hr": "Niti", "en": "Threads"},
    "opis": {"hr": "Opis", "en": "Description"},
    "stvori": {"hr": "Stvori", "en": "Create"},
    "odustani": {"hr": "Odustani", "en": "Cancel"},
    "pokreni": {"hr": "Pokreni", "en": "Start"},
    "pauziraj": {"hr": "Pauziraj", "en": "Pause"},
    "zavrsi": {"hr": "Završi", "en": "Finish"},
    "zavrsi_samo_pauzirano": {
        "hr": "Završi je moguće samo na pauziranom pobiranju; prvo pauzirajte.",
        "en": "Finish is possible only on a paused crawling; pause it first."},
    "zavrsi_potvrda_naslov": {"hr": "Završiti pobiranje?",
                              "en": "Finish the crawling?"},
    "zavrsi_potvrda_tekst": {
        "hr": "Pobiranje je pauzirano i svi poslovi stoje. Završetkom "
              "neodrađene domene ({broj}) dobivaju datum završetka i "
              "napomenu da je obrada domene prekinuta od strane čovjeka. "
              "To se ne može poništiti; nova provjera ide s novim pobiranjem.",
        "en": "The crawling is paused and all jobs are stopped. On "
              "finishing, unfinished domains ({broj}) get an end date "
              "and a note that domain processing was interrupted by a "
              "human. This cannot be undone; a new check comes with a "
              "new crawling."},
    "domena_prekinuta_covjek": {
        "hr": "Obrada domene prekinuta od strane čovjeka.",
        "en": "Domain processing interrupted by a human."},
    "zavrseno_ne_pokrece": {
        "hr": "Završeno pobiranje ne može se više pokrenuti; "
              "napravite Novi nacrt i pokrenite njega.",
        "en": "A finished crawling cannot be started again; "
              "make a New draft and start that one."},
    "novi_nacrt": {"hr": "Novi nacrt", "en": "New draft"},
    "obrisi_domenu": {"hr": "Obriši domenu", "en": "Delete domain"},
    "poslovi": {"hr": "Poslovi", "en": "Jobs"},
    "uvoz_domena": {"hr": "Uvoz domena (jedna po retku)", "en": "Import domains (one per line)"},
    "uvezi": {"hr": "Uvezi", "en": "Import"},
    "kategorija": {"hr": "Kategorija", "en": "Category"},
    "izvor": {"hr": "Izvor", "en": "Source"},
    "prioritet": {"hr": "Prioritet", "en": "Priority"},
    "status": {"hr": "Status", "en": "Status"},
    "val": {"hr": "Pobiranje", "en": "Crawling"},
    "domena": {"hr": "Domena", "en": "Domain"},
    "akcije": {"hr": "Akcije", "en": "Actions"},
    "nastavi": {"hr": "Nastavi", "en": "Resume"},
    "obrisi": {"hr": "Obriši", "en": "Delete"},
    "obrisi_pobiranje": {"hr": "Obriši pobiranje", "en": "Delete crawling"},
    "obrisi_potvrda": {"hr": "Za brisanje svih podataka u bazi i na disku upišite naziv pobiranja:",
                       "en": "To delete all data in the database and on disk, type the crawling name:"},
    "brise_se": {"hr": "Briše se…", "en": "Deleting…"},
    "brisanje_u_tijeku": {"hr": "Brisanje pobiranja je u tijeku, pričekajte…",
                          "en": "Deleting the crawling, please wait…"},
    "brisanje_traje": {"hr": "Brisanje velikog pobiranja može potrajati nekoliko minuta. Stranica se sama osvježava.",
                       "en": "Deleting a large crawling can take several minutes. This page refreshes itself."},
    "brisanje_gotovo": {"hr": "Pobiranje je obrisano.", "en": "The crawling has been deleted."},
    "brisanje_greska": {"hr": "Brisanje nije uspjelo:", "en": "Deletion failed:"},
    "brisanje_nema": {"hr": "Za to pobiranje nema brisanja u tijeku ni završenog brisanja.",
                      "en": "There is no deletion in progress or finished for that crawling."},
    "natrag_pobiranja": {"hr": "Natrag na pobiranja", "en": "Back to crawlings"},
    "otkazi": {"hr": "Otkaži", "en": "Cancel"},
    "preskoci": {"hr": "Preskoči", "en": "Skip"},
    "spremi": {"hr": "Spremi", "en": "Save"},
    "razina": {"hr": "Razina", "en": "Level"},
    "poveznice": {"hr": "Poveznice", "en": "Links"},
    "poveznice_doslo_s": {"hr": "Došlo se s poveznice",
                          "en": "Reached from link"},
    "poveznice_hr": {"hr": ".hr domena", "en": ".hr domain"},
    "poveznice_ostale": {"hr": "Ostale poveznice", "en": "Other links"},
    "poveznice_nema": {"hr": "Na ovoj stranici nema zabilježenih poveznica.",
                       "en": "No links recorded on this page."},
    "poveznice_pojavljivanja": {"hr": "pojavljivanja",
                                "en": "occurrences"},
    "naslov_stranice": {"hr": "Naslov", "en": "Title"},
    "jezik_stranice": {"hr": "Jezik stranice", "en": "Page language"},
    "datoteka": {"hr": "Datoteka", "en": "File"},
    "velicina": {"hr": "Veličina", "en": "Size"},
    "tekst_status": {"hr": "Tekst", "en": "Text"},
    "znakova": {"hr": "znakova", "en": "characters"},
    "trazi": {"hr": "Traži", "en": "Search"},
    "upit_oznaka": {"hr": "Upit", "en": "Query"},
    "rag_upit": {"hr": "Upit za semantičku pretragu sadržaja stranica i dokumenata",
                 "en": "Query for semantic search over page and document content"},
    "rag_pobiranje": {"hr": "Pobiranje", "en": "Crawling"},
    "rag_sva_pobiranja": {"hr": "Sva pobiranja", "en": "All crawlings"},
    "rag_opseg": {"hr": "Pretražuje se samo odabrano pobiranje, i to kad je završeno i embedding mu je završen.",
                  "en": "Only the selected crawling is searched, once it is finished and its embedding is complete."},
    "rag_nema_pobiranja": {"hr": "Još nema završenog pobiranja sa završenim embeddingom, pa RAG pretraga nije moguća.",
                           "en": "There is no finished crawling with completed embedding yet, so RAG search is not possible."},
    "rag_nije_dostupno": {"hr": "Odabrano pobiranje nije dostupno za RAG: mora biti završeno i embedding mu mora biti završen.",
                          "en": "The selected crawling is not available for RAG: it must be finished and its embedding complete."},
    "slicnost": {"hr": "sličnost", "en": "similarity"},
    "tvrdnja_nema": {"hr": "Nema takve tvrdnje", "en": "No such claim"},
    "tvrdnja_nema_opis": {"hr": "Tvrdnja ne postoji u odabranom pobiranju ili pripada drugom stručnjaku.",
                          "en": "The claim does not exist in the selected crawling or belongs to another expert."},
    "pilot_ocjena_napomena": {
        "hr": "Pilot ocjena (admin): ovu tvrdnju ocjenjuje {ime}. Vaša pilot "
              "ocjena bilježi se zasebno i ne mijenja ocjenu stručnjaka.",
        "en": "Pilot rating (admin): this claim is rated by {ime}. Your pilot "
              "rating is recorded separately and does not change the expert's rating."},
    "vasa_pilot_ocjena": {"hr": "Vaša pilot ocjena", "en": "Your pilot rating"},
    "ocjena_strucnjaka": {"hr": "Ocjena stručnjaka", "en": "Expert rating"},
    "nema_rezultata": {"hr": "Nema rezultata.", "en": "No results."},
    "stranica_od": {"hr": "Stranica", "en": "Page"},
    "ukupno_redova": {"hr": "ukupno", "en": "total"},
    "prethodna": {"hr": "Prethodna", "en": "Previous"},
    "sljedeca": {"hr": "Sljedeća", "en": "Next"},
    "posluzitelj_uzivo": {"hr": "Stanje poslužitelja (zadnje mjerenje)",
                          "en": "Server state (latest measurement)"},
    "srv_nema_mjerenja": {"hr": "Još nema mjerenja poslužitelja.", "en": "No server measurements yet."},
    "srv_nema_podatka": {"hr": "nema podatka", "en": "no data"},
    "srv_zadnje_mjerenje": {"hr": "zadnje mjerenje", "en": "latest measurement"},
    "srv_izmjeri_sada": {"hr": "Izmjeri sada", "en": "Measure now"},
    "srv_mjerenje_u_tijeku": {"hr": "Mjerenje u tijeku…",
                              "en": "Measuring…"},
    "srv_uptime": {"hr": "Vrijeme rada", "en": "Uptime"},
    "srv_dana": {"hr": "dana", "en": "days"},
    "srv_load": {"hr": "Opterećenje", "en": "Load"},
    "srv_disk": {"hr": "Disk", "en": "Disk"},
    "srv_slobodno": {"hr": "slobodno", "en": "free"},
    "srv_zauzeto": {"hr": "Zauzeto", "en": "Used"},
    "srv_ukupno": {"hr": "Ukupno", "en": "Total"},
    "srv_particija": {"hr": "Particija", "en": "Partition"},
    "srv_direktoriji": {"hr": "Direktoriji pobiranja", "en": "Crawl directories"},
    "srv_direktorij": {"hr": "Direktorij", "en": "Directory"},
    "srv_datoteka": {"hr": "Datoteka", "en": "Files"},
    "srv_cpu_ram": {"hr": "Procesor i memorija", "en": "Processor and memory"},
    "srv_iskoristenost": {"hr": "Iskorištenost", "en": "Utilisation"},
    "srv_temperatura": {"hr": "Temperatura", "en": "Temperature"},
    "srv_snaga": {"hr": "Snaga", "en": "Power"},
    "srv_ai": {"hr": "AI modeli i aktivnost", "en": "AI models and activity"},
    "srv_ollama_ucitani": {"hr": "Ollama učitani modeli", "en": "Ollama loaded models"},
    "srv_ollama_dostupni": {"hr": "Ollama dostupni modeli", "en": "Ollama available models"},
    "srv_zahtjevi_tijeku": {"hr": "Zahtjevi u tijeku (vLLM)", "en": "Requests running (vLLM)"},
    "srv_zahtjevi_red": {"hr": "Zahtjevi u redu (vLLM)", "en": "Requests waiting (vLLM)"},
    "srv_servisi": {"hr": "Servisi", "en": "Services"},
    "srv_servisi_aktivni": {"hr": "aktivnih servisa", "en": "active services"},
    "srv_aktivan": {"hr": "aktivan", "en": "active"},
    "srv_mreza": {"hr": "Mreža", "en": "Network"},
    "srv_sucelje": {"hr": "Sučelje", "en": "Interface"},
    "srv_primljeno": {"hr": "Primljeno", "en": "Received"},
    "srv_poslano": {"hr": "Poslano", "en": "Sent"},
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
    "poslovi_u_koraku": {"hr": "u koraku (čeka pobiranje)",
                         "en": "caught up (waiting for crawling)"},
    "poslovi_dio_nepoznat": {"hr": "(dio vrsta bez procjene)", "en": "(some kinds without an estimate)"},
    "poslovi_graf_preostalo": {"hr": "Preostalo po vrsti", "en": "Remaining by kind"},
    "poslovi_graf_sat": {"hr": "Završeno pobiranje po satu, zadnja 24 sata", "en": "Crawling finished per hour, last 24 hours"},
    "poslovi_nema_podataka": {"hr": "Nema završenog pobiranja u zadnja 24 sata.", "en": "No crawling finished in the last 24 hours."},
    "poslovi_pobiranje": {"hr": "Pobiranje domena", "en": "Domain crawling"},
    "poslovi_embedding": {"hr": "Embedding chunkova", "en": "Chunk embedding"},
    "poslovi_ocr": {"hr": "OCR/vision dokumenata i slika", "en": "Document and image OCR/vision"},
    "poslovi_greske": {"hr": "greške (završne)", "en": "errors (final)"},
    "poslovi_snimke": {"hr": "Snimke naslovnica", "en": "Homepage screenshots"},
    "poslovi_lighthouse": {"hr": "Lighthouse/WCAG", "en": "Lighthouse/WCAG"},
    "poslovi_tehnologije": {"hr": "Tehnologije", "en": "Technologies"},
    "poslovi_w3c": {"hr": "W3C valjanost HTML i CSS", "en": "W3C HTML and CSS validity"},
    "poslovi_postkvantna": {"hr": "Spremnost servera domena za postkvantnu kriptografiju",
                            "en": "Domain server readiness for post-quantum cryptography"},
    "poslovi_sva_aktivna": {"hr": "Prikazana su sva aktivna pobiranja zajedno; ostali paneli učitavaju se klikom na poveznice ispod.", "en": "All active crawlings are shown together; the other panels load by clicking the links below."},
    "pobiranje_odabir": {"hr": "Pobiranje", "en": "Crawling"},
    "red_odabrano": {"hr": "Odabrano pobiranje", "en": "Selected crawling"},
    "poslovi_popis": {"hr": "Popis poslova po vrsti", "en": "Jobs by kind"},
    "poslovi_pobiranje_naziv": {"hr": "Pobiranje", "en": "Crawling"},
    "poslovi_pocetak": {"hr": "Početak", "en": "Start"},
    "poslovi_trajanje": {"hr": "Trajanje", "en": "Duration"},
    "poslovi_pokusaji": {"hr": "Pokušaji", "en": "Attempts"},
    "poslovi_dodatno": {"hr": "Dodatno", "en": "Details"},
    "poslovi_nema_poslova": {"hr": "Nema poslova ove vrste.", "en": "No jobs of this kind."},
    "poslovi_pauzirano": {"hr": "Pauzirano pobiranje", "en": "Paused crawling"},
    "poslovi_gotovo_panel": {"hr": "Gotovo pobiranje", "en": "Finished crawling"},
    "red_aktivno": {"hr": "Aktivno", "en": "Active"},
    "red_pauzirano": {"hr": "Pauzirano", "en": "Paused"},
    "red_gotovo": {"hr": "Gotovo", "en": "Finished"},
    # podaci u bazi (top-down pregled, ADR 0016)
    "nav_podaci": {"hr": "Podaci u bazi", "en": "Data in the database"},
    "podaci_pobiranja": {"hr": "Pobiranja", "en": "Crawlings"},
    "podaci_pobiranje": {"hr": "Pobiranje", "en": "Crawling"},
    "podaci_opis": {"hr": "Pregled pobranih podataka od pobiranja prema domeni i stranici.",
                    "en": "Browse crawled data from crawling to domain and page."},
    "podaci_ukupno_pobiranja": {"hr": "Ukupno pobiranja",
                                "en": "Total crawlings"},
    "podaci_pocetak": {"hr": "Početak", "en": "Start"},
    "podaci_kraj": {"hr": "Kraj", "en": "End"},
    "podaci_trajanje": {"hr": "Trajanje", "en": "Duration"},
    "podaci_traje": {"hr": "Traje", "en": "Running for"},
    "podaci_u_tijeku": {"hr": "u tijeku", "en": "in progress"},
    "podaci_domene": {"hr": "Domene", "en": "Domains"},
    "podaci_poddomene": {"hr": "Poddomene", "en": "Subdomains"},
    "podaci_stranice": {"hr": "Stranice", "en": "Pages"},
    "podaci_dokumenti": {"hr": "Dokumenti", "en": "Documents"},
    "podaci_resursi": {"hr": "Resursi", "en": "Resources"},
    "podaci_disk": {"hr": "Zauzeće diska", "en": "Disk usage"},
    "datoteka_obrisana": {"hr": "Datoteka obrisana", "en": "File deleted"},
    "stat_aliasi": {"hr": "Aliasi domene", "en": "Domain aliases"},
    "podaci_statistika_domene": {"hr": "Statistika domene", "en": "Domain statistics"},
    "stat_posao": {"hr": "Posao pobiranja", "en": "Crawling job"},
    "stat_http": {"hr": "HTTP telemetrija", "en": "HTTP telemetry"},
    "stat_whois": {"hr": "WHOIS", "en": "WHOIS"},
    "stat_dns": {"hr": "DNS", "en": "DNS"},
    "stat_postkvantna": {"hr": "Postkvantna spremnost (zadnje mjerenje)",
                         "en": "Post-quantum readiness (latest measurement)"},
    "stat_pq_nema": {"hr": "Nema mjerenja", "en": "No measurement"},
    "stat_pq_podrzano": {"hr": "Postkvantna grupa podržana",
                         "en": "Post-quantum group supported"},
    "stat_pq_grupe": {"hr": "Podržane postkvantne grupe",
                      "en": "Supported post-quantum groups"},
    "stat_pq_ispitivane": {"hr": "Ispitivane grupe", "en": "Probed groups"},
    "stat_pq_dogovorena": {"hr": "Dogovorena grupa",
                           "en": "Negotiated group"},
    "stat_pq_mjereno": {"hr": "Mjereno", "en": "Measured at"},
    "stat_pq_mjerenja": {"hr": "Broj mjerenja", "en": "Measurements"},
    "stat_pq_host": {"hr": "Mjereni host", "en": "Measured host"},
    "stat_pq_port": {"hr": "Port", "en": "Port"},
    "stat_pq_tls": {"hr": "TLS verzija", "en": "TLS version"},
    "stat_pq_cipher": {"hr": "Cipher", "en": "Cipher"},
    "stat_pq_cert_subjekt": {"hr": "Certifikat — subjekt",
                             "en": "Certificate — subject"},
    "stat_pq_cert_izdavatelj": {"hr": "Certifikat — izdavatelj",
                                "en": "Certificate — issuer"},
    "stat_pq_cert_od": {"hr": "Certifikat vrijedi od",
                        "en": "Certificate valid from"},
    "stat_pq_cert_do": {"hr": "Certifikat vrijedi do",
                        "en": "Certificate valid until"},
    "stat_pq_cert_potpis": {"hr": "Algoritam potpisa certifikata",
                            "en": "Certificate signature algorithm"},
    "stat_pq_cert_kljuc": {"hr": "Algoritam javnog ključa",
                           "en": "Public key algorithm"},
    "stat_pq_cert_velicina": {"hr": "Veličina ključa (bit)",
                              "en": "Key size (bits)"},
    "stat_pq_cert_san": {"hr": "Certifikat — SAN", "en": "Certificate — SAN"},
    "stat_pq_greska": {"hr": "Greška mjerenja", "en": "Measurement error"},
    "pq_ocjena": {"hr": "Ocjena postkvantne spremnosti",
                  "en": "Post-quantum readiness grade"},
    "pq_nalazi": {"hr": "Razlozi i slabe točke — što napraviti",
                  "en": "Reasons and weak points — what to do"},
    "pq_zasto": {"hr": "Zašto", "en": "Why"},
    "pq_sto": {"hr": "Što napraviti", "en": "What to do"},
    "pq_izvor": {"hr": "Izvor", "en": "Source"},
    "pq_slabe_tocke": {"hr": "Najčešće slabe točke",
                       "en": "Most common weak points"},
    "pq_ocjene": {"hr": "Ocjene domena", "en": "Domain grades"},
    "pq_domene_kriterij": {"hr": "Domene koje odgovaraju kriteriju",
                           "en": "Domains matching this criterion"},
    "stat_id": {"hr": "ID zapisa", "en": "Record ID"},
    "stat_domena": {"hr": "Domena", "en": "Domain"},
    "stat_realurl": {"hr": "Konačni URL", "en": "Final URL"},
    "stat_status": {"hr": "Status posla", "en": "Job status"},
    "stat_izvor": {"hr": "Izvor", "en": "Source"},
    "stat_kategorija": {"hr": "Kategorija", "en": "Category"},
    "stat_prioritet": {"hr": "Prioritet", "en": "Priority"},
    "stat_pokusaji": {"hr": "Pokušaji", "en": "Attempts"},
    "stat_dns_pokusaji": {"hr": "DNS pokušaji (od 3)",
                          "en": "DNS attempts (of 3)"},
    "stat_dns_prvi_pad": {"hr": "Prvi DNS pad",
                          "en": "First DNS failure"},
    "stat_dns_sljedeci": {"hr": "Sljedeći DNS pokušaj",
                          "en": "Next DNS attempt"},
    "stat_dns_greska": {"hr": "Zadnja DNS greška",
                        "en": "Last DNS error"},
    "stat_zakljucao": {"hr": "Zaključao", "en": "Locked by"},
    "stat_zakljucano": {"hr": "Zaključano u", "en": "Locked at"},
    "stat_zadnja_greska": {"hr": "Zadnja greška", "en": "Last error"},
    "stat_napomene": {"hr": "Napomene", "en": "Remarks"},
    "stat_tip_domene": {"hr": "Tip domene", "en": "Domain type"},
    "stat_tld": {"hr": "TLD", "en": "TLD"},
    "stat_poddomena": {"hr": "Poddomena", "en": "Subdomain"},
    "stat_stvoreno": {"hr": "Zapis stvoren", "en": "Record created"},
    "stat_provjereno": {"hr": "Statistika provjerena", "en": "Statistics checked"},
    "stat_tehnologije_provjereno": {"hr": "Tehnologije provjerene", "en": "Technologies checked"},
    "stat_status_kod": {"hr": "HTTP status", "en": "HTTP status"},
    "stat_http_greska": {"hr": "Greška dohvata", "en": "Fetch error"},
    "stat_status_razlog": {"hr": "Razlog statusa", "en": "Status reason"},
    "stat_odziv": {"hr": "Vrijeme odziva (ms)", "en": "Response time (ms)"},
    "stat_kodiranje": {"hr": "Kodiranje", "en": "Encoding"},
    "stat_velicina": {"hr": "Veličina odgovora", "en": "Response size"},
    "stat_preusmjeravanja": {"hr": "Lanac preusmjeravanja", "en": "Redirect chain"},
    "stat_server": {"hr": "Poslužitelj (Server)", "en": "Server header"},
    "stat_content_type": {"hr": "Content-Type", "en": "Content-Type"},
    "stat_zaglavlja": {"hr": "Sva zaglavlja", "en": "All headers"},
    "stat_kolacici": {"hr": "Kolačići", "en": "Cookies"},
    "stat_ipv4": {"hr": "IPv4 adresa", "en": "IPv4 address"},
    "stat_ipv6": {"hr": "IPv6 adresa", "en": "IPv6 address"},
    "stat_geo": {"hr": "Geolokacija IP adrese poslužitelja",
                 "en": "Server IP geolocation"},
    "stat_geo_ip": {"hr": "IP adresa", "en": "IP address"},
    "stat_geo_lat": {"hr": "Geografska širina (lat)",
                     "en": "Latitude (lat)"},
    "stat_geo_lon": {"hr": "Geografska dužina (lon)",
                     "en": "Longitude (lon)"},
    "stat_geo_drzava": {"hr": "Država", "en": "Country"},
    "stat_geo_grad": {"hr": "Grad", "en": "City"},
    "stat_geo_zona": {"hr": "Vremenska zona", "en": "Time zone"},
    "stat_geo_izvor": {"hr": "Izvor podataka", "en": "Data source"},
    "karta_posluzitelja": {"hr": "Karta poslužitelja",
                           "en": "Server map"},
    "karta_otvori": {"hr": "Karta poslužitelja",
                     "en": "Server map"},
    "karta_nema_lokacija": {
        "hr": "Još nema geolokacija poslužitelja za ovo pobiranje.",
        "en": "No server geolocations for this crawl yet."},
    "karta_posluzitelja_broj": {"hr": "poslužitelja", "en": "servers"},
    "karta_domena_broj": {"hr": "domena/poddomena",
                          "en": "domains/subdomains"},
    "karta_naziv_lokacije": {"hr": "Naziv lokacije",
                             "en": "Location name"},
    "karta_filtar_domene": {"hr": "Dio naziva domene",
                            "en": "Part of domain name"},
    "karta_filtriraj": {"hr": "Filtriraj", "en": "Filter"},
    "karta_filtar_nema": {
        "hr": "Nema lokacija s domenom koja sadrži uneseni dio naziva.",
        "en": "No locations with a domain containing the entered text."},
    "karta_vidi_sve": {"hr": "Vidi sve", "en": "See all"},
    "karta_zatvori": {"hr": "Zatvori", "en": "Close"},
    "karta_manje": {"hr": "manje", "en": "fewer"},
    "karta_vise": {"hr": "više", "en": "more"},
    "karta_opis": {
        "hr": "Boja i veličina točke: broj poslužitelja na lokaciji.",
        "en": "Dot colour and size: number of servers at the location."},
    "karta_geo_izvor": {
        "hr": "PRAPROD koristi IP2Location LITE bazu za geolokaciju IP-a.",
        "en": "PRAPROD uses the IP2Location LITE database for IP geolocation."},
    "cloud_sustavi": {"hr": "Cloud sustavi", "en": "Cloud systems"},
    "tipovi_dokumenata": {"hr": "Tipovi dokumenata",
                          "en": "Document types"},
    "tipovi_dokumenata_opis": {
        "hr": "MIME tip dokumenta, čime se obrađuje i ima li podršku. "
              "Novi format čeka podršku dok mu se ne doda obrada; tada "
              "se dokumenti tog tipa vraćaju u red.",
        "en": "Document MIME type, what processes it and whether it "
              "is supported. A new format waits for support until "
              "processing is added; its documents then return to "
              "the queue."},
    "mime_tip": {"hr": "MIME tip", "en": "MIME type"},
    "ekstenzije": {"hr": "Ekstenzije", "en": "Extensions"},
    "obradjivac": {"hr": "Obrađuje se", "en": "Processed by"},
    "status_podrske": {"hr": "Podrška", "en": "Support"},
    "podrska_podrzan": {"hr": "podržan", "en": "supported"},
    "podrska_djelomicno": {"hr": "djelomično", "en": "partial"},
    "podrska_ceka-podrsku": {"hr": "čeka podršku",
                             "en": "waiting for support"},
    "podrska_nepodrzan": {"hr": "nepodržan", "en": "unsupported"},
    "sve_podrske": {"hr": "Sve podrške", "en": "All support states"},
    "dokumenata_broj": {"hr": "Dokumenata", "en": "Documents"},
    "zadnji_vidjen": {"hr": "Zadnji viđen", "en": "Last seen"},
    "tehnologije_sifrarnik": {"hr": "Tehnologije",
                              "en": "Technologies"},
    "stat_tehnologije": {"hr": "Tehnologije naslovnice",
                         "en": "Homepage technologies"},
    "teh_kategorija": {"hr": "Kategorija", "en": "Category"},
    "teh_dokaz": {"hr": "Dokaz prepoznavanja",
                  "en": "Detection evidence"},
    "teh_pouzdanost": {"hr": "Pouzdanost", "en": "Confidence"},
    "teh_nema": {"hr": "Tehnologije još nisu provjerene ili nisu "
                       "prepoznate na naslovnici.",
                 "en": "Technologies have not been checked yet or "
                       "none were detected on the homepage."},
    "stat_cloud": {"hr": "Cloud sustav", "en": "Cloud system"},
    "stat_cloud_sustav": {"hr": "Sustav", "en": "System"},
    "stat_cloud_izvor": {"hr": "Izvor detekcije",
                         "en": "Detection source"},
    "stat_cloud_provjereno": {"hr": "Provjereno", "en": "Checked"},
    "cloud_izvor_zaglavlje": {"hr": "HTTP zaglavlja odgovora",
                              "en": "HTTP response headers"},
    "cloud_izvor_raspon": {"hr": "službeni IP rasponi pružatelja",
                           "en": "official provider IP ranges"},
    "stat_cloud_napomena": {
        "hr": "Domena je na cloud sustavu: IP adresa je rubnog "
              "poslužitelja, pa njezina geolokacija nije lokacija "
              "poslužitelja ustanove. Izvorni poslužitelj iza cloud "
              "sustava ne može se pouzdano znati.",
        "en": "The domain is on a cloud system: the IP address "
              "belongs to an edge server, so its geolocation is not "
              "the location of the institution server. The origin "
              "server behind the cloud system cannot be known "
              "reliably."},
    "karta_cloud_naslov": {
        "hr": "Preko cloud sustava (nije na karti)",
        "en": "Via a cloud system (not on the map)"},
    "karta_cloud_opis": {
        "hr": "IP adresa ovih domena je rubnog poslužitelja cloud "
              "sustava, pa se lokacija poslužitelja ustanove ne "
              "može znati i ne crta se na karti.",
        "en": "The IP address of these domains belongs to a cloud "
              "system edge server, so the institution server "
              "location cannot be known and is not drawn on the map."},
    "nedostupne_lokacije": {
        "hr": "Nedostupne lokacije",
        "en": "Unavailable locations"},
    "nedostupne_lokacije_opis": {
        "hr": "Lokacija poslužitelja ovih domena ne može se znati "
              "jer su na cloud sustavu: IP adresa je rubnog "
              "poslužitelja, a izvorni poslužitelj iza cloud sustava "
              "namjerno je skriven.",
        "en": "The server location of these domains cannot be "
              "known because they are on a cloud system: the IP "
              "address belongs to an edge server and the origin "
              "server behind the cloud system is deliberately "
              "hidden."},
    "nedostupne_lokacije_nema": {
        "hr": "U ovom pobiranju nema domena na cloud sustavu.",
        "en": "This crawling has no domains on a cloud system."},
    "ip_adresa": {"hr": "IP adresa", "en": "IP address"},
    "stat_registrirano": {"hr": "Registrirano (CARNET)", "en": "Registered (CARNET)"},
    "stat_tip_registranta": {"hr": "Tip registranta", "en": "Registrant type"},
    "stat_registrant": {"hr": "Registrant", "en": "Registrant"},
    "stat_adresa": {"hr": "Adresa registranta", "en": "Registrant address"},
    "stat_whois_server": {"hr": "WHOIS poslužitelj", "en": "WHOIS server"},
    "stat_registrar_url": {"hr": "Registrar URL", "en": "Registrar URL"},
    "stat_whois_azurirano": {"hr": "WHOIS ažurirano", "en": "WHOIS updated"},
    "stat_whois_istice": {"hr": "Registracija istječe", "en": "Registration expires"},
    "stat_name_servers": {"hr": "Poslužitelji imena (WHOIS)", "en": "Name servers (WHOIS)"},
    "stat_whois_dump": {"hr": "WHOIS puni ispis", "en": "WHOIS full dump"},
    "stat_ns": {"hr": "NS zapisi", "en": "NS records"},
    "stat_mx": {"hr": "MX zapisi", "en": "MX records"},
    "stat_txt": {"hr": "TXT zapisi", "en": "TXT records"},
    "stat_spf": {"hr": "SPF zapis", "en": "SPF record"},
    "stat_dmarc": {"hr": "DMARC zapis", "en": "DMARC record"},
    "stat_dnssec": {"hr": "DNSSEC", "en": "DNSSEC"},
    "stat_dns_posta": {"hr": "DNS sigurnost pošte",
                       "en": "Mail DNS security"},
    "stat_dkim": {"hr": "DKIM selektori", "en": "DKIM selectors"},
    "stat_mta_sts": {"hr": "MTA-STS zapis", "en": "MTA-STS record"},
    "stat_mta_sts_policy": {"hr": "MTA-STS policy",
                            "en": "MTA-STS policy"},
    "stat_tls_rpt": {"hr": "TLS-RPT zapis", "en": "TLS-RPT record"},
    "stat_bimi": {"hr": "BIMI zapis", "en": "BIMI record"},
    "stat_caa": {"hr": "CAA zapisi", "en": "CAA records"},
    "stat_posta_provjereno": {"hr": "Sigurnost pošte provjerena",
                              "en": "Mail security checked"},
    "posta_ocjena": {"hr": "Ocjena DNS sigurnosti pošte",
                     "en": "Mail DNS security grade"},
    "posta_nalazi": {"hr": "Nalazi i slabe točke",
                     "en": "Findings and weak points"},
    "stat_ip_adrese": {"hr": "Sve IP adrese", "en": "All IP addresses"},
    "stat_da": {"hr": "da", "en": "yes"},
    "stat_ne": {"hr": "ne", "en": "no"},
    "podaci_gotove": {"hr": "gotove", "en": "done"},
    "podaci_u_redu": {"hr": "u redu", "en": "queued"},
    "podaci_pale": {"hr": "pale", "en": "failed"},
    "podaci_nalaza": {"hr": "Nalaza", "en": "Findings"},
    "podaci_ne_pobire_se": {"hr": "ne pobire se", "en": "not crawled"},
    "podaci_snimka": {"hr": "Snimka stranice u trenutku pobiranja",
                      "en": "Screenshot of the page at crawl time"},
    "podaci_nema_snimke": {"hr": "Nema snimke ove stranice.",
                           "en": "There is no screenshot of this page."},
    "podaci_detalji": {"hr": "Detalji stranice", "en": "Page details"},
    "podaci_tehnologije": {"hr": "Tehnologije", "en": "Technologies"},
    "podaci_nema_tehnologija": {"hr": "Tehnologije nisu zabilježene.",
                                "en": "No technologies recorded."},
    "podaci_nema_w3c": {"hr": "W3C provjera nije rađena.",
                        "en": "W3C validation was not run."},
    "podaci_nema_lighthouse": {"hr": "Lighthouse nije rađen.",
                               "en": "Lighthouse was not run."},
    "podaci_valjano": {"hr": "valjano", "en": "valid"},
    "podaci_nije_valjano": {"hr": "nije valjano", "en": "not valid"},
    "podaci_natrag": {"hr": "Natrag", "en": "Back"},
    "podaci_nema_pobiranja": {"hr": "Pobiranje ne postoji.",
                              "en": "This crawling does not exist."},
    "podaci_nema_domene": {"hr": "Domena ne postoji u ovom pobiranju.",
                           "en": "This domain does not exist in the crawling."},
    "podaci_nema_stranice": {"hr": "Stranica ne postoji.",
                             "en": "This page does not exist."},
    "podaci_pretraga_pobiranja": {"hr": "Naziv ili opis pobiranja",
                                  "en": "Crawling name or description"},
    "podaci_pretraga_domene": {"hr": "Domena", "en": "Domain"},
    "podaci_pretraga_stranice": {"hr": "Naslov ili URL stranice",
                                 "en": "Page title or URL"},
    "podaci_pretraga_poddomene": {"hr": "Poddomena", "en": "Subdomain"},
    "podaci_pretraga_dokumenta": {"hr": "URL dokumenta", "en": "Document URL"},
    "podaci_pretraga_resursa": {"hr": "URL resursa", "en": "Resource URL"},
    "podaci_vrsta_resursa": {"hr": "Vrsta", "en": "Kind"},
    # novo pobiranje: vrste poslova (ADR 0019)
    "vrste_poslova": {"hr": "Vrste poslova", "en": "Job types"},
    "vrste_napomena": {"hr": "Zadano je uključeno samo pobiranje domena; skupe vrste uključite po potrebi, i naknadno.",
                       "en": "Only domain crawling is on by default; enable the expensive kinds as needed, also later."},
    "spremi_vrste": {"hr": "Spremi vrste poslova", "en": "Save job types"},
    "uredi_pobiranje": {"hr": "Uredi pobiranje", "en": "Edit crawling"},
    "spremi_promjene": {"hr": "Spremi promjene", "en": "Save changes"},
    "uredi_napomena": {"hr": "Podaci se mogu mijenjati samo kad je pobiranje pauzirano ili u nacrtu; prvo ga pauzirajte.",
                       "en": "Data can be changed only while the crawling is paused or a draft; pause it first."},
    "domene_pojedinacno": {"hr": "Domene (jedna po retku)", "en": "Domains (one per line)"},
    "datoteka_domena": {"hr": "ili datoteka CSV/JSON", "en": "or a CSV/JSON file"},
    "predlozak_csv": {"hr": "Predložak CSV", "en": "CSV template"},
    "predlozak_json": {"hr": "Predložak JSON", "en": "JSON template"},
    "opseg_snimke": {"hr": "Snimke: opseg", "en": "Screenshots: scope"},
    "opseg_lighthouse": {"hr": "Lighthouse/WCAG: opseg", "en": "Lighthouse/WCAG: scope"},
    "opseg_w3c": {"hr": "W3C: opseg", "en": "W3C: scope"},
    "w3c_detalji": {"hr": "W3C greške i upozorenja", "en": "W3C errors and warnings"},
    "w3c_redak": {"hr": "Redak/stupac", "en": "Line/column"},
    "w3c_domene_najmanje": {"hr": "Domene s najmanje grešaka",
                            "en": "Domains with the fewest errors"},
    "w3c_domene_opis": {
        "hr": "Domene i poddomene odabranog pobiranja poredane po "
              "ukupnom broju grešaka, od najmanje prema najviše. "
              "Klik na domenu otvara popis njezinih grešaka po "
              "vrstama, s opisom kada se greška događa i najčešćim "
              "rješenjem.",
        "en": "Domains and subdomains of the selected crawling "
              "ordered by the total number of errors, from fewest to "
              "most. Clicking a domain opens its errors grouped by "
              "type, with a description of when the error occurs and "
              "the most common fix."},
    "w3c_ukupno_gresaka": {"hr": "Ukupno grešaka", "en": "Total errors"},
    "w3c_provjerenih_stranica": {"hr": "Provjerenih stranica",
                                 "en": "Pages checked"},
    "w3c_vrsta_greske": {"hr": "Vrsta greške", "en": "Error type"},
    "w3c_broj": {"hr": "Broj", "en": "Count"},
    "w3c_kada_se_dogadja": {"hr": "Kada se događa",
                            "en": "When it occurs"},
    "w3c_rjesenje": {"hr": "Najčešće rješenje",
                     "en": "Most common fix"},
    "w3c_bez_gresaka": {"hr": "Bez grešaka", "en": "No errors"},
    "w3c_nema_domene": {
        "hr": "Za odabrano pobiranje još nema W3C provjere.",
        "en": "There is no W3C check yet for the selected crawling."},
    "w3c_sifrarnik": {"hr": "W3C vrste grešaka",
                      "en": "W3C error types"},
    "w3c_sifrarnik_opis": {
        "hr": "Svaka vrsta greške validatora s opisom kada se "
              "događa i najčešćim rješenjem (edukativna komponenta). "
              "Nova vrsta upisuje se automatski; vrste koje čekaju "
              "opis prve su na popisu.",
        "en": "Every validator error type with a description of "
              "when it occurs and the most common fix (educational "
              "component). A new type is registered automatically; "
              "types waiting for a description come first."},
    "w3c_predlozak": {"hr": "Predložak poruke validatora",
                      "en": "Validator message template"},
    "w3c_status_opisa": {"hr": "Status opisa",
                         "en": "Description status"},
    "opis_potpun": {"hr": "Opis potpun", "en": "Description complete"},
    "opis_ceka-opis": {"hr": "Čeka opis", "en": "Waiting for description"},
    "svi_statusi_opisa": {"hr": "Svi statusi opisa",
                          "en": "All description statuses"},
    "w3c_gresaka_broj": {"hr": "Grešaka", "en": "Errors"},
    "opseg_naslovnice": {"hr": "Samo naslovnice", "en": "Homepages only"},
    "opseg_sve": {"hr": "Sve stranice", "en": "All pages"},
    # dodatne analize (ADR 0100)
    "nav_graf_poveznica": {"hr": "Graf poveznica", "en": "Link graph"},
    "poslovi_semantika": {"hr": "Semantika i licence",
                          "en": "Semantics and licences"},
    "poslovi_sigurnost": {"hr": "Sigurnost i privatnost",
                          "en": "Security and privacy"},
    "poslovi_graf": {"hr": "Graf poveznica", "en": "Link graph"},
    "poslovi_portovi": {"hr": "Skeniranje portova",
                        "en": "Port scanning"},
    "poslovi_preglednik": {"hr": "Sigurnost preglednika",
                           "en": "Browser security"},
    "poslovi_ai": {"hr": "Spremnost za AI i strojno čitanje",
                   "en": "AI and machine-reading readiness"},
    "poslovi_mrezna": {"hr": "Mrežna i DNS infrastruktura",
                       "en": "Network and DNS infrastructure"},
    "poslovi_odrzivost": {"hr": "Održivost i performanse (Green Web)",
                          "en": "Sustainability and performance (Green Web)"},
    "stat_odrzivost": {"hr": "Održivost i performanse (Green Web)",
                       "en": "Sustainability and performance (Green Web)"},
    "sifrarnik_odrzivost": {
        "hr": "Vrste nalaza održivosti i performansi",
        "en": "Sustainability and performance finding types"},
    "stat_mrezna": {"hr": "Mrežna i DNS infrastruktura",
                    "en": "Network and DNS infrastructure"},
    "mrezna_nema": {
        "hr": "Nema zapisa mrežne i DNS infrastrukture (vrsta "
              "posla nije uključena ili provjera još nije "
              "obavljena).",
        "en": "No network and DNS infrastructure record (the "
              "job type is not enabled or the check has not "
              "run yet)."},
    "mrezna_status": {"hr": "Ishod mjerenja", "en": "Result"},
    "mrezna_ipv4": {"hr": "IPv4 adrese", "en": "IPv4 addresses"},
    "mrezna_ipv6": {"hr": "IPv6 adrese (AAAA)",
                    "en": "IPv6 addresses (AAAA)"},
    "mrezna_ipv6_dostupno": {"hr": "Dostupno preko IPv6",
                             "en": "Reachable over IPv6"},
    "mrezna_asn": {"hr": "ASN i pružatelj",
                   "en": "ASN and provider"},
    "mrezna_drzava": {"hr": "Država mreže (ASN)",
                      "en": "Network country (ASN)"},
    "mrezna_prefiks": {"hr": "IP prefiks", "en": "IP prefix"},
    "mrezna_cloud": {"hr": "Cloud sustav", "en": "Cloud system"},
    "mrezna_dnssec": {"hr": "DNSSEC", "en": "DNSSEC"},
    "mrezna_spf": {"hr": "SPF", "en": "SPF"},
    "mrezna_dkim": {"hr": "DKIM selektori",
                    "en": "DKIM selectors"},
    "mrezna_dmarc": {"hr": "DMARC", "en": "DMARC"},
    "mrezna_mta_sts": {"hr": "MTA-STS", "en": "MTA-STS"},
    "mrezna_tls_rpt": {"hr": "TLS-RPT", "en": "TLS-RPT"},
    "mrezna_bimi": {"hr": "BIMI", "en": "BIMI"},
    "mrezna_caa": {"hr": "CAA", "en": "CAA"},
    "mrezna_ns": {"hr": "NS poslužitelji", "en": "NS servers"},
    "mrezna_mx": {"hr": "MX poslužitelji", "en": "MX servers"},
    "mrezna_http2": {"hr": "HTTP/2 (ALPN)", "en": "HTTP/2 (ALPN)"},
    "mrezna_http3": {"hr": "HTTP/3 (QUIC) najava",
                     "en": "HTTP/3 (QUIC) advertised"},
    "mrezna_provjereno": {"hr": "Provjereno", "en": "Checked at"},
    "mrezna_napomena": {"hr": "Napomena", "en": "Note"},
    "mrezna_greska": {"hr": "Greška", "en": "Error"},
    "opseg_preglednik": {"hr": "Opseg sigurnosti preglednika",
                         "en": "Browser security scope"},
    "stat_preglednik": {"hr": "Sigurnost preglednika",
                        "en": "Browser security"},
    "sifrarnik_preglednika": {
        "hr": "Vrste nalaza sigurnosti preglednika (virusi)",
        "en": "Browser security finding types (viruses)"},
    "preglednik_nema": {
        "hr": "Nema zapisa sigurnosti preglednika (vrsta posla "
              "nije uključena ili provjera još nije obavljena).",
        "en": "No browser security record (the job type is not "
              "enabled or the check has not run yet)."},
    "preglednik_provjereno": {"hr": "Provjereno stranica",
                              "en": "Pages checked"},
    "preglednik_nalaza": {"hr": "Nalaza (virus)",
                          "en": "Findings (virus)"},
    "preglednik_greske": {"hr": "Grešaka provjere",
                          "en": "Check errors"},
    "preglednik_potvrda_ceka": {
        "hr": "čeka potvrdu voditelja",
        "en": "waiting for the project leader's confirmation"},
    "preglednik_potvrda_potvrdjeno": {
        "hr": "potvrdio voditelj", "en": "confirmed by the leader"},
    "preglednik_potvrda_odbijeno": {
        "hr": "voditelj odbio nalaz",
        "en": "rejected by the leader"},
    "preglednik_potvrdi": {"hr": "Potvrdi nalaz",
                           "en": "Confirm finding"},
    "preglednik_odbij": {"hr": "Odbij nalaz",
                         "en": "Reject finding"},
    "stat_semantika": {"hr": "Semantika i licence",
                       "en": "Semantics and licences"},
    "stat_sigurnost": {"hr": "Sigurnost i privatnost",
                       "en": "Security and privacy"},
    "stat_graf": {"hr": "Graf poveznica", "en": "Link graph"},
    "stat_ai": {"hr": "Spremnost za AI i strojno čitanje",
                "en": "AI and machine-reading readiness"},
    "sifrarnik_ai": {
        "hr": "Vrste nalaza spremnosti za AI",
        "en": "AI readiness finding types"},
    "stat_trece_strane": {"hr": "Treće usluge", "en": "Third-party services"},
    "analiza_nema": {"hr": "Nema nalaza (vrsta posla nije uključena "
                           "ili analiza još nije obavljena).",
                     "en": "No findings (the job type is not enabled "
                           "or the analysis has not run yet)."},
    "semanticki_tipovi": {"hr": "Semantički tipovi i licence",
                          "en": "Semantic types and licences"},
    "sigurnosni_nalazi": {"hr": "Vrste sigurnosnih i privatnosnih nalaza",
                          "en": "Security and privacy finding types"},
    "trece_usluge": {"hr": "Treće usluge", "en": "Third-party services"},
    "relacije_poveznica": {"hr": "Relacije poveznica",
                           "en": "Link relations"},
    "sifrarnik_portova": {"hr": "Šifrarnik portova",
                          "en": "Port codebook"},
    # skeniranje portova (ADR 0109)
    "stat_portovi": {"hr": "Skeniranje portova",
                     "en": "Port scanning"},
    "portovi_nema": {
        "hr": "Nema zapisa skeniranja portova (vrsta posla nije "
              "uključena ili skeniranje još nije obavljeno).",
        "en": "No port scan record (the job type is not enabled "
              "or the scan has not run yet)."},
    "portovi_ip": {"hr": "IP adresa", "en": "IP address"},
    "portovi_status": {"hr": "Ishod skeniranja",
                       "en": "Scan outcome"},
    "portovi_status_ok": {"hr": "skenirano", "en": "scanned"},
    "portovi_status_filtered": {
        "hr": "vatrozid zabranjuje čitanje portova (filtered)",
        "en": "firewall blocks port reading (filtered)"},
    "portovi_status_kopija": {
        "hr": "isti IP kao druga domena pobiranja, rezultat kopiran",
        "en": "same IP as another domain of the crawling, "
              "result copied"},
    "portovi_status_bez-ip": {"hr": "bez IP adrese",
                              "en": "no IP address"},
    "portovi_status_privatna-ip": {
        "hr": "IP adresa nije javna, nije skenirano",
        "en": "IP address is not public, not scanned"},
    "portovi_status_running": {"hr": "skeniranje u tijeku",
                               "en": "scan in progress"},
    "portovi_status_greska": {"hr": "greška skeniranja",
                              "en": "scan error"},
    "portovi_sazetak": {
        "hr": "Otvoreni / filtrirani / zatvoreni (TCP · UDP)",
        "en": "Open / filtered / closed (TCP · UDP)"},
    "portovi_otvoreni": {"hr": "Otvoreni portovi",
                         "en": "Open ports"},
    "portovi_nema_otvorenih": {"hr": "Nijedan otvoreni port.",
                               "en": "No open ports."},
    "portovi_provjereno": {"hr": "Skenirano", "en": "Scanned at"},
    "portovi_trajanje": {"hr": "Trajanje skeniranja (s)",
                         "en": "Scan duration (s)"},
    "portovi_napomena": {"hr": "Napomena", "en": "Note"},
    "sifrarnik_analiza_opis": {
        "hr": "Nova vrijednost upisuje se automatski kao čeka opis; "
              "naziv i opis hr/en dopunjuju se ovdje.",
        "en": "A new value is registered automatically as waiting "
              "for a description; name and description hr/en are "
              "completed here."},
    "nalaza_broj": {"hr": "Nalaza", "en": "Findings"},
    "graf_opis": {
        "hr": "Čvor je domena/poddomena, strelica je poveznica. "
              "Nazivi domena vide se samo u sustavu; javno samo "
              "agregati bez naziva domena.",
        "en": "A node is a domain/subdomain, an arrow is a link. "
              "Domain names are visible only in the system; "
              "publicly only aggregates without domain names."},
    "graf_sazetak": {"hr": "Bridova / poveznica / izvora / ciljeva",
                     "en": "Edges / links / sources / targets"},
    "graf_top_ciljevi": {"hr": "Najčešći ciljevi poveznica",
                         "en": "Most linked targets"},
    "graf_top_izvori": {"hr": "Domene s najviše izlaznih poveznica",
                        "en": "Domains with most outgoing links"},
    "graf_bridovi": {"hr": "Bridovi grafa", "en": "Graph edges"},
    "graf_izvor": {"hr": "Izvor", "en": "Source"},
    "graf_cilj": {"hr": "Cilj", "en": "Target"},
    "graf_relacija": {"hr": "Relacija", "en": "Relation"},
    "graf_poveznica_broj": {"hr": "Poveznica", "en": "Links"},
    "graf_nema": {"hr": "Za odabrano pobiranje još nema grafa "
                        "poveznica (vrsta posla Graf poveznica).",
                  "en": "There is no link graph yet for the selected "
                        "crawling (Link graph job type)."},
    "graf_cosmograph_domene": {"hr": "Cosmograph: domene/poddomene",
                               "en": "Cosmograph: domains/subdomains"},
    "graf_cosmograph_stranice": {"hr": "Cosmograph: stranice",
                                 "en": "Cosmograph: pages"},
    "graf_cosmograph_opis": {
        "hr": "Interaktivni graf poveznica (Cosmograph, lokalno) "
              "otvara se u novoj kartici preko cijele širine.",
        "en": "The interactive link graph (Cosmograph, local) "
              "opens in a new tab at full width."},
    "graf_cvorova": {"hr": "Čvorova", "en": "Nodes"},
    "graf_bridova_broj": {"hr": "Bridova", "en": "Edges"},
    "graf_skraceno": {
        "hr": "Prikazani su najjači bridovi; ukupno bridova ima više.",
        "en": "The strongest edges are shown; there are more in total."},
    "graf_ucitavanje": {"hr": "Učitavanje grafa…",
                        "en": "Loading the graph…"},
    "graf_cosmograph_greska": {
        "hr": "Podaci za graf nisu učitani. Pokušajte ponovno.",
        "en": "The graph data could not be loaded. Please try again."},
    "graf_razina": {"hr": "Razine", "en": "Levels"},
    "graf_niti": {"hr": "Niti", "en": "Threads"},
    "graf_pocetak": {"hr": "Početak", "en": "Start"},
    "graf_kraj": {"hr": "Kraj", "en": "End"},
    "graf_status": {"hr": "Status", "en": "Status"},
    "graf_trazi_cvor": {"hr": "Traži čvor (dio naziva)",
                        "en": "Search node (part of name)"},
    "graf_samo_hr": {"hr": ".hr čvorovi", "en": ".hr nodes"},
    "graf_vanjski": {"hr": "Vanjski čvorovi", "en": "External nodes"},
    "graf_min_jacina": {"hr": "Najmanja jačina veze",
                        "en": "Minimum link strength"},
    "graf_primijeni": {"hr": "Primijeni filtar", "en": "Apply filter"},
    "graf_ponisti": {"hr": "Poništi", "en": "Reset"},
    "graf_oznake": {"hr": "Oznake čvorova", "en": "Node labels"},
    "graf_cijeli": {"hr": "Cijeli graf", "en": "Whole graph"},
    "graf_izvoz_png": {"hr": "Izvoz PNG", "en": "Export PNG"},
    "graf_panel": {"hr": "Analiza čvora", "en": "Node analysis"},
    "graf_klik_uputa": {
        "hr": "Kliknite čvor: istaknut će se njegove veze i "
              "susjedi. Klik na prazno poništava odabir.",
        "en": "Click a node: its links and neighbours will be "
              "highlighted. Clicking empty space clears it."},
    "graf_najjaci": {"hr": "Najjači čvorovi", "en": "Strongest nodes"},
    "graf_izlazne": {"hr": "Izlazne veze", "en": "Outgoing links"},
    "graf_ulazne": {"hr": "Ulazne veze", "en": "Incoming links"},
    "graf_susjeda": {"hr": "susjeda", "en": "neighbours"},
    "graf_poveznica_ukupno": {"hr": "poveznica ukupno",
                              "en": "links in total"},
    "graf_vrsta_hr": {"hr": ".hr čvor", "en": ".hr node"},
    "graf_vrsta_vanjski": {"hr": "vanjski čvor", "en": "external node"},
    "graf_prikazi_jos": {"hr": "Prikaži još", "en": "Show more"},
    "graf_nema_rezultata": {"hr": "Nema čvora s tim dijelom naziva.",
                            "en": "No node matches that text."},
    "graf_filtar_aktivan": {"hr": "Filtar: {n} čvorova istaknuto",
                            "en": "Filter: {n} nodes highlighted"},
    "graf_veza": {"hr": "Veza", "en": "Link"},
    "graf_jacina": {"hr": "jačina", "en": "strength"},
    "graf_izvoz_opis": {
        "hr": "Izvoz obuhvaća odabrani čvor i susjede, inače "
              "filtrirane čvorove, inače cijeli graf.",
        "en": "Export covers the selected node and neighbours, "
              "otherwise filtered nodes, otherwise the whole graph."},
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
