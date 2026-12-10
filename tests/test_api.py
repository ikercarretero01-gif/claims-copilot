"""Tests de la bandeja, el worker y la API, con el grafo real y LLM falsos (sin red)."""

import pytest
from fastapi.testclient import TestClient

from claims_copilot.api import create_app
from claims_copilot.domain.cases import Category
from claims_copilot.facts import CaseFacts
from claims_copilot.graph import build_graph, make_checkpointer
from claims_copilot.service import CaseService
from claims_copilot.store import DONE, PENDING_REVIEW, PROCESSING, QUEUED, CaseStore
from claims_copilot.worker import run

from test_graph import Recorder, covered, repo, services  # noqa: F401  (repo es un fixture)

EMAIL = {"id": "c1", "received_at": "2026-11-20T10:00:00", "from": "godoyteresa@example.com",
         "subject": "Fuga", "body": "Se ha roto una tubería en la cocina",
         "attachments": [{"filename": "factura.pdf", "kind": "factura"}]}


@pytest.fixture
def service(tmp_path, repo):
    db = tmp_path / "cases.db"
    rec = Recorder(coverage=covered(), facts=CaseFacts(estimated_amount=500, summary="fuga"))
    graph = build_graph(services(repo, rec), make_checkpointer(db))   # SQLite real, como en producción
    return CaseService(CaseStore(db), graph, tmp_path / "attachments")


@pytest.fixture
def client(service):
    return TestClient(create_app(lambda: service))


def test_full_flow_queue_worker_review(client, service):
    r = client.post("/api/emails", json=EMAIL)
    assert r.status_code == 202 and r.json()["queued"] is True
    assert client.post("/api/emails", json=EMAIL).json()["queued"] is False      # idempotente
    assert client.get("/api/cases").json()[0]["status"] == QUEUED

    assert run(service, delay_s=0, once=True) == 1                              # el worker vacía la cola
    case = client.get("/api/cases/c1").json()
    assert case["status"] == PENDING_REVIEW and case["awaiting_review"] is True
    assert case["category"] == "nuevo_siniestro" and case["draft"]["body"] == "Hola"
    assert [a["node"] for a in case["audit"]][-1] == "borrador"

    r = client.post("/api/cases/c1/decision", json={"decision": "editar", "reviewer": "ana",
                                                    "draft": {"subject": "Re: Fuga", "body": "Texto revisado"}})
    assert r.status_code == 200
    done = r.json()
    assert done["status"] == DONE and done["outcome"] == "aprobado_con_cambios"
    assert done["final_reply"]["body"].startswith("Texto revisado") and done["review"]["reviewer"] == "ana"
    assert done["final_reply"]["body"].endswith("revisada por una persona del equipo de Nórtica Seguros.")
    assert "Nórtica" not in done["draft"]["body"]   # el aviso no va en el borrador editable

    # una vez cerrado, no se puede volver a decidir
    assert client.post("/api/cases/c1/decision", json={"decision": "aprobar", "reviewer": "ana"}).status_code == 409


def test_state_survives_a_restart(tmp_path, repo, service):
    from claims_copilot.domain.cases import Email

    service.store.enqueue(Email.model_validate(EMAIL))
    run(service, delay_s=0, once=True)
    # "reinicio": nuevo grafo y nueva bandeja sobre el mismo fichero
    db = tmp_path / "cases.db"
    again = CaseService(CaseStore(db), build_graph(services(repo, Recorder()), make_checkpointer(db)), tmp_path)
    assert again.detail("c1")["awaiting_review"] is True
    assert again.decide("c1", "aprobar", "ana")["outcome"] == "aprobado"


def test_validation_errors(client, service):
    client.post("/api/emails", json=EMAIL)
    run(service, delay_s=0, once=True)
    assert client.get("/api/cases/nope").status_code == 404
    assert client.post("/api/cases/c1/decision", json={"decision": "borrar", "reviewer": "ana"}).status_code == 422
    assert client.post("/api/cases/c1/decision", json={"decision": "editar", "reviewer": "ana"}).status_code == 422


