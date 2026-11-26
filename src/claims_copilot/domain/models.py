"""Modelo de datos del dominio asegurador.

Pydantic valida cada registro al cargarlo: si un dato sintético o, más
adelante, uno que venga de una base de datos está mal formado, falla al
entrar y no en mitad de una conversación con el LLM.
"""

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from .catalog import Coverage


class Customer(BaseModel):
    id: str
    full_name: str
    nif: str
    email: str
    phone: str
    iban: str
    address: str
    postal_code: str
    city: str
    customer_since: date


class PolicyStatus(StrEnum):
    ACTIVE = "vigente"
    CANCELLED = "anulada"
    EXPIRED = "vencida"


class Vehicle(BaseModel):
    make: str
    model: str
    plate: str
    year: int


class Policy(BaseModel):
    policy_number: str
    customer_id: str
    line: Literal["hogar", "auto"]
    plan: str
    status: PolicyStatus
    start_date: date
    end_date: date
    annual_premium: float
    deductible: int
    coverages: list[Coverage]
    # Solo hogar
    insured_address: str | None = None
    building_sum: int | None = None
    contents_sum: int | None = None
    # Solo auto
    vehicle: Vehicle | None = None

    def is_in_force(self, on: date) -> bool:
        """¿La póliza cubre un hecho ocurrido en esa fecha?"""
        return self.status == PolicyStatus.ACTIVE and self.start_date <= on <= self.end_date


class ClaimStatus(StrEnum):
    OPEN = "abierto"
    PENDING_DOCS = "pendiente_documentacion"
    ASSESSMENT = "en_peritacion"
    APPROVED = "aprobado"
    PAID = "pagado"
    REJECTED = "rechazado"
    CLOSED = "cerrado"


class Claim(BaseModel):
    claim_number: str
    policy_number: str
    customer_id: str
    occurred_on: date
    reported_on: date
    coverage: Coverage
    description: str
    status: ClaimStatus
    estimated_amount: float = Field(ge=0)
    last_update: date
    pending_documents: list[str] = []
