# ADR 0011: Praćenje postkvantne spremnosti servera domena

Status: prihvaćena (vlasnik, 2026-12-30)

## Kontekst

OpenSSL 3.0 na ffosaiju nema MLKEM grupe; spremnost .hr servera za
postkvantnu kriptografiju je istraživačka tema projekta.

## Odluka

Tablica domain_pq_tls (FK crawling_domain, povijest po valovima).
Mjerenje scripts/postkvantna_provjera.py: vlastita TLS 1.3 ClientHello
proba za X25519MLKEM768 (0x11ec) i X25519Kyber768Draft00 (0x6399) s
valjanim ML-KEM-768 encapsulation-key formatom (provjereno na
google.com/cloudflare.com: podržano; ffos.unios.hr: nije), TLS
verzija/cipher, certifikat i algoritmi. Ekran /postkvantna, API
list_pq_tls/pq_aggregates.
