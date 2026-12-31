# ADR 0069 — GPU mjerenje: NVML pričuva bez restarta stroja

Datum: 2026-12-31. Status: prihvaćeno (vlasnik odobrio popravak).

## Kontekst

Ekran Poslužitelj pokazivao je „nema podatka“ za GPU iako
`nvidia-smi` postoji. Uzrok: ažuriranje NVIDIA drivera bez restarta
stroja — učitani kernel modul 580.196.07, instalirane korisničke
biblioteke 580.196.11. NVML tu razliku ne tolerira i `nvidia-smi`
pada s kodom 18 („Failed to initialize NVML: Driver/library version
mismatch“). Poruka ide na stdout, a `scripts/mjerenje_servera.py`
bilježio je samo stderr, pa je u bazi stajalo `{"greska": ""}`.
Restart stroja nije opcija bez fizičkog pristupa vlasnika; CUDA
inače radi (embedding workeri), samo NVML odbija.

## Odluka

- `gpu()` grešku bilježi iz stdout+stderr i nikad praznu (pričuva je
  izlazni kod).
- Kad obični `nvidia-smi` padne, mjerenje ga ponavlja s
  `LD_LIBRARY_PATH` na direktorij s NVML bibliotekom usklađenom s
  učitanim modulom (`/opt/praprod/nvml-<verzija>`, nadjačivo
  varijablom `PRAPROD_NVML_DIR`). Biblioteka je izvan sustava, ništa
  se ne instalira.
- `ops/preuzmi-nvml.sh` ponovljivo priprema pričuvu: verziju čita
  iz `/proc/driver/nvidia/version`, preuzima službeni Ubuntu paket
  `libnvidia-compute-580-server` iste verzije, izdvaja samo
  `libnvidia-ml.so.<verzija>` i provjerava `nvidia-smi` s njom.
- Nakon budućeg restarta stroja prvi pokušaj prolazi sam i pričuva
  se više ne koristi; može se obrisati.

## Posljedice

Poslužitelj opet pokazuje obje GPU (iskorištenost, VRAM,
temperatura, snaga) bez restarta stroja. Ako pričuve nema ili ni
ona ne radi, u bazi ostaje stvarna poruka greške umjesto prazne.
