"""Anonimización de datos personales antes de enviar texto a un LLM externo.

Principio de minimización (art. 5.1.c RGPD): el modelo no necesita el DNI, el
IBAN ni el teléfono del cliente para clasificar un email o valorar una
cobertura, así que no se le envían. El código interno sí trabaja con el texto
original (lo necesita para buscar en la base de datos).

Decisión consciente: los números de póliza, siniestro y las matrículas NO se
anonimizan. Son identificadores de negocio necesarios para la tarea y por sí
solos no identifican a una persona fuera del sistema de la aseguradora.
Limitación: no detecta nombres ni direcciones (requeriría un modelo NER).
"""

from __future__ import annotations

import re
from dataclasses import dataclass


def luhn_is_valid(value: str) -> bool:
    digits = [int(d) for d in re.sub(r"\D", "", value)]
    if not 13 <= len(digits) <= 19:
        return False
    total = sum(d if i % 2 == 0 else (d * 2 - 9 if d * 2 > 9 else d * 2) for i, d in enumerate(reversed(digits)))
    return total % 10 == 0


@dataclass(frozen=True)
class _Detector:
    label: str
    pattern: re.Pattern
    validator: object = None


# Orden: primero lo más largo y específico, para que un IBAN no se detecte como teléfono.
DETECTORS = (
    _Detector("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    # Un IBAN mal escrito sigue siendo un dato bancario: se anonimiza aunque no valide.
    _Detector("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?:[ -]?[A-Z0-9]{4}){3,7}(?:[ -]?[A-Z0-9]{1,3})?\b", re.I)),
    _Detector("TARJETA", re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)"), luhn_is_valid),
    _Detector("DNI", re.compile(r"(?<!\w)(?:\d{8}|[XYZ][ -]?\d{7})[ -]?[A-Z](?!\w)", re.I)),
    _Detector("TELEFONO", re.compile(r"(?<![\d+])(?:(?:\+|00)34[\s-]?)?[6789](?:[\s-]?\d){8}(?!\d)")),
)


def redact(text: str) -> tuple[str, list[str]]:
    """Sustituye datos personales por [ETIQUETA]. Devuelve el texto y las etiquetas encontradas."""
    spans: list[tuple[int, int, str]] = []
    for det in DETECTORS:
        for m in det.pattern.finditer(text):
            start, end = m.span()
            if any(start < e and s < end for s, e, _ in spans):
                continue
            if det.validator and not det.validator(m.group()):
                continue
            spans.append((start, end, det.label))
    out = text
    for start, end, label in sorted(spans, reverse=True):
        out = out[:start] + f"[{label}]" + out[end:]
    return out, [label for _, _, label in sorted(spans)]
