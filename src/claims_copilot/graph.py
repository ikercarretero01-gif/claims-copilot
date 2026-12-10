"""Flujo completo de un caso como grafo de LangGraph.

    anonimizar -> clasificar -> identificar -> extraer hechos -> valorar cobertura
               -> reglas de negocio -> borrador -> revisión humana -> FIN

- Cada nodo lee el estado, hace UNA cosa y devuelve lo que cambia.
- `interrupt()` detiene el grafo en la revisión: el estado queda guardado en el
  checkpointer (por `thread_id` = id del caso) hasta que el gestor decide.
- Si un paso con LLM falla, el caso no se pierde: va a revisión manual.
- Cada nodo añade una entrada al registro de auditoría.
"""

from __future__ import annotations

import operator
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .business_rules import RulesDecision, apply_rules
from .coverage.assessment import CoverageAssessor, CoverageDecision
from .domain.cases import Category, Email, Flag
from .facts import CaseFacts, FactsExtractor
from .identification.models import Identification
from .identification.pipeline import identify
from .privacy import redact
from .reply import DraftReply, ReplyDrafter, build_context, finalize
from .repository import InsuranceRepository
from .triage.classifier import EmailClassification, EmailClassifier

COVERAGE_CATEGORIES = {Category.NEW_CLAIM, Category.COVERAGE_QUESTION}
ATTACHMENTS_DIR = Path(__file__).resolve().parents[2] / "data" / "attachments"
DOCUMENT_KINDS = {"factura", "presupuesto"}
MIN_FIELD_CONFIDENCE = 0.8  # por debajo, el gestor debe comprobar el dato (solo Document Intelligence la da)


class CaseState(TypedDict, total=False):
    email: Email                      # original (solo lo usa el código)
    redacted: Email                   # anonimizado (lo único que ven los LLM)
    pii_found: list[str]
    classification: EmailClassification | None
    identification: Identification
    agent_reason: str | None
    facts: CaseFacts | None
    documents: list[dict]
    coverage: CoverageDecision | None
    decision: RulesDecision
    draft: DraftReply | None
    final_reply: DraftReply | None   # lo que se envía al cliente (con el aviso de IA)
    review: dict
    status: str
    audit: Annotated[list[dict], operator.add]   # se acumula en cada nodo
    errors: Annotated[list[str], operator.add]


@dataclass
class Services:
    repo: InsuranceRepository
    classifier: EmailClassifier
    run_agent: Callable[[Email, Category, str | None, Email], Identification]
    facts: FactsExtractor
    coverage: CoverageAssessor
    drafter: ReplyDrafter
    documents: Any = None                    # InvoiceExtractor (Azure Document Intelligence o Gemini)
    attachments_dir: Path = ATTACHMENTS_DIR  # dónde están los ficheros adjuntos de cada email


