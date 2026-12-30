"""GDPR anonimizator: maskira OIB, e-poštu i telefon prije pohrane."""
import re

_OIB = re.compile(r"\b\d{11}\b")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_TELEFON = re.compile(r"(?<!\d)(?:\+385|00385|0)[\s/-]?\d{2,3}[\s/-]?\d{3,4}[\s/-]?\d{3,4}(?!\d)")

def anonimiziraj(tekst: str) -> str:
    if not tekst:
        return tekst
    tekst = tekst.replace("\x00", "")  # PostgreSQL text ne prima NUL
    tekst = _EMAIL.sub("[EMAIL]", tekst)
    tekst = _TELEFON.sub("[TELEFON]", tekst)
    tekst = _OIB.sub("[OIB]", tekst)
    return tekst
