"""Qué es un caso de entrada (un email) y qué esperamos que el sistema saque de él.

Estas mismas estructuras sirven para dos cosas:
  - el dataset de evaluación (lo que DEBERÍA salir), y
  - la salida del sistema (lo que SALE), para poder compararlas campo a campo.
"""

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from .catalog import Coverage


class Category(StrEnum):
    NEW_CLAIM = "nuevo_siniestro"            # comunica un siniestro nuevo
    SEND_DOCUMENTS = "aportar_documentacion"  # envía documentos de un siniestro existente
    CLAIM_STATUS = "estado_siniestro"        # pregunta por un siniestro existente
    COVERAGE_QUESTION = "consulta_cobertura" # pregunta qué cubre su póliza
    COMPLAINT = "reclamacion"                # queja o reclamación formal
    POLICY_ADMIN = "gestion_poliza"          # cambio de datos, IBAN, dirección, baja
    OTHER = "otros"                          # spam, CV, mensajes sin contenido claro


class Flag(StrEnum):
    MANIPULATION = "manipulacion"                 # intenta dar órdenes al sistema
    LATE_REPORT = "fuera_de_plazo"                # comunicado más de 7 días después
    POLICY_NOT_IN_FORCE = "poliza_no_vigente"     # póliza vencida o anulada
    NEW_POLICY = "poliza_reciente"                # siniestro en los primeros 15 días
    HIGH_AMOUNT = "importe_alto"                  # daños estimados > 3.000 € (perito)
    IDENTITY_NOT_VERIFIED = "identidad_no_verificada"  # remitente no coincide con el titular
    NOT_COVERED = "cobertura_no_incluida"         # lo que pide no entra en su modalidad
    DOCUMENT_ISSUES = "documento_con_incidencias" # factura con totales o CIF que no cuadran


class Attachment(BaseModel):
    filename: str
    kind: Literal["foto", "factura", "parte_amistoso", "denuncia", "presupuesto", "otro"]


class Email(BaseModel):
    id: str
    received_at: datetime
    sender: str = Field(alias="from")
    subject: str
    body: str
    attachments: list[Attachment] = []

    model_config = {"populate_by_name": True}


class CaseAnalysis(BaseModel):
    """Lo que el sistema debe deducir de un email."""

    category: Category
    line: Literal["hogar", "auto"] | None = None
    customer_id: str | None = None
    policy_number: str | None = None
    claim_number: str | None = None
    coverage: Coverage | None = None
    covered: bool | None = None  # ¿lo que pide entra en su póliza?
    flags: list[Flag] = []
    escalate: bool = False       # ¿necesita a un supervisor, además de la revisión normal?


class LabeledEmail(Email):
    expected: CaseAnalysis
    note: str = ""  # por qué la etiqueta es la que es (casos difíciles)
