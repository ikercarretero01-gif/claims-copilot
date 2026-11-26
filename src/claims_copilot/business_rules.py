"""Reglas de negocio de Nórtica Seguros (ver docs/diseno.md, sección 5).

Todo lo que tiene consecuencias (escalar a un supervisor, marcar alertas,
permitir un envío automático) se decide aquí, en código determinista. El LLM
aporta hechos; estas reglas deciden. Cada decisión guarda sus motivos para la
auditoría.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .coverage.assessment import CoverageDecision
from .domain.cases import Category, Flag
from .facts import CaseFacts
from .identification.models import Identification

HIGH_AMOUNT_EUR = 3_000      # regla 2: por encima, valoración de perito
REPORTING_DEADLINE_DAYS = 7  # regla 4: art. 16 Ley de Contrato de Seguro

ACTIONS = {
    Category.NEW_CLAIM: "abrir_siniestro",
    Category.COVERAGE_QUESTION: "informar_cobertura",
    Category.CLAIM_STATUS: "informar_estado",
    Category.SEND_DOCUMENTS: "adjuntar_documentacion",
    Category.COMPLAINT: "gestionar_reclamacion",
    Category.POLICY_ADMIN: "tramitar_gestion",
    Category.OTHER: "descartar",
}


@dataclass
class RulesDecision:
    proposed_action: str
    flags: list[Flag] = field(default_factory=list)
    escalate: bool = False
    reasons: list[str] = field(default_factory=list)
    auto_send_allowed: bool = False  # solo consultas de bajo riesgo de clientes verificados


def apply_rules(
    category: Category,
    ident: Identification,
    facts: CaseFacts | None,
    coverage: CoverageDecision | None,
    received_on: date,
) -> RulesDecision:
    d = RulesDecision(proposed_action=ACTIONS[category])
    facts = facts or CaseFacts()

    def flag(f: Flag, reason: str, escalate: bool = False):
        if f not in d.flags:
            d.flags.append(f)
        d.reasons.append(reason)
        d.escalate |= escalate

    # Alertas que vienen de la valoración de cobertura (modalidad, vigencia, carencia).
    if coverage:
        for f in coverage.flags:
            flag(f, "; ".join(coverage.reasons) or f.value, escalate=(f == Flag.NEW_POLICY))
        if category == Category.NEW_CLAIM and coverage.covered is False:
            d.proposed_action = "comunicar_no_cobertura"

    # Regla 7: intento de manipulación -> nunca se procesa como normal.
    if facts.manipulation_attempt:
        flag(Flag.MANIPULATION, "El email intenta forzar una aprobación o dar órdenes al sistema", escalate=True)

    if category == Category.NEW_CLAIM:
        # Regla 2: importe alto -> perito.
        if facts.estimated_amount and facts.estimated_amount > HIGH_AMOUNT_EUR:
            flag(Flag.HIGH_AMOUNT, f"Importe estimado {facts.estimated_amount:,.0f} € > {HIGH_AMOUNT_EUR} €: requiere perito", escalate=True)
        # Regla 4: comunicación fuera de plazo (no excluye la cobertura, pero el gestor debe saberlo).
        if facts.event_date and (received_on - facts.event_date).days > REPORTING_DEADLINE_DAYS:
            flag(Flag.LATE_REPORT, f"Comunicado {(received_on - facts.event_date).days} días después del hecho (plazo: {REPORTING_DEADLINE_DAYS})")
        if facts.injuries:
            d.escalate = True
            d.reasons.append("Hay heridos: atención prioritaria")

    # Regla 5: identidad. Compartir datos o cambiarlos exige identidad verificada.
    if ident.customer_id and not ident.identity_verified:
        sensitive = category in {Category.CLAIM_STATUS, Category.POLICY_ADMIN}
        flag(Flag.IDENTITY_NOT_VERIFIED, "El remitente no coincide con el titular o pregunta por datos ajenos", escalate=sensitive)

    # Regla 6: reclamaciones -> supervisor, siempre.
    if category == Category.COMPLAINT:
        d.escalate = True
        d.reasons.append("Reclamación: la gestiona un supervisor")

    # Regla 5 (bis): cambios de cuenta bancaria y bajas, siempre con una persona.
    if category == Category.POLICY_ADMIN and facts.admin_request in {"cambio_cuenta", "baja"}:
        d.escalate = True
        d.reasons.append(f"Gestión sensible ({facts.admin_request}): requiere verificación por una persona")

    if category == Category.OTHER and ident.customer_id:
        d.escalate = True
        d.proposed_action = "contactar_cliente"
        d.reasons.append("Cliente identificado pero sin información suficiente")

    d.auto_send_allowed = (
        category in {Category.COVERAGE_QUESTION, Category.CLAIM_STATUS}
        and ident.identity_verified
        and not d.escalate
        and not set(d.flags) - {Flag.NOT_COVERED}
    )
    return d
