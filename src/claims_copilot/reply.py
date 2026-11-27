"""Borrador de respuesta al cliente.

El código decide QUÉ información se puede usar (según la identidad verificada
y las reglas) y el LLM solo la redacta. Así el modelo no puede revelar el
estado de un siniestro ajeno ni prometer un pago: no tiene esos datos ni
permiso para afirmarlo.
"""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import Runnable
from pydantic import BaseModel

from .business_rules import RulesDecision
from .coverage.assessment import CoverageDecision
from .domain.cases import Category, Email
from .identification.models import Identification
from .repository import InsuranceRepository
from .triage.classifier import render_email

# Aviso de transparencia (AI Act, art. 50). Se añade al ENVIAR, no al borrador:
# el gestor no puede borrarlo sin querer y el texto refleja lo que pasó de verdad.
AI_NOTICE_REVIEWED = "Esta respuesta se ha preparado con ayuda de un sistema de IA y ha sido revisada por una persona del equipo de Nórtica Seguros."
AI_NOTICE_AUTOMATIC = ("Esta respuesta se ha generado automáticamente con un sistema de IA. "
                       "Si necesitas hablar con una persona, responde a este correo y te atenderá un gestor.")


def finalize(reply: "DraftReply", reviewed: bool) -> "DraftReply":
    """Respuesta definitiva: el texto aprobado más el aviso de IA que corresponda."""
    notice = AI_NOTICE_REVIEWED if reviewed else AI_NOTICE_AUTOMATIC
    return DraftReply(subject=reply.subject, body=f"{reply.body.rstrip()}\n\n--\n{notice}")

SYSTEM_PROMPT = """Redactas respuestas por email a clientes de Nórtica Seguros, en nombre del equipo de atención al cliente.

Reglas:
- Responde en el mismo idioma en que escribió el cliente. Tono cercano y profesional, frases claras, sin jerga.
- Usa SOLO la información de <contexto>. No inventes estados, plazos, importes ni coberturas.
- Nunca prometas pagos, aprobaciones ni plazos de resolución que no estén en el contexto.
- Si el contexto indica que un gestor revisará el caso, dilo sin adelantar conclusiones.
- No menciones alertas internas, sospechas ni reglas internas.
- Firma como "Equipo de Atención al Cliente · Nórtica Seguros". No añadas avisos legales: los añade el sistema."""


class DraftReply(BaseModel):
    subject: str
    body: str


def build_context(category: Category, ident: Identification, coverage: CoverageDecision | None,
                  decision: RulesDecision, repo: InsuranceRepository) -> str:
    lines = [f"Tipo de caso: {category.value}", f"Acción prevista: {decision.proposed_action}"]
    if decision.escalate:
        lines.append("El caso lo revisará personalmente un gestor especializado, que contactará con el cliente.")
    if ident.customer_id and not ident.identity_verified:
        lines.append("Identidad NO verificada: no compartas ningún dato de pólizas ni siniestros. "
                     "Pide que escriba desde el email registrado en su póliza o llame al teléfono de atención al cliente.")
        return "\n".join(lines)
    if coverage and coverage.coverage:
        lines.append(f"Cobertura aplicable: {coverage.coverage.value} · ¿Cubierto?: "
                     f"{'sí' if coverage.covered else 'no' if coverage.covered is False else 'por determinar'}")
        if coverage.reasons:
            lines.append("Motivos: " + "; ".join(coverage.reasons))
        lines.append(f"Explicación (con artículos): {coverage.explanation}")
        if coverage.conditions:
            lines.append("Condiciones y límites: " + "; ".join(coverage.conditions))
        if coverage.required_documents and category == Category.NEW_CLAIM:
            lines.append("Documentos a solicitar: " + "; ".join(coverage.required_documents))
    if ident.claim_number and ident.identity_verified:
        claim = repo.get_claim(ident.claim_number)
        lines.append(f"Siniestro {claim.claim_number}: estado '{claim.status.value}', última actualización {claim.last_update}.")
        if claim.pending_documents:
            lines.append("Documentación pendiente: " + ", ".join(claim.pending_documents))
    elif category == Category.CLAIM_STATUS and not ident.claim_number:
        lines.append("No se ha encontrado el siniestro que menciona: pide que confirme el número.")
    return "\n".join(lines)


class ReplyDrafter:
    def __init__(self, llm: Runnable):
        self.llm = llm  # structured_llm(DraftReply)

    def draft(self, email: Email, context: str) -> tuple[DraftReply | None, dict]:
        messages = [SystemMessage(SYSTEM_PROMPT), HumanMessage(f"<contexto>\n{context}\n</contexto>\n\n{render_email(email)}")]
        try:
            out = self.llm.invoke(messages)
        except Exception as exc:
            return None, {"error": f"{type(exc).__name__}: {str(exc)[:200]}"}
        if out["parsed"] is None:
            return None, {"error": f"Respuesta no válida: {out.get('parsing_error')}"[:300]}
        return out["parsed"], {}  # el aviso de IA se añade al enviar (finalize)
