import pytest

from claims_copilot.privacy import redact


@pytest.mark.parametrize("text,label", [
    ("mi DNI es 12345678Z", "DNI"),
    ("NIE X1234567L", "DNI"),
    ("escribid a ana.garcia@correo.es", "EMAIL"),
    ("llamadme al 612 345 678", "TELEFONO"),
    ("o al +34 612345678", "TELEFONO"),
    ("cuenta ES91 2100 0418 4502 0005 1332", "IBAN"),
    ("tarjeta 4111 1111 1111 1111", "TARJETA"),
])
def test_detects_personal_data(text, label):
    redacted, labels = redact(text)
    assert labels == [label] and f"[{label}]" in redacted


@pytest.mark.parametrize("text", [
    "Mi póliza es la NH-100029 y el siniestro 2026-AU-0107",
    "El Kia 0550 MNT tuvo un golpe",
    "Ley 50/1980, art. 16; presupuesto de 8.500 euros",
])
def test_keeps_business_identifiers(text):
    assert redact(text) == (text, [])


def test_every_iban_in_the_dataset_is_redacted():
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "data" / "emails" / "emails.jsonl"
    for line in open(path, encoding="utf-8"):
        body = json.loads(line)["body"]
        if "ES" in body and any(ch.isdigit() for ch in body):
            redacted, _ = redact(body)
            assert "2100" not in redacted
