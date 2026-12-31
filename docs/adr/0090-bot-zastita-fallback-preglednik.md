# ADR 0090: Bot zaštita (403) i fallback pravim preglednikom

Datum: 2026-12-31

## Kontekst

Vlasnik je primijetio da za https://www.057info.hr/ u pobiranju piše
403, a stranicu uredno otvori u pregledniku. Uzrok nije pravo pristupa
ni greška poslužitelja nego Cloudflare bot zaštita: zaglavlje
`Cf-Mitigated: challenge` i JS provjera („Just a moment…“). Preglednik
provjeru prođe, crawler bez JavaScripta ne može. U bazi je 7 takvih
hostova (057info.hr, bauhaus.hr, jeftinije.hr, notino.hr,
slobodnadalmacija.hr, spar.hr, xxxlesnina.hr).

## Odluka

- Dohvat šalje potpunija, ali poštena zaglavlja (Accept,
  Accept-Language hr, gzip uz raspakiranje), uz isti identificirajući
  PRAPROD User-Agent — bez lažnog predstavljanja kao preglednik.
- Odgovor 403/429/503 s oznakama JS provjere prepoznaje se kao
  **bot zaštita**, ne kao pravo pristupa; tako se objašnjava i u
  statistici domene.
- Stranica s bot zaštitom jednom se dohvati **pravim preglednikom**
  (Playwright Chromium, koji već radi snimke), s istim poštenim
  User-Agentom i uz robots.txt / razmak po hostu. Ako se učita,
  pobire se normalno uz napomenu da je prošla fallbackom.
- Interaktivna provjera (CAPTCHA/Turnstile klik) **ne rješava se
  automatski**: bilježi se nalaz „bot zaštita“ i ide se dalje, kao
  kod HTTP statusa dokumenata (ADR 0088).
- Trajno rješenje za takve domene je da vlasnik mrežnog mjesta
  dopusti PRAPROD crawler u pravilima zaštite; to piše u napomeni.
