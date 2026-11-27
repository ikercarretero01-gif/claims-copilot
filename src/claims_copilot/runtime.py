"""Construye el servicio con la configuración real (lo comparten la API y el worker)."""

from __future__ import annotations

from pathlib import Path

from .config import get_settings
from .graph import ATTACHMENTS_DIR, Services, build_graph, default_services, make_checkpointer
from .service import CaseService
from .store import CaseStore

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def database_path() -> Path:
    p = Path(get_settings().database_path)
    p = p if p.is_absolute() else PROJECT_ROOT / p
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def build_service(with_llm: bool = True) -> CaseService:
    """with_llm=False: para la API, que solo lee casos y reanuda el grafo en la
    revisión humana (sin LLM). No carga clientes de Gemini ni el índice del RAG:
    arranca más rápido, gasta menos memoria y la API no puede gastar cuota."""
    db = database_path()
    if with_llm:
        services = default_services()
    else:
        from .repository import JsonRepository

        services = Services(repo=JsonRepository(), classifier=None, run_agent=None, facts=None,
                            coverage=None, drafter=None)
    return CaseService(CaseStore(db), build_graph(services, make_checkpointer(db)), ATTACHMENTS_DIR)
