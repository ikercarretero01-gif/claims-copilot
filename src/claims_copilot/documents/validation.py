"""Validaciones deterministas de una factura extraída.

Un extractor (OCR, Document Intelligence o un LLM) puede leer mal un número o,
en el caso del LLM, inventarlo. Estas comprobaciones no dependen del extractor:
si los números no cuadran o el CIF no es válido, el documento va a revisión.
"""

from __future__ import annotations

import re
from datetime import date

from .models import InvoiceData

CIF_LETTERS = "ABCDEFGHJNPQRSUVW"
NIF_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"


def cif_control(letter_and_digits: str) -> int:
    """Dígito de control (0-9) de un CIF a partir de la letra inicial y los 7 dígitos."""
    digits = letter_and_digits[1:8]
    even = sum(int(d) for d in digits[1::2])
    odd = sum(sum(divmod(int(d) * 2, 10)) for d in digits[0::2])
    return (10 - (even + odd) % 10) % 10


def tax_id_is_valid(value: str) -> bool:
    s = re.sub(r"[\s.-]", "", value).upper()
    if re.fullmatch(r"\d{8}[A-Z]", s):                                    # NIF de persona
        return NIF_LETTERS[int(s[:8]) % 23] == s[8]
    if re.fullmatch(rf"[{CIF_LETTERS}]\d{{7}}[0-9A-J]", s):              # CIF de empresa
        c = cif_control(s)
        as_digit, as_letter = str(c), "JABCDEFGHI"[c]
        if s[0] in "ABEH":          # sociedades anónimas, limitadas...: control numérico
            return s[8] == as_digit
        if s[0] in "PQRSNW":        # organismos públicos, extranjeras...: control con letra
            return s[8] == as_letter
        return s[8] in (as_digit, as_letter)
    return False


def validate_invoice(data: InvoiceData, received_on: date, tolerance: float = 0.02) -> list[str]:
    issues = []
    if not data.total:
        issues.append("No se ha podido leer el importe total")
    if data.supplier_tax_id and not tax_id_is_valid(data.supplier_tax_id):
        issues.append(f"El NIF/CIF del emisor ({data.supplier_tax_id}) no es válido")
    if not data.supplier_tax_id:
        issues.append("No consta el NIF/CIF del emisor")
    if data.base_amount is not None and data.vat_amount is not None and data.total is not None:
        if abs(data.base_amount + data.vat_amount - data.total) > tolerance:
            issues.append(f"Base ({data.base_amount:.2f}) + IVA ({data.vat_amount:.2f}) no suma el total ({data.total:.2f})")
    if data.base_amount and data.vat_rate is not None and data.vat_amount is not None:
        if abs(data.base_amount * data.vat_rate / 100 - data.vat_amount) > max(tolerance, 0.01 * data.vat_amount):
            issues.append(f"El IVA ({data.vat_amount:.2f}) no corresponde al {data.vat_rate:g} % de la base")
    if data.issue_date and data.issue_date > received_on:
        issues.append(f"Fecha del documento ({data.issue_date}) posterior a la recepción del email")
    return issues
