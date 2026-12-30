# ADR 0015: Ploča poslova s procjenom vremena

Na vrhu nadzorne ploče, samo prijavljenima, sažetak svih poslova u
redu čekanja (pobiranje, embedding, OCR/vision, snimke, Lighthouse)
s okvirnom procjenom iz tempa zadnjeg sata, razrada po vrsti i
grafovi preostalog i završenog po satu. Poslovi rade usporedo pa je
ukupna procjena najdulja vrsta. Embedding tempo mjeri se od
migracije 008 (`embedded_at` okidač); do prvog sata mjerenja koristi
se izmjereni tempo servisa. Javna ploča ovo ne prikazuje.
