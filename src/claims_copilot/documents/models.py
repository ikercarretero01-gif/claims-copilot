"""Datos que se extraen de una factura o presupuesto adjunto."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class InvoiceData(BaseModel):
    doc_type: Literal["factura", "presupuesto", "otro"] = "factura"
    supplier_name: str | None = Field(default=None, description="Empresa que emite el documento")
    supplier_tax_id: str | None = Field(default=None, description="NIF o CIF del emisor, tal como aparece")
    number: str | None = Field(default=None, description="Número de factura o presupuesto")
    issue_date: date | None = None
    concept: str | None = Field(default=None, description="Descripción breve del trabajo o producto")
    base_amount: float | None = Field(default=None, description="Base imponible en euros")
    vat_rate: float | None = Field(default=None, description="Tipo de IVA en %, p. ej. 21")
    vat_amount: float | None = None
    total: float | None = Field(default=None, description="Importe total en euros")


class ExtractionResult(BaseModel):
    data: InvoiceData | None
    engine: str                                  # "gemini" | "azure_document_intelligence"
    confidence: dict[str, float] = {}            # por campo, si el motor la da
    error: str | None = None
