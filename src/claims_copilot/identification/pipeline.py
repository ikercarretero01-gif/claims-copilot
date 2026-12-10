"""Identificación híbrida: reglas primero, agente solo cuando las reglas no bastan.

Medido en el conjunto de desarrollo: reglas y agente aciertan lo mismo (93,5 %)
pero fallan en casos distintos; el agente tarda ~19 s y ~3 llamadas al LLM por
email, las reglas ~0. Combinarlos da lo mejor de ambos y usa el LLM solo en
una minoría de emails (ver evals/results/identification_hybrid_dev.json).
"""

from __future__ import annotations

from collections.abc import Callable

from ..domain.cases import Category, Email
from ..repository import InsuranceRepository
from .models import Identification
from .rules import CLAIM_CATEGORIES, CUSTOMER_LEVEL, identify_by_rules


def needs_agent(ident: Identification, category: Category, repo: InsuranceRepository) -> str | None:
    """Devuelve el motivo por el que las reglas no bastan, o None si su resultado es suficiente."""
    if category == Category.OTHER:
        return None
    if ident.customer_id is None:
        return "remitente no registrado"
    if category in CLAIM_CATEGORIES and ident.claim_number is None:
        return "siniestro no determinado"
    if ident.policy_number is None and category not in CUSTOMER_LEVEL:
        if len(repo.policies_for_customer(ident.customer_id)) > 1:
            return "varias pólizas posibles"
    return None


def identify(
    email: Email,
    category: Category,
    line: str | None,
    repo: InsuranceRepository,
    run_agent: Callable[[Email, Category, str | None], Identification],
) -> tuple[Identification, str | None]:
    """Devuelve la identificación y, si se usó el agente, el motivo."""
    ident = identify_by_rules(email, category, line, repo)
    reason = needs_agent(ident, category, repo)
    if reason is None:
        return ident, None
    return run_agent(email, category, line), reason
