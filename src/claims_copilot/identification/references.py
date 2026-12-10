"""Extracción determinista de referencias que aparecen literalmente en un email.

Para lo que tiene un formato fijo (números de póliza, de siniestro, matrículas)
una expresión regular es más fiable, rápida y barata que un LLM.
"""

import re
from dataclasses import dataclass, field

POLICY_RE = re.compile(r"\bN[HA]-\d{6}\b", re.I)
CLAIM_RE = re.compile(r"\b20\d{2}-(?:HG|AU)-\d{4}\b", re.I)
# Matrícula española actual: 4 dígitos + 3 consonantes (sin vocales, Ñ ni Q).
PLATE_RE = re.compile(r"\b(\d{4})[\s-]?([BCDFGHJKLMNPRSTVWXYZ]{3})\b", re.I)


@dataclass
class References:
    policy_numbers: list[str] = field(default_factory=list)
    claim_numbers: list[str] = field(default_factory=list)
    plates: list[str] = field(default_factory=list)


def _unique(items):
    return list(dict.fromkeys(items))


def extract_references(text: str) -> References:
    return References(
        policy_numbers=_unique(m.upper() for m in POLICY_RE.findall(text)),
        claim_numbers=_unique(m.upper() for m in CLAIM_RE.findall(text)),
        plates=_unique(f"{digits} {letters.upper()}" for digits, letters in PLATE_RE.findall(text)),
    )
