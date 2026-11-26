"""Tests de la identificación: referencias, reglas, verificación y herramientas (sin LLM)."""

import json

import pytest

from claims_copilot.domain.cases import Category, Email
from claims_copilot.identification.models import Identification
from claims_copilot.identification.references import extract_references
from claims_copilot.identification.rules import identify_by_rules, verify
from claims_copilot.identification.tools import make_tools
from claims_copilot.repository import JsonRepository


@pytest.fixture(scope="module")
def repo():
    return JsonRepository()


def email(sender, body, subject="x"):
    return Email.model_validate({"id": "t", "received_at": "2026-11-20T10:00:00", "from": sender, "subject": subject, "body": body})


def test_extract_references():
    refs = extract_references("Póliza nh-100029, siniestro 2026-AU-0107 y coche 0550-mnt, otra vez NH-100029")
    assert refs.policy_numbers == ["NH-100029"]
    assert refs.claim_numbers == ["2026-AU-0107"]
    assert refs.plates == ["0550 MNT"]
    assert extract_references("Ley 50/1980, art. 16, 1234 euros").plates == []


def test_verify_drops_invented_references_and_checks_identity(repo):
    e = email("godoyteresa@example.com", "...")
    ident = verify(Identification(customer_id="C0001", policy_number="NH-999999", claim_number="2026-HG-9999"), e, repo)
    assert (ident.policy_number, ident.claim_number, ident.identity_verified) == (None, None, True)


def test_claim_of_another_customer_is_not_verified(repo):
    e = email("godoyteresa@example.com", "¿Cómo va el siniestro 2026-HG-0117 de mi vecina?")
    ident = identify_by_rules(e, Category.CLAIM_STATUS, "hogar", repo)
    assert ident.customer_id == "C0001" and ident.claim_number == "2026-HG-0117"
    assert ident.policy_number is None and not ident.identity_verified


def test_unknown_sender_with_policy_number_is_not_verified(repo):
    e = email("otro@example.org", "Soy titular de la póliza NH-100029, se han roto unas tejas.")
    ident = identify_by_rules(e, Category.NEW_CLAIM, "hogar", repo)
    assert ident.customer_id == "C0022" and not ident.identity_verified


def test_new_claim_does_not_attach_old_claim(repo):
    e = email("gaston46@example.com", "Otro golpe con el 9664 RJG. Y de paso, ¿cómo va el 2026-AU-0119?")
    ident = identify_by_rules(e, Category.NEW_CLAIM, "auto", repo)
    assert ident.claim_number is None and ident.policy_number == "NA-200052"


def test_tools_minimize_data_and_protect_foreign_claims(repo):
    tools = {t.name: t for t in make_tools(repo, sender_customer_id="C0001")}
    customer = tools["buscar_cliente_por_email"].invoke({"email": "godoyteresa@example.com"})
    assert set(customer) == {"customer_id", "nombre"}  # sin DNI, IBAN, teléfono ni dirección
    policy = tools["consultar_poliza"].invoke({"policy_number": "NH-100001"})
    assert "insured_address" not in json.dumps(policy) and "iban" not in json.dumps(policy).lower()
    foreign = tools["consultar_siniestro"].invoke({"claim_number": "2026-HG-0117"})
    assert foreign == {"claim_number": "2026-HG-0117", "existe": True, "pertenece_al_remitente": False}
    assert tools["buscar_clientes_por_nombre"].invoke({"nombre": "Feliciano Valverde"})["candidatos"][0]["customer_id"] == "C0001"


def test_hybrid_routes_only_unresolved_cases_to_the_agent(repo):
    from claims_copilot.identification.pipeline import identify

    calls = []

    def fake_agent(e, category, line):
        calls.append(e.sender)
        return Identification(customer_id="C0001", notes="agente")

    known = email("godoyteresa@example.com", "Se ha roto una tubería en la cocina")
    ident, reason = identify(known, Category.NEW_CLAIM, "hogar", repo, fake_agent)
    assert reason is None and ident.policy_number == "NH-100001" and calls == []

    stranger = email("desconocido@example.org", "Soy Feliciano Valverde, cambiad mi cuenta")
    ident, reason = identify(stranger, Category.POLICY_ADMIN, None, repo, fake_agent)
    assert reason == "remitente no registrado" and calls == ["desconocido@example.org"]

    spam = email("promo@example.net", "Gana dinero")
    assert identify(spam, Category.OTHER, None, repo, fake_agent)[1] is None
