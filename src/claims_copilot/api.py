"""API REST del copiloto (FastAPI).

    uvicorn claims_copilot.api:app --reload

La API no llama a ningún LLM: recibe emails (los deja en la cola), sirve la
bandeja y la ficha de cada caso y registra la decisión del gestor, que reanuda
el grafo pausado. El procesamiento lo hace el worker.

Si existe el panel exportado (web/out), la API también lo sirve en "/": en el
despliegue hay un solo contenedor y una sola URL. En modo demo arranca desde
una copia de casos ya procesados y no acepta emails nuevos.
"""

from __future__ import annotations

import threading
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .domain.cases import Email
from .service import CaseNotFound, CaseService, InvalidTransition


class DraftIn(BaseModel):
    subject: str = ""
    body: str = Field(min_length=1)


class DecisionIn(BaseModel):
    decision: Literal["aprobar", "editar", "rechazar", "escalar"]
    reviewer: str = Field(min_length=1, max_length=80)
    draft: DraftIn | None = None        # obligatorio si decision == "editar"
    comment: str | None = Field(default=None, max_length=2000)


_lock = threading.Lock()


@lru_cache
def _build() -> CaseService:
    from .config import get_settings
    from .runtime import build_service, reset_demo_database

    if get_settings().demo_mode:
        reset_demo_database()  # cada arranque deja la demo como recién procesada
    return build_service(with_llm=False)  # la API nunca llama a un LLM


def _default_service() -> CaseService:
    with _lock:  # dos peticiones simultáneas no deben construirlo a la vez
        return _build()


def create_app(get_service=_default_service, demo_mode: bool | None = None,
               web_dir: Path | None = None) -> FastAPI:
    from .config import get_settings
    from .runtime import project_path

    settings = get_settings()
    demo = settings.demo_mode if demo_mode is None else demo_mode
    web = project_path(settings.web_dist_dir) if web_dir is None else web_dir
    app = FastAPI(title="Claims Copilot", version="0.1.0",
                  description="Copiloto de siniestros: bandeja de casos y revisión del gestor.")

    def svc() -> CaseService:
        return get_service()

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/meta")
    def meta():
        return {"demo_mode": demo}

    @app.post("/api/emails", status_code=status.HTTP_202_ACCEPTED)
    def receive_email(email: Email, s: CaseService = Depends(svc)):
        if demo:
            raise HTTPException(403, "La demo pública no procesa emails nuevos (no usa ningún LLM)")
        created = s.store.enqueue(email)
        return {"case_id": email.id, "queued": created,
                "detail": "En cola" if created else "Ya existía un caso con este id"}

    @app.get("/api/stats")
    def stats(s: CaseService = Depends(svc)):
        return s.store.counts()

    @app.get("/api/cases")
    def list_cases(status: str | None = None, s: CaseService = Depends(svc)):
        return s.store.list(status)

    @app.get("/api/cases/{case_id}")
    def get_case(case_id: str, s: CaseService = Depends(svc)):
        try:
            return s.detail(case_id)
        except CaseNotFound:
            raise HTTPException(404, "Caso no encontrado") from None

    @app.post("/api/cases/{case_id}/decision")
    def decide(case_id: str, body: DecisionIn, s: CaseService = Depends(svc)):
        try:
            return s.decide(case_id, body.decision, body.reviewer,
                            body.draft.model_dump() if body.draft else None, body.comment)
        except CaseNotFound:
            raise HTTPException(404, "Caso no encontrado") from None
        except InvalidTransition as exc:
            raise HTTPException(409, str(exc)) from None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.get("/api/cases/{case_id}/attachments/{filename}")
    def attachment(case_id: str, filename: str, s: CaseService = Depends(svc)):
        try:
            return FileResponse(s.attachment_path(case_id, filename))
        except CaseNotFound:
            raise HTTPException(404, "Adjunto no disponible") from None

    # El panel, al final: las rutas /api/... tienen prioridad.
    if (web / "index.html").is_file():
        app.mount("/", StaticFiles(directory=web, html=True), name="panel")
    return app


app = create_app()
