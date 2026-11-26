"""Herramientas que el agente puede pedir usar para identificar cliente, póliza y siniestro.

Dos principios de seguridad, aplicados en código:
  1. Minimización de datos (RGPD): las herramientas devuelven solo lo necesario
     para identificar. Nunca DNI, IBAN, teléfono ni dirección.
  2. Mínimo privilegio: son de solo lectura, y un siniestro de otra persona
     no revela su contenido al agente.
"""

from __future__ import annotations

from langchain_core.tools import StructuredTool

from ..domain.models import Claim, Customer, Policy
from ..repository import InsuranceRepository


def _customer(c: Customer) -> dict:
    return {"customer_id": c.id, "nombre": c.full_name}


def _policy(p: Policy) -> dict:
    data = {
        "policy_number": p.policy_number, "customer_id": p.customer_id, "ramo": p.line,
        "modalidad": p.plan, "estado": p.status.value,
        "inicio": str(p.start_date), "fin": str(p.end_date),
    }
    if p.vehicle:
        data["vehiculo"] = f"{p.vehicle.make} {p.vehicle.model} ({p.vehicle.plate})"
    return data


def _claim(c: Claim, repo: InsuranceRepository) -> dict:
    return {
        "claim_number": c.claim_number, "policy_number": c.policy_number,
        "ramo": repo.get_policy(c.policy_number).line, "cobertura": c.coverage.value,
        "descripcion": c.description, "estado": c.status.value, "fecha": str(c.occurred_on),
    }


def make_tools(repo: InsuranceRepository, sender_customer_id: str | None) -> list[StructuredTool]:
    """Crea las herramientas para un email concreto (conocen quién es el remitente)."""

    def buscar_remitente() -> dict:
        """Indica si el remitente del email es un cliente registrado y quién es. El email del
        remitente lo conoce el sistema: no hace falta (ni se envía) al modelo."""
        c = repo.get_customer(sender_customer_id) if sender_customer_id else None
        return _customer(c) if c else {"resultado": "el remitente no es un email registrado de ningún cliente"}

    def buscar_clientes_por_nombre(nombre: str) -> dict:
        """Busca clientes por nombre y apellidos. Útil si el remitente no es un email registrado pero se identifica por su nombre."""
        found = repo.search_customers_by_name(nombre)
        return {"candidatos": [_customer(c) for c in found[:5]]}

    def consultar_poliza(policy_number: str) -> dict:
        """Devuelve los datos básicos de una póliza a partir de su número (NH-xxxxxx hogar, NA-xxxxxx auto)."""
        p = repo.get_policy(policy_number)
        return _policy(p) if p else {"resultado": f"la póliza {policy_number} no existe"}

    def buscar_poliza_por_matricula(matricula: str) -> dict:
        """Busca la póliza de auto de un vehículo por su matrícula."""
        p = repo.find_policy_by_plate(matricula)
        return _policy(p) if p else {"resultado": f"ninguna póliza con la matrícula {matricula}"}

    def listar_polizas_cliente(customer_id: str) -> dict:
        """Lista las pólizas de un cliente."""
        return {"polizas": [_policy(p) for p in repo.policies_for_customer(customer_id)]}

    def listar_siniestros_cliente(customer_id: str) -> dict:
        """Lista los siniestros existentes de un cliente, con su descripción y estado."""
        return {"siniestros": [_claim(c, repo) for c in repo.claims_for_customer(customer_id)]}

    def consultar_siniestro(claim_number: str) -> dict:
        """Devuelve un siniestro existente a partir de su número (formato AAAA-HG-NNNN o AAAA-AU-NNNN)."""
        c = repo.get_claim(claim_number)
        if not c:
            return {"resultado": f"el siniestro {claim_number} no existe"}
        if c.customer_id != sender_customer_id:
            # Protección de datos: no se revela el contenido de un siniestro ajeno.
            return {"claim_number": c.claim_number, "existe": True, "pertenece_al_remitente": False}
        return {**_claim(c, repo), "pertenece_al_remitente": True}

    functions = [
        buscar_remitente, buscar_clientes_por_nombre, consultar_poliza,
        buscar_poliza_por_matricula, listar_polizas_cliente, listar_siniestros_cliente, consultar_siniestro,
    ]
    return [StructuredTool.from_function(f) for f in functions]