def make_checkpointer(sqlite_path: str | Path | None = None):
    """Checkpointer que solo acepta deserializar NUESTROS tipos.

    Deserializar tipos arbitrarios desde un almacén es un riesgo de seguridad
    (ejecución de código); por eso LangGraph exige declararlos explícitamente.
    Sin ruta: en memoria (tests y scripts). Con ruta: SQLite, para que un caso
    pausado en la revisión sobreviva a reinicios y lo compartan API y worker.
    """
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

    allowed = [
        ("claims_copilot.domain.cases", "Email"), ("claims_copilot.domain.cases", "Attachment"),
        ("claims_copilot.domain.cases", "Category"), ("claims_copilot.domain.cases", "Flag"),
        ("claims_copilot.domain.catalog", "Coverage"),
        ("claims_copilot.triage.classifier", "EmailClassification"),
        ("claims_copilot.identification.models", "Identification"),
        ("claims_copilot.facts", "CaseFacts"),
        ("claims_copilot.coverage.assessment", "CoverageDecision"),
        ("claims_copilot.business_rules", "RulesDecision"),
        ("claims_copilot.reply", "DraftReply"),
    ]
    serde = JsonPlusSerializer(allowed_msgpack_modules=allowed)
    if sqlite_path is None:
        return InMemorySaver(serde=serde)
    import sqlite3

    from langgraph.checkpoint.sqlite import SqliteSaver

    conn = sqlite3.connect(str(sqlite_path), check_same_thread=False, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")  # lectores (API) y escritor (worker) a la vez
    return SqliteSaver(conn, serde=serde)


def _audit(node: str, detail: str) -> list[dict]:
    return [{"node": node, "at": datetime.now().isoformat(timespec="seconds"), "detail": detail}]


def _timed(fn: Callable[[CaseState], dict]) -> Callable[[CaseState], dict]:
    """Añade a la entrada de auditoría del nodo cuánto ha tardado (observabilidad básica)."""
    def wrapper(state: CaseState) -> dict:
        t0 = time.perf_counter()
        out = fn(state)
        ms = round((time.perf_counter() - t0) * 1000)
        for entry in out.get("audit", []):
            entry["ms"] = ms
        return out
    return wrapper


def build_graph(svc: Services, checkpointer=None):
    def anonymize(state: CaseState) -> dict:
        e = state["email"]
        subject, pii_subject = redact(e.subject)
        body, pii_body = redact(e.body)
        redacted = e.model_copy(update={"subject": subject, "body": body, "sender": "[EMAIL]"})
        found = pii_subject + pii_body
        return {"redacted": redacted, "pii_found": found,
                "audit": _audit("anonimizar", f"Datos personales ocultados al LLM: {', '.join(found) or 'ninguno'}")}

    def classify(state: CaseState) -> dict:
        r = svc.classifier.classify(state["redacted"])
        if r.classification is None:
            return {"classification": None, "errors": [f"clasificar: {r.error}"],
                    "audit": _audit("clasificar", "Fallo del LLM: el caso pasa a revisión manual")}
        c = r.classification
        return {"classification": c, "audit": _audit("clasificar", f"{c.category.value} ({c.line or 'ramo ?'}): {c.rationale}")}

    def after_classify(state: CaseState) -> str:
        return "identificar" if state.get("classification") else "revision"

    def identify_node(state: CaseState) -> dict:
        c = state["classification"]
        ident, reason = identify(
            state["email"], c.category, c.line, svc.repo,
            lambda e, cat, line: svc.run_agent(e, cat, line, state["redacted"]),
        )
        how = f"agente ({reason})" if reason else "reglas"
        return {"identification": ident, "agent_reason": reason,
                "audit": _audit("identificar", f"cliente={ident.customer_id} póliza={ident.policy_number} "
                                               f"siniestro={ident.claim_number} verificado={ident.identity_verified} vía {how}")}

    def extract_facts(state: CaseState) -> dict:
        c, ident = state["classification"], state["identification"]
        if c.category == Category.OTHER and not ident.customer_id:
            return {"facts": None, "audit": _audit("hechos", "No aplica (no es un cliente)")}
        facts, stats = svc.facts.extract(state["redacted"], c.category)
        if facts is None:
            return {"facts": None, "errors": [f"hechos: {stats.get('error')}"],
                    "audit": _audit("hechos", "Fallo del LLM: se continúa sin hechos")}
        return {"facts": facts, "audit": _audit("hechos", facts.summary)}

    def read_attachments(state: CaseState) -> dict:
        from .documents.validation import validate_invoice

        email = state["email"]
        targets = [a for a in email.attachments if a.kind in DOCUMENT_KINDS]
        if not targets or svc.documents is None:
            return {"documents": [], "audit": _audit("adjuntos", "Sin facturas ni presupuestos que leer")}
        docs, notes = [], []
        for att in targets:
            path = svc.attachments_dir / email.id / att.filename
            if not path.exists():
                notes.append(f"{att.filename}: fichero no disponible")
                continue
            r = svc.documents.extract(path)
            if r.data is None:
                notes.append(f"{att.filename}: no se ha podido leer ({r.error})")
                continue
            issues = validate_invoice(r.data, email.received_at.date())
            issues += [f"Confianza baja en '{f}' ({c:.0%})" for f, c in r.confidence.items() if c < MIN_FIELD_CONFIDENCE]
            docs.append({"filename": att.filename, "engine": r.engine, "data": r.data.model_dump(mode="json"), "issues": issues})
            notes.append(f"{att.filename} [{r.engine}]: {r.data.doc_type} de {r.data.supplier_name}, total {r.data.total} €"
                         + (f" · INCIDENCIAS: {'; '.join(issues)}" if issues else " · validado"))
        update: dict = {"documents": docs, "audit": _audit("adjuntos", " | ".join(notes) or "Sin documentos legibles")}
        # Si el cliente no dio un importe, se toma del documento (activa la regla del perito).
        facts = state.get("facts")
        totals = [d["data"]["total"] for d in docs if d["data"].get("total")]
        if facts is not None and facts.estimated_amount is None and totals:
            update["facts"] = facts.model_copy(update={"estimated_amount": max(totals)})
        return update

    def assess_coverage(state: CaseState) -> dict:
        c, ident, facts = state["classification"], state["identification"], state.get("facts")
        policy = svc.repo.get_policy(ident.policy_number) if ident.policy_number else None
        if c.category not in COVERAGE_CATEGORIES or policy is None:
            return {"coverage": None, "audit": _audit("cobertura", "No aplica")}
        event_date = facts.event_date if facts else None
        decision, stats = svc.coverage.assess(state["redacted"], c.category, policy, event_date, facts)
        if decision is None:
            return {"coverage": None, "errors": [f"cobertura: {stats.get('error')}"],
                    "audit": _audit("cobertura", "Fallo del LLM: cobertura sin valorar")}
        verdict = {True: "cubierto", False: "no cubierto", None: "sin determinar"}[decision.covered]
        return {"coverage": decision, "audit": _audit(
            "cobertura", f"{decision.coverage.value if decision.coverage else '-'}: {verdict}. Citas: {'; '.join(decision.citations) or '-'}")}

    def rules(state: CaseState) -> dict:
        d = apply_rules(state["classification"].category, state["identification"], state.get("facts"),
                        state.get("coverage"), state["email"].received_at.date())
        problems = [f"{doc['filename']}: {i}" for doc in state.get("documents", []) for i in doc["issues"]]
        if problems:
            d.flags.append(Flag.DOCUMENT_ISSUES)
            d.reasons.append("Documentos a revisar: " + "; ".join(problems))
            d.auto_send_allowed = False
        detail = f"acción={d.proposed_action} escalar={d.escalate} alertas={[f.value for f in d.flags]} envío_auto={d.auto_send_allowed}"
        return {"decision": d, "audit": _audit("reglas", detail + (f" · {'; '.join(d.reasons)}" if d.reasons else ""))}

    def draft(state: CaseState) -> dict:
        c = state["classification"].category
        if c == Category.OTHER and not state["identification"].customer_id:
            return {"draft": None, "audit": _audit("borrador", "Sin respuesta (no es un cliente)")}
        context = build_context(c, state["identification"], state.get("coverage"), state["decision"], svc.repo)
        reply, stats = svc.drafter.draft(state["redacted"], context)
        if reply is None:
            return {"draft": None, "errors": [f"borrador: {stats.get('error')}"],
                    "audit": _audit("borrador", "Fallo del LLM: el gestor redactará la respuesta")}
        return {"draft": reply, "audit": _audit("borrador", f"Asunto: {reply.subject}")}

    def review(state: CaseState) -> dict:
        d = state.get("decision")
        if d and d.auto_send_allowed and state.get("draft") and not state.get("errors"):
            return {"status": "respondido_automaticamente", "review": {"decision": "automatico"},
                    "final_reply": finalize(state["draft"], reviewed=False),
                    "audit": _audit("revision", "Consulta de bajo riesgo de cliente verificado: envío automático")}
        # El grafo se detiene aquí. Lo que se pasa a interrupt() es lo que ve el gestor.
        human: dict[str, Any] = interrupt({
            "case_id": state["email"].id,
            "escalate": d.escalate if d else True,
            "reasons": d.reasons if d else ["Error en el procesamiento automático"],
            "draft": state["draft"].model_dump() if state.get("draft") else None,
        })
        status = {"aprobar": "aprobado", "editar": "aprobado_con_cambios", "rechazar": "rechazado",
                  "escalar": "escalado"}.get(human.get("decision"), "pendiente")
        final = None
        if human.get("decision") == "aprobar" and state.get("draft"):
            final = finalize(state["draft"], reviewed=True)
        elif human.get("decision") == "editar" and human.get("draft"):
            final = finalize(DraftReply(**human["draft"]), reviewed=True)
        return {"review": human, "status": status, "final_reply": final,
                "audit": _audit("revision", f"{human.get('reviewer', 'gestor')}: {human.get('decision')}")}

    g = StateGraph(CaseState)
    for name, fn in [("anonimizar", anonymize), ("clasificar", classify), ("identificar", identify_node),
                     ("hechos", extract_facts), ("adjuntos", read_attachments), ("cobertura", assess_coverage), ("reglas", rules),
                     ("borrador", draft), ("revision", review)]:
        g.add_node(name, _timed(fn))
    g.add_edge(START, "anonimizar")
    g.add_edge("anonimizar", "clasificar")
    g.add_conditional_edges("clasificar", after_classify, ["identificar", "revision"])
    g.add_edge("identificar", "hechos")
    g.add_edge("hechos", "adjuntos")
    g.add_edge("adjuntos", "cobertura")
    g.add_edge("cobertura", "reglas")
    g.add_edge("reglas", "borrador")
    g.add_edge("borrador", "revision")
    g.add_edge("revision", END)
    return g.compile(checkpointer=checkpointer)


def default_services(repo: InsuranceRepository | None = None) -> Services:
    """Servicios reales (Gemini, capa gratuita)."""
    from .config import get_settings
    from .coverage.assessment import CoverageAnalysis
    from .documents.extractors import AzureDocumentIntelligenceExtractor, GeminiInvoiceExtractor
    from .documents.models import InvoiceData
    from .identification.agent import IdentificationAgent
    from .llm import structured_llm
    from .rag.retriever import ConditionsRetriever, GeminiEmbedder
    from .reply import DraftReply as _Draft
    from .repository import JsonRepository

    settings = get_settings()
    repo = repo or JsonRepository()
    agent = IdentificationAgent(repo, settings)
    if settings.azure_docintel_endpoint and settings.azure_docintel_key:
        documents = AzureDocumentIntelligenceExtractor(settings.azure_docintel_endpoint, settings.azure_docintel_key)
    else:
        documents = GeminiInvoiceExtractor(structured_llm(InvoiceData, settings))
    return Services(
        repo=repo,
        classifier=EmailClassifier(structured_llm(EmailClassification, settings)),
        run_agent=lambda e, cat, line, redacted: agent.identify(e, cat, line, prompt_email=redacted)[0],
        facts=FactsExtractor(structured_llm(CaseFacts, settings)),
        coverage=CoverageAssessor(ConditionsRetriever(GeminiEmbedder(settings.gemini_api_key)),
                                  structured_llm(CoverageAnalysis, settings)),
        drafter=ReplyDrafter(structured_llm(_Draft, settings)),
        documents=documents,
    )
