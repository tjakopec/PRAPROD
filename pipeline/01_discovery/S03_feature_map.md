# SECTION S03: TECHNICAL FEATURE MAP & SCOPE - PRAPROD.HR

## 1. Mapiranje programskih modula kroz produkcijske faze

Ova tehnička mapa definira opseg funkcija (Features) koje orkestrator mora generirati kao izvršni kod. Sve funkcionalnosti su strogo lokalizirane i podijeljene u tri vala nadziranog izvođenja.

### [FAZA 1]src/crawler/engine.py (Etičko pobiranje i GDPR brana)
* **F-01A: Robots.txt parser**
    * *Opis:* Asinkroni modul koji prije svakog HTTP zahtjeva dohvaća i parsira `/robots.txt` ciljane domene te blokira daljnje pobiranje ako je detektirana zabrana za istraživačke alate.
* **F-01B: Asinkroni Rate-Limiter**
    * *Opis:* Implementacija obvezne vremenske odgode (minimum 2 sekunde) između sukcesivnih zahtjeva prema istom poslužitelju kako bi se spriječilo preopterećenje.
* **F-01C: Hibridni GDPR Anonimizator**
    * *Opis:* Sloj za obradu teksta koji primjenom determinističkih regularnih izraza (Regex) identificira i maskira hrvatske OIB-e (11 znamenki), e-mail adrese i brojeve telefona prije slanja u bazu podataka.

### [FAZA 2] src/analytics/vector_pipeline.py (Vektorizacija i RAG)
* **F-02A: Semantičko komadanje teksta (Chunking)**
    * *Opis:* Razbijanje očišćenog tekstualnog korpusa na logičke odlomke s preklapanjem (overlap) kako bi se očuvao kontekst unutar rečenica.
* **F-02B: Lokalni embedding klijent**
    * *Opis:* Klijent koji komunicira s lokalnim Ollama API-jem i šalje tekstualne komade na transformaciju u vektore (koristeći npr. `nomic-embed-text` ili `bge-m3`).
* **F-02C: pgvector Integracija**
    * *Opis:* SQL klijent koji mapira i upisuje generirane vektore u PostgreSQL tablicu s aktiviranim `vector` proširenjem i postavljenim indeksima za kosinusnu sličnost.

### [FAZA 3] src/interface/docker-compose.yml (Okruženje za istraživače)
* **F-03A: open-webui kontejnerizacija**
    * *Opis:* Konfiguracija web sučelja povezanog izravno na lokalni Ollama socket putem interne Docker mreže.
* **F-03B: Persistent Storage mapping**
    * *Opis:* Mapiranje NVMe/SSD lokalnih direktorija unutar Docker volumena kako bi prikupljeni podaci i povijest analiza preživjeli ponovno podizanje kontejnera.

---

## 2. MVP Matrica programskih zahtjeva (Frozen)

| ID funkcije | Naziv funkcije | Prioritet (MoSCoW) | Ciljna datoteka | Validacijski uvjet za Injector |
| :--- | :--- | :--- | :--- | :--- |
| **F-01A** | Robots.txt parser | **Must Have** | `src/crawler/engine.py` | Kod ne smije slati zahtjeve ako robots.txt brani pristup. |
| **F-01C** | GDPR Anonimizator | **Must Have** | `src/crawler/engine.py` | Regex mora uspješno zamijeniti testni OIB sa `[ANONYMIZED]`. |
| **F-02B** | Lokalni embedding | **Must Have** | `src/analytics/vector_pipeline.py` | URL endpoint mora biti isključivo lokalni localhost/Ollama. |
| **F-03B** | Trajna pohrana (Volumes) | **Must Have** | `src/interface/docker-compose.yml` | Baza podataka mora imati mapiran lokalni volumen za podatke. |
| **F-02D** | Vision-gestalt analiza | *Could Have* | Kasnije faze (RP3) | Analiza vizualnih elemenata dizajna putem lokalnog multimodalnog LLM-a. |

---

## 3. Izvan opsega (Strictly Out of Scope)

Kako bi se očuvala stabilnost lokalnog hardvera i pravna usklađenost projekta `praprod.hr`, sljedeće stavke su strogo izbačene iz opsega generiranja koda:
1.  **Eksterni Cloud API pozivi:** Bilo kakva integracija s OpenAI, Anthropic ili vanjskim servisima za embeddinge bit će presretnuta i odbačena od strane Injectora.
2.  **Duboko rekurzivno pobiranje (Deep Crawling):** Kod se ograničava isključivo na dohvat početne stranice (Level 1) svake domene iz CARNET-ovog popisa.
3.  **Aktivno skeniranje ranjivosti:** Zabranjeno je generiranje koda koji obavlja penetracijska testiranja ili intruzivne provjere poslužitelja. Dozvoljena je isključivo pasivna analiza HTTP zaglavlja.

---

## 4. Status ovisnosti i most prema Fazi 1

* **Preduvjet:** Uloge (S02) i Arhitektonska specifikacija (`dist/spec.md`) su uspješno definirane i zamrznute.
* **Akcija:** Spremanjem ove datoteke rješava se ovisnost za modul `S03_feature_map`. Sljedeći korak orkestratora je generiranje izvršnog koda za **Fazu 1** u `src/crawler/engine.py`.