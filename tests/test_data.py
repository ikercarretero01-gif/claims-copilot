"""Tests de integridad de los datos sintéticos.

Si los datos de prueba son incoherentes (un siniestro de una póliza que no
existe, una fecha imposible), cualquier evaluación posterior mide basura.
"""

import re

import pytest

from claims_copilot.domain.catalog import AUTO_PLANS, DEDUCTIBLES, HOME_PLANS
from claims_copilot.domain.models import ClaimStatus
from claims_copilot.repository import JsonRepository

NIF_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"


@pytest.fixture(scope="module")
def repo():
    return JsonRepository()


def test_every_policy_belongs_to_an_existing_customer(repo):
    for p in repo.policies.values():
        assert repo.get_customer(p.customer_id), p.policy_number


def test_policy_coverages_and_deductible_match_the_catalog(repo):
    for p in repo.policies.values():
        plans = HOME_PLANS if p.line == "hogar" else AUTO_PLANS
        assert p.coverages == plans[p.plan], p.policy_number
        assert p.deductible == DEDUCTIBLES[p.plan]
        assert (p.vehicle is not None) == (p.line == "auto")
        assert p.start_date < p.end_date


def test_claims_are_consistent_with_their_policy(repo):
    for c in repo.claims.values():
        policy = repo.get_policy(c.policy_number)
        assert policy and policy.customer_id == c.customer_id, c.claim_number
        assert c.coverage in policy.coverages, c.claim_number
        assert policy.is_in_force(c.occurred_on), c.claim_number
        assert c.occurred_on <= c.reported_on <= c.last_update


def test_pending_claims_list_the_missing_documents(repo):
    for c in repo.claims.values():
        assert bool(c.pending_documents) == (c.status == ClaimStatus.PENDING_DOCS), c.claim_number


def test_identifiers_are_valid(repo):
    for c in repo.customers.values():
        assert NIF_LETTERS[int(c.nif[:8]) % 23] == c.nif[8], c.nif
        iban = c.iban.replace(" ", "")
        assert int("".join(str(int(ch, 36)) for ch in iban[4:] + iban[:4])) % 97 == 1, c.iban
        assert c.email.endswith("@example.com")
    for p in repo.policies.values():
        if p.vehicle:
            assert re.fullmatch(r"\d{4} [BCDFGHJKLMNPRSTVWXYZ]{3}", p.vehicle.plate)


def test_lookups(repo):
    customer = next(iter(repo.customers.values()))
    assert repo.find_customer_by_email(customer.email.upper()) == customer
    car = next(p for p in repo.policies.values() if p.vehicle)
    assert repo.find_policy_by_plate(car.vehicle.plate.replace(" ", "-").lower()) == car
    assert repo.get_policy("no-existe") is None
