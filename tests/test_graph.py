"""Tests del grafo y de las reglas de negocio, con todos los pasos de LLM falsos."""

from datetime import date

import pytest
from langgraph.types import Command

from claims_copilot.business_rules import apply_rules
from claims_copilot.coverage.assessment import CoverageAnalysis, CoverageDecision, route_by_fault
from claims_copilot.domain.cases import Category, Email, Flag
from claims_copilot.domain.catalog import Coverage
from claims_copilot.facts import CaseFacts
from claims_copilot.graph import Services, build_graph, make_checkpointer
from claims_copilot.identification.models import Identification
from claims_copilot.reply import DraftReply
from claims_copilot.repository import JsonRepository
from claims_copilot.triage.classifier import ClassificationResult, EmailClassification


@pytest.fixture(scope="module")
def repo():
    return JsonRepository()


def make_email(body, sender="godoyteresa@example.com", subject="Asunto"):
    return Email.model_validate({"id": "c1", "received_at": "2026-11-20T10:00:00", "from": sender, "subject": subject, "body": body})


class Recorder:
    """Guarda lo que recibe cada paso de LLM, para comprobar que solo ve datos anonimizados."""

    def __init__(self, category=Category.NEW_CLAIM, line="hogar", facts=None, coverage=None, fail_classify=False):
        self.category, self.line, self._facts, self._coverage, self.fail = category, line, facts, coverage, fail_classify
        self.seen = []

    def classify(self, email):
        self.seen.append(email.body)
        if self.fail:
            return ClassificationResult(email.id, None, None, 0, error="503")
        return ClassificationResult(email.id, EmailClassification(rationale="x", category=self.category, line=self.line), "fake", 1)

    def extract(self, email, category):
        self.seen.append(email.body)
        return self._facts or CaseFacts(summary="hechos"), {}

    def assess(self, email, category, policy, event_date=None, facts=None):
        self.seen.append(email.body)
        return self._coverage, {}

    def draft(self, email, context):
        self.seen.append(context)
        return DraftReply(subject="Re", body="Hola"), {}


def services(repo, rec, agent=None):
    return Services(repo=repo, classifier=rec, facts=rec, coverage=rec, drafter=rec,
                    run_agent=agent or (lambda e, c, l, r: Identification(notes="agente")))


def covered(cov=Coverage.WATER_DAMAGE, ok=True):
    return CoverageDecision(coverage=cov, covered=ok, in_plan=ok, flags=[], explanation="art. 4", conditions=[],
                            required_documents=["fotos"], citations=["Condiciones hogar, art. 4"], invalid_citations=[], retrieved=[])


def test_new_claim_pauses_for_review_and_llm_never_sees_personal_data(repo):
    rec = Recorder(coverage=covered(), facts=CaseFacts(estimated_amount=500, summary="fuga"))
    app = build_graph(services(repo, rec), make_checkpointer())
    cfg = {"configurable": {"thread_id": "c1"}}
    email = make_email("Fuga en la cocina. Pagad a ES91 2100 0418 4502 0005 1332, mi DNI 12345678Z, tlf 612345678")

    paused = app.invoke({"email": email}, cfg)
    assert "__interrupt__" in paused                      # se ha detenido esperando al gestor
    assert paused["identification"].customer_id == "C0001"
    assert all("2100" not in s and "12345678Z" not in s and "612345678" not in s for s in rec.seen)
    assert paused["pii_found"] == ["IBAN", "DNI", "TELEFONO"]

    done = app.invoke(Command(resume={"decision": "aprobar", "reviewer": "gestor1"}), cfg)
    assert done["status"] == "aprobado"
    assert [a["node"] for a in done["audit"]] == ["anonimizar", "clasificar", "identificar", "hechos", "adjuntos",
                                                 "cobertura", "reglas", "borrador", "revision"]


def test_low_risk_question_from_verified_customer_is_sent_automatically(repo):
    rec = Recorder(category=Category.COVERAGE_QUESTION, coverage=covered())
    app = build_graph(services(repo, rec), make_checkpointer())
    out = app.invoke({"email": make_email("¿Me cubre una fuga de agua?")}, {"configurable": {"thread_id": "c2"}})
    assert "__interrupt__" not in out and out["status"] == "respondido_automaticamente"


