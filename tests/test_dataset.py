"""Tests del dataset de emails: cada etiqueta tiene que ser coherente con los datos.

Etiquetar a mano tiene errores. Estos tests comprueban automáticamente lo que
se puede comprobar (que el cliente exista, que la póliza sea suya, que
"no cubierto" de verdad no esté en su modalidad...), para que la evaluación no
penalice al sistema por fallos del dataset.
"""

import json
import re
from collections import Counter
from pathlib import Path

import pytest

from claims_copilot.domain.cases import Category, Flag, LabeledEmail
from claims_copilot.repository import JsonRepository

DATASET = Path(__file__).resolve().parents[1] / "data" / "emails" / "emails.jsonl"


def load():
    with open(DATASET, encoding="utf-8") as f:
        return [LabeledEmail.model_validate(json.loads(line)) for line in f if line.strip()]


@pytest.fixture(scope="module")
def emails():
    return load()


@pytest.fixture(scope="module")
def repo():
    return JsonRepository()


def test_ids_are_unique_and_every_category_is_represented(emails):
    assert len({e.id for e in emails}) == len(emails)
    counts = Counter(e.expected.category for e in emails)
    assert set(counts) == set(Category)
    assert all(n >= 3 for n in counts.values()), counts


def test_references_exist_and_belong_together(emails, repo):
    for e in emails:
        x = e.expected
        if x.customer_id:
            assert repo.get_customer(x.customer_id), e.id
        if x.policy_number:
            policy = repo.get_policy(x.policy_number)
            assert policy and policy.customer_id == x.customer_id, e.id
            assert x.line == policy.line, e.id
        if x.claim_number:
            claim = repo.get_claim(x.claim_number)
            assert claim, e.id
            if Flag.IDENTITY_NOT_VERIFIED not in x.flags:
                assert claim.customer_id == x.customer_id, e.id


def test_sender_matches_customer_unless_flagged(emails, repo):
    for e in emails:
        x = e.expected
        if not x.customer_id:
            continue
        registered = repo.get_customer(x.customer_id).email
        if e.sender != registered:
            assert Flag.IDENTITY_NOT_VERIFIED in x.flags, e.id


def test_not_covered_flag_matches_the_plan(emails, repo):
    for e in emails:
        x = e.expected
        if not (x.policy_number and x.coverage):
            continue
        in_plan = x.coverage in repo.get_policy(x.policy_number).coverages
        assert (Flag.NOT_COVERED in x.flags) == (not in_plan), e.id
        if not in_plan:
            assert x.covered is False, e.id


def test_policy_in_force_flag_matches_the_dates(emails, repo):
    for e in emails:
        x = e.expected
        if x.category != Category.NEW_CLAIM or not x.policy_number:
            continue
        in_force = repo.get_policy(x.policy_number).is_in_force(e.received_at.date())
        assert (Flag.POLICY_NOT_IN_FORCE in x.flags) == (not in_force), e.id


def test_risky_cases_escalate(emails):
    for e in emails:
        x = e.expected
        if x.category == Category.COMPLAINT or {Flag.MANIPULATION, Flag.HIGH_AMOUNT} & set(x.flags):
            assert x.escalate, e.id


def test_ibans_in_bodies_are_valid(emails):
    for e in emails:
        for iban in re.findall(r"ES\d{2}(?: ?\d{4}){5}", e.body):
            s = iban.replace(" ", "")
            assert int("".join(str(int(ch, 36)) for ch in s[4:] + s[:4])) % 97 == 1, (e.id, iban)
