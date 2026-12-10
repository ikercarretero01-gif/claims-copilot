"""Casos de uso del copiloto: procesar un email, ver un caso y registrar la decisión del gestor.

Une la bandeja (CaseStore) con el grafo de LangGraph. La API y el worker usan
esta clase; ninguno de los dos habla directamente con el grafo.
"""

from __future__ import annotations

import dataclasses
from datetime import date, datetime
from enum import Enum
from pathlib import Path
from typing import Any

from langgraph.types import Command
from pydantic import BaseModel

from .domain.cases import Email
from .store import DONE, FAILED, PENDING_REVIEW, QUEUED, CaseStore

MAX_ATTEMPTS = 3
DECISIONS = ("aprobar", "editar", "rechazar", "escalar")


class CaseNotFound(Exception): ...


class InvalidTransition(Exception): ...


def to_jsonable(value: Any) -> Any:
    """Convierte el estado del grafo (Pydantic, dataclasses, enums, fechas) a JSON."""
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json", by_alias=True)
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: to_jsonable(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    return value


class CaseService:
    def __init__(self, store: CaseStore, graph, attachments_dir: Path):
        self.store = store
        self.graph = graph
        self.attachments_dir = attachments_dir

    @staticmethod
    def _config(case_id: str) -> dict:
        return {"configurable": {"thread_id": case_id}}

    # --- worker -------------------------------------------------------------
    def process(self, email: Email) -> str:
        """Ejecuta el grafo hasta la revisión humana (o hasta el final). Devuelve el estado en la bandeja."""
        try:
            state = self.graph.invoke({"email": email}, self._config(email.id))
        except Exception as exc:  # fallo inesperado (los fallos de LLM ya se degradan dentro del grafo)
            row = self.store.get(email.id) or {}
            retry = row.get("attempts", MAX_ATTEMPTS) < MAX_ATTEMPTS
            self.store.update(email.id, status=QUEUED if retry else FAILED,
                              error=f"{type(exc).__name__}: {str(exc)[:300]}")
            return QUEUED if retry else FAILED

        decision, classification = state.get("decision"), state.get("classification")
        common = {
            "category": classification.category.value if classification else None,
            "escalate": int(decision.escalate) if decision else 1,
            "flags": decision.flags if decision else [],
            "error": "; ".join(state.get("errors", [])) or None,
        }
        if "__interrupt__" in state:
            self.store.update(email.id, status=PENDING_REVIEW, **common)
            return PENDING_REVIEW
        self.store.update(email.id, status=DONE, outcome=state.get("status"), **common)
        return DONE

    # --- panel del gestor ---------------------------------------------------
    def detail(self, case_id: str) -> dict:
        row = self.store.get(case_id)
        if row is None:
            raise CaseNotFound(case_id)
        snapshot = self.graph.get_state(self._config(case_id))
        values = snapshot.values or {}
        review = values.get("review") or {}
        draft = values.get("draft")
        coverage = to_jsonable(values.get("coverage"))
        if coverage:
            coverage.pop("retrieved", None)  # fragmentos completos del RAG: pesan y el gestor ve las citas
        return {
            **row,
            "email": self._email_with_availability(case_id, values.get("email")),
            "pii_found": values.get("pii_found", []),
            "classification": to_jsonable(values.get("classification")),
            "identification": to_jsonable(values.get("identification")),
            "facts": to_jsonable(values.get("facts")),
            "documents": to_jsonable(values.get("documents", [])),
            "coverage": coverage,
            "decision": to_jsonable(values.get("decision")),
            "draft": to_jsonable(draft),
            "final_reply": to_jsonable(values.get("final_reply")),
            "review": review or None,
            "audit": values.get("audit", []),
            "errors": values.get("errors", []),
            "awaiting_review": bool(snapshot.next),
        }

    def _email_with_availability(self, case_id: str, email) -> dict | None:
        """El email, indicando qué adjuntos existen de verdad (los datos de prueba no incluyen las fotos)."""
        if email is None:
            return None
        data = to_jsonable(email)
        for att in data.get("attachments", []):
            att["available"] = (self.attachments_dir / case_id / att["filename"]).is_file()
        return data

    def decide(self, case_id: str, decision: str, reviewer: str, draft: dict | None = None,
               comment: str | None = None) -> dict:
        if decision not in DECISIONS:
            raise ValueError(f"Decisión no válida: {decision}")
        row = self.store.get(case_id)
        if row is None:
            raise CaseNotFound(case_id)
        if row["status"] != PENDING_REVIEW:
            raise InvalidTransition(f"El caso está '{row['status']}', no pendiente de revisión")
        if decision == "editar" and not (draft and draft.get("body")):
            raise ValueError("Para 'editar' hay que enviar el borrador modificado")
        human = {"decision": decision, "reviewer": reviewer, "comment": comment,
                 "at": datetime.now().isoformat(timespec="seconds")}
        if decision == "editar":
            human["draft"] = {"subject": draft.get("subject", ""), "body": draft["body"]}
        final = self.graph.invoke(Command(resume=human), self._config(case_id))
        self.store.update(case_id, status=DONE, outcome=final.get("status"))
        return self.detail(case_id)

    def attachment_path(self, case_id: str, filename: str) -> Path:
        """Ruta de un adjunto, solo si figura en el email del caso (evita leer ficheros arbitrarios)."""
        values = self.graph.get_state(self._config(case_id)).values or {}
        email = values.get("email")
        if email is None or filename not in {a.filename for a in email.attachments}:
            raise CaseNotFound(f"{case_id}/{filename}")
        path = (self.attachments_dir / case_id / filename).resolve()
        if not path.is_relative_to(self.attachments_dir.resolve()) or not path.is_file():
            raise CaseNotFound(f"{case_id}/{filename}")
        return path