def test_attachments_only_if_listed_in_the_email(client, service, tmp_path):
    client.post("/api/emails", json=EMAIL)
    run(service, delay_s=0, once=True)
    folder = tmp_path / "attachments" / "c1"
    folder.mkdir(parents=True)
    (folder / "factura.pdf").write_bytes(b"%PDF")
    (folder / "secreto.txt").write_text("x")
    assert client.get("/api/cases/c1/attachments/factura.pdf").status_code == 200
    assert client.get("/api/cases/c1/attachments/secreto.txt").status_code == 404
    assert client.get("/api/cases/c1/attachments/..%2F..%2Fcases.db").status_code == 404


def test_stuck_cases_are_requeued(service):
    from claims_copilot.domain.cases import Email

    service.store.enqueue(Email.model_validate(EMAIL))
    service.store.claim_next()
    assert service.store.get("c1")["status"] == PROCESSING
    assert service.store.requeue_stuck() == 1 and service.store.get("c1")["status"] == QUEUED


def test_unexpected_failure_is_retried_then_marked_as_error(tmp_path):
    from claims_copilot.domain.cases import Email

    class Boom:
        def invoke(self, *a, **k):
            raise RuntimeError("caída")

    store = CaseStore(tmp_path / "x.db")
    svc = CaseService(store, Boom(), tmp_path)
    store.enqueue(Email.model_validate(EMAIL))
    statuses = []
    for _ in range(3):
        statuses.append(svc.process(store.claim_next()))
    assert statuses == [QUEUED, QUEUED, "error"] and "caída" in store.get("c1")["error"]


def test_auto_answered_cases_close_without_review(client, service, repo):
    # consulta de cobertura de cliente verificado sin alertas -> envío automático
    rec = Recorder(category=Category.COVERAGE_QUESTION, coverage=covered())
    service.graph = build_graph(services(repo, rec), make_checkpointer())
    client.post("/api/emails", json={**EMAIL, "attachments": []})
    run(service, delay_s=0, once=True)
    case = client.get("/api/cases/c1").json()
    assert case["status"] == DONE and case["outcome"] == "respondido_automaticamente"
    # el aviso de una respuesta automática no puede decir que la revisó una persona
    assert "generado automáticamente" in case["final_reply"]["body"]
    assert "revisada por una persona" not in case["final_reply"]["body"]


def test_demo_mode_blocks_new_emails_and_serves_the_panel(service, tmp_path):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<!doctype html><title>Panel</title>", encoding="utf-8")
    demo = TestClient(create_app(lambda: service, demo_mode=True, web_dir=web))
    assert demo.get("/api/meta").json() == {"demo_mode": True}
    assert demo.post("/api/emails", json=EMAIL).status_code == 403     # no gasta LLM
    assert demo.get("/api/cases").status_code == 200                    # la API sigue por delante
    assert "Panel" in demo.get("/").text                                # el panel en "/"


def test_reset_demo_database_restores_the_snapshot(tmp_path, monkeypatch):
    import sqlite3

    from claims_copilot import runtime
    from claims_copilot.config import get_settings

    snapshot, db = tmp_path / "snap.db", tmp_path / "live.db"
    sqlite3.connect(snapshot).execute("CREATE TABLE t (x)").connection.commit()
    db.write_text("modificada por un visitante")
    settings = get_settings()
    monkeypatch.setattr(settings, "demo_snapshot_path", str(snapshot))
    monkeypatch.setattr(settings, "database_path", str(db))
    runtime.reset_demo_database()
    assert db.read_bytes() == snapshot.read_bytes()


def test_detail_marks_which_attachments_exist(client, service, tmp_path):
    client.post("/api/emails", json={**EMAIL, "attachments": [{"filename": "factura.pdf", "kind": "factura"},
                                                              {"filename": "foto.jpg", "kind": "foto"}]})
    run(service, delay_s=0, once=True)
    folder = tmp_path / "attachments" / "c1"
    folder.mkdir(parents=True)
    (folder / "factura.pdf").write_bytes(b"%PDF")
    atts = {a["filename"]: a["available"] for a in client.get("/api/cases/c1").json()["email"]["attachments"]}
    assert atts == {"factura.pdf": True, "foto.jpg": False}
