"""Tests de validación de facturas y del mapeo de Azure Document Intelligence (sin red)."""

from datetime import date
from types import SimpleNamespace as NS

from claims_copilot.documents.extractors import AzureDocumentIntelligenceExtractor, map_invoice_fields
from claims_copilot.documents.models import InvoiceData
from claims_copilot.documents.validation import tax_id_is_valid, validate_invoice


def test_tax_ids():
    assert tax_id_is_valid("B53487120")        # CIF de S.L. (control numérico)
    assert not tax_id_is_valid("B53487121")
    assert tax_id_is_valid("12345678Z")        # NIF de persona
    assert not tax_id_is_valid("B12345678")


def test_validation_catches_bad_totals_and_future_dates():
    ok = InvoiceData(supplier_tax_id="B53487120", base_amount=314.05, vat_rate=21, vat_amount=65.95, total=380.0,
                     issue_date=date(2026, 11, 19))
    assert validate_invoice(ok, date(2026, 11, 20)) == []
    bad = ok.model_copy(update={"total": 400.0, "issue_date": date(2026, 12, 1)})
    issues = validate_invoice(bad, date(2026, 11, 20))
    assert any("no suma" in i for i in issues) and any("posterior" in i for i in issues)


def field(confidence, **value):
    attrs = dict(value_currency=None, value_date=None, value_number=None, value_string=None, content=None)
    attrs.update(value)
    return NS(confidence=confidence, **attrs)


def test_map_document_intelligence_fields():
    fields = {
        "VendorName": field(0.97, value_string="Fontanería Levante S.L."),
        "VendorTaxId": field(0.91, value_string="B 53487120"),
        "InvoiceDate": field(0.95, value_date=date(2026, 11, 19)),
        "SubTotal": field(0.93, value_currency=NS(amount=314.05)),
        "TotalTax": field(0.92, value_currency=NS(amount=65.95)),
        "InvoiceTotal": field(0.98, value_currency=NS(amount=380.0)),
    }
    data, confidence = map_invoice_fields(fields)
    assert data.supplier_tax_id == "B53487120" and data.total == 380.0 and data.vat_rate == 21
    assert confidence["total"] == 0.98 and confidence["supplier_tax_id"] == 0.91


def test_azure_extractor_with_fake_client(tmp_path):
    doc = tmp_path / "f.png"
    doc.write_bytes(b"fake")

    class FakeClient:
        def begin_analyze_document(self, model_id, body, pages=None, locale=None):
            assert model_id == "prebuilt-invoice" and pages == "1"
            fields = {"InvoiceTotal": field(0.99, value_currency=NS(amount=200.0))}
            return NS(result=lambda: NS(documents=[NS(fields=fields)]))

    result = AzureDocumentIntelligenceExtractor("https://x", "k", client=FakeClient()).extract(doc)
    assert result.engine == "azure_document_intelligence" and result.data.total == 200.0
    assert result.confidence == {"total": 0.99}
