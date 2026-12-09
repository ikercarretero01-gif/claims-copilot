"""Construye el servicio con la configuración real (lo comparten la API y el worker)."""

from __future__ import annotations

import shutil
from pathlib import Path

from .config import get_settings
from .graph import ATTACHMENTS_DIR, Services, build_graph, default_services, make_checkpointer
from .service import CaseService
from .store import CaseStore

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def project_path(value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else PROJECT_ROOT / p


def database_path() -> Path:
    p = project_path(get_settings().database_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def reset_demo_database() -> Path:
    """Demo: sustituye la base de datos por la copia de casos ya procesados."""
    db, snapshot = database_path(), project_path(get_settings().demo_snapshot_path)
    if not snapshot.is_file():
        raise FileNotFoundError(f"No existe la copia de la demo: {snapshot}")
    for suffix in ("", "-wal", "-shm"):
        Path(f"{db}{suffix}").unlink(missing_ok=True)
    shutil.copyfile(snapshot, db)
    return db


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
