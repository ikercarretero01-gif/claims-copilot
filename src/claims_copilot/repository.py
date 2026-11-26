"""Acceso a los datos de la aseguradora.

El resto del sistema (el agente, las herramientas) solo conoce la interfaz
`InsuranceRepository`. Hoy los datos vienen de ficheros JSON; en la fase 6
vendrán de PostgreSQL, y en un cliente real, de su sistema de pólizas. Cambiar
el origen no obliga a tocar el agente.
"""

import json
import unicodedata
from pathlib import Path
from typing import Protocol

from .domain.models import Claim, Customer, Policy

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def _normalize_plate(plate: str) -> str:
    return plate.replace(" ", "").replace("-", "").upper()


def _name_tokens(text: str) -> set[str]:
    plain = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")
    return {t for t in plain.replace("-", " ").split() if len(t) > 2}


class InsuranceRepository(Protocol):
    def get_customer(self, customer_id: str) -> Customer | None: ...
    def find_customer_by_email(self, email: str) -> Customer | None: ...
    def search_customers_by_name(self, name: str) -> list[Customer]: ...
    def get_policy(self, policy_number: str) -> Policy | None: ...
    def policies_for_customer(self, customer_id: str) -> list[Policy]: ...
    def find_policy_by_plate(self, plate: str) -> Policy | None: ...
    def get_claim(self, claim_number: str) -> Claim | None: ...
    def claims_for_customer(self, customer_id: str) -> list[Claim]: ...


class JsonRepository:
    """Implementación sobre los ficheros generados por scripts/generate_data.py."""

    def __init__(self, data_dir: Path = DATA_DIR):
        def load(name, model):
            raw = json.loads((data_dir / f"{name}.json").read_text(encoding="utf-8"))
            return [model.model_validate(item) for item in raw]

        self.customers = {c.id: c for c in load("customers", Customer)}
        self.policies = {p.policy_number: p for p in load("policies", Policy)}
        self.claims = {c.claim_number: c for c in load("claims", Claim)}

    def get_customer(self, customer_id: str) -> Customer | None:
        return self.customers.get(customer_id)

    def find_customer_by_email(self, email: str) -> Customer | None:
        email = email.strip().lower()
        return next((c for c in self.customers.values() if c.email.lower() == email), None)

    def search_customers_by_name(self, name: str) -> list[Customer]:
        """Clientes cuyo nombre contiene al menos dos de las palabras buscadas (sin tildes)."""
        wanted = _name_tokens(name)
        if not wanted:
            return []
        needed = min(2, len(wanted))
        return [c for c in self.customers.values() if len(wanted & _name_tokens(c.full_name)) >= needed]

    def get_policy(self, policy_number: str) -> Policy | None:
        return self.policies.get(policy_number.strip().upper())

    def policies_for_customer(self, customer_id: str) -> list[Policy]:
        return [p for p in self.policies.values() if p.customer_id == customer_id]

    def find_policy_by_plate(self, plate: str) -> Policy | None:
        target = _normalize_plate(plate)
        return next(
            (p for p in self.policies.values() if p.vehicle and _normalize_plate(p.vehicle.plate) == target),
            None,
        )

    def get_claim(self, claim_number: str) -> Claim | None:
        return self.claims.get(claim_number.strip().upper())

    def claims_for_customer(self, customer_id: str) -> list[Claim]:
        return [c for c in self.claims.values() if c.customer_id == customer_id]