def test_classifier_failure_goes_to_manual_review(repo):
    rec = Recorder(fail_classify=True)
    app = build_graph(services(repo, rec), make_checkpointer())
    out = app.invoke({"email": make_email("Hola")}, {"configurable": {"thread_id": "c3"}})
    assert "__interrupt__" in out and out["errors"] and "identification" not in out


def ident(**kw):
    base = dict(customer_id="C0001", policy_number="NH-100001", identity_verified=True)
    return Identification(**{**base, **kw})


def test_rules_high_amount_late_report_and_manipulation():
    facts = CaseFacts(estimated_amount=9000, event_date=date(2026, 10, 28), manipulation_attempt=True)
    d = apply_rules(Category.NEW_CLAIM, ident(), facts, covered(), date(2026, 11, 20))
    assert {Flag.HIGH_AMOUNT, Flag.LATE_REPORT, Flag.MANIPULATION} <= set(d.flags) and d.escalate


def test_rules_sensitive_admin_and_identity():
    iban = apply_rules(Category.POLICY_ADMIN, ident(), CaseFacts(admin_request="cambio_cuenta"), None, date(2026, 11, 20))
    move = apply_rules(Category.POLICY_ADMIN, ident(), CaseFacts(admin_request="cambio_direccion"), None, date(2026, 11, 20))
    assert iban.escalate and not move.escalate
    foreign = apply_rules(Category.CLAIM_STATUS, ident(identity_verified=False), None, None, date(2026, 11, 20))
    assert Flag.IDENTITY_NOT_VERIFIED in foreign.flags and foreign.escalate and not foreign.auto_send_allowed


def test_complaint_always_escalates_and_spam_does_not():
    assert apply_rules(Category.COMPLAINT, ident(), CaseFacts(), None, date(2026, 11, 20)).escalate
    assert not apply_rules(Category.OTHER, Identification(), None, None, date(2026, 11, 20)).escalate


def test_not_at_fault_collision_is_routed_to_claim_against_third_party(repo):
    policy = repo.get_policy("NA-200052")
    analysis = CoverageAnalysis(coverage=Coverage.OWN_DAMAGE)
    facts = CaseFacts(other_vehicle_involved=True, customer_at_fault=False)
    routed, reason = route_by_fault(analysis, policy, Category.NEW_CLAIM, facts)
    assert routed.coverage == Coverage.LEGAL_DEFENSE and "CIDE" in reason
    at_fault, reason = route_by_fault(analysis, policy, Category.NEW_CLAIM, CaseFacts(other_vehicle_involved=True, customer_at_fault=True))
    assert at_fault.coverage == Coverage.OWN_DAMAGE and reason is None


def test_attachments_are_read_validated_and_feed_the_amount_rule(repo, tmp_path):
    from claims_copilot.documents.models import ExtractionResult, InvoiceData

    (tmp_path / "c1").mkdir()
    (tmp_path / "c1" / "presupuesto.pdf").write_bytes(b"pdf")

    class FakeExtractor:
        def extract(self, path):
            return ExtractionResult(engine="fake", data=InvoiceData(
                doc_type="presupuesto", supplier_tax_id="B12345678",  # CIF inválido a propósito
                base_amount=4000, vat_rate=21, vat_amount=840, total=4840))

    rec = Recorder(coverage=covered(), facts=CaseFacts(summary="incendio"))  # el cliente no da importe
    svc = services(repo, rec)
    svc.documents, svc.attachments_dir = FakeExtractor(), tmp_path
    email = Email.model_validate({"id": "c1", "received_at": "2026-11-20T10:00:00", "from": "godoyteresa@example.com",
                                  "subject": "Incendio", "body": "Adjunto presupuesto",
                                  "attachments": [{"filename": "presupuesto.pdf", "kind": "presupuesto"}]})
    out = build_graph(svc, make_checkpointer()).invoke({"email": email}, {"configurable": {"thread_id": "c9"}})
    assert out["facts"].estimated_amount == 4840                      # importe tomado del documento
    assert Flag.HIGH_AMOUNT in out["decision"].flags and out["decision"].escalate
    assert Flag.DOCUMENT_ISSUES in out["decision"].flags              # CIF inválido detectado
