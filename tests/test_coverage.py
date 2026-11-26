"""Tests del RAG y de la valoración de cobertura, con embeddings y LLM falsos."""

import hashlib
from datetime import date

import pytest
from langchain_core.messages import AIMessage

from claims_copilot.coverage.assessment import CoverageAnalysis, CoverageAssessor, decide, policy_facts
from claims_copilot.domain.cases import Category, Email, Flag
from claims_copilot.domain.catalog import Coverage
from claims_copilot.rag.chunking import load_all_chunks
from claims_copilot.rag.retriever import ConditionsRetriever, Hit, build_index
from claims_copilot.repository import JsonRepository


class HashEmbedder:
    """Bolsa de palabras con hashing: determinista y sin red."""

    def _vec(self, text):
        v = [0.0] * 128
        for w in text.lower().split():
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 128] += 1
        return v

    def embed_documents(self, texts):
        return [self._vec(t) for t in texts]

    def embed_query(self, text):
        return self._vec(text)


@pytest.fixture(scope="module")
def retriever(tmp_path_factory):
    path = tmp_path_factory.mktemp("idx") / "conditions.json"
    build_index(HashEmbedder(), path=path)
    return ConditionsRetriever(HashEmbedder(), path=path)


@pytest.fixture(scope="module")
def repo():
    return JsonRepository()


def test_chunks_are_articles_with_metadata():
    chunks = {c.id: c for c in load_all_chunks()}
    assert len(chunks) == 27
    theft = chunks["hogar-art-8"]
    assert theft.coverage == "robo_hogar" and theft.plans == ["Completo", "Premium"]
    assert "1.500 €" in theft.text and theft.citation.startswith("Condiciones hogar, art. 8")


def test_search_filters_by_line(retriever):
    hits = retriever.search("robo del vehículo denuncia", line="hogar", k=5)
    assert hits and all(h.chunk.line == "hogar" for h in hits)


def _hits(retriever, *ids):
    return [Hit(next(c for c in retriever.chunks if c.id == i), 0.9) for i in ids]


def test_not_in_plan_is_decided_by_code(retriever, repo):
    basic = repo.get_policy("NH-100003")  # Básico: sin robo
    d = decide(CoverageAnalysis(coverage=Coverage.THEFT_HOME, cited_articles=["hogar-art-8"]),
               basic, date(2026, 11, 20), _hits(retriever, "hogar-art-8"))
    assert d.covered is False and d.in_plan is False and Flag.NOT_COVERED in d.flags


def test_expired_policy_and_waiting_period(retriever, repo):
    expired = repo.get_policy("NH-100064")
    d = decide(CoverageAnalysis(coverage=Coverage.GLASS), expired, date(2026, 11, 20), [])
    assert d.covered is False and Flag.POLICY_NOT_IN_FORCE in d.flags
    new = repo.get_policy("NH-100031")  # premium, empieza el 2026-11-14
    d = decide(CoverageAnalysis(coverage=Coverage.THEFT_HOME), new, date(2026, 11, 20), [])
    assert d.covered is False and Flag.NEW_POLICY in d.flags


def test_exclusion_and_invalid_citations(retriever, repo):
    policy = repo.get_policy("NH-100065")
    d = decide(CoverageAnalysis(coverage=Coverage.WATER_DAMAGE, excluded=True, cited_articles=["hogar-art-4", "hogar-art-99"]),
               policy, date(2026, 11, 20), _hits(retriever, "hogar-art-4"))
    assert d.covered is False and d.in_plan is True
    assert d.invalid_citations == ["hogar-art-99"] and d.citations[0].startswith("Condiciones hogar, art. 4")


def test_policy_facts_have_no_personal_data(repo):
    facts = policy_facts(repo.get_policy("NH-100001"))
    customer = repo.get_customer("C0001")
    assert customer.full_name not in facts and customer.iban not in facts and "insured_address" not in facts


def test_assessor_end_to_end_with_fake_llm(retriever, repo):
    class FakeLLM:
        def invoke(self, messages):
            self.prompt = messages[1].content
            parsed = CoverageAnalysis(coverage=Coverage.WATER_DAMAGE, cited_articles=["hogar-art-4"], explanation="art. 4")
            return {"raw": AIMessage("{}", usage_metadata={"input_tokens": 1, "output_tokens": 1, "total_tokens": 2}), "parsed": parsed}

    llm = FakeLLM()
    email = Email.model_validate({"id": "x", "received_at": "2026-11-20T10:00:00", "from": "godoyteresa@example.com",
                                  "subject": "Fuga de agua", "body": "Se ha roto una tubería y hay agua en la cocina"})
    decision, stats = CoverageAssessor(retriever, llm).assess(email, Category.NEW_CLAIM, repo.get_policy("NH-100001"))
    assert "<condiciones>" in llm.prompt and "Modalidad: completo" in llm.prompt
    assert len(stats["retrieved"]) == 6 and all(r.startswith("hogar") for r in stats["retrieved"])
    assert decision.covered is True and decision.in_plan is True  # completo incluye daños por agua


def test_provider_failure_is_reported_not_raised(retriever, repo):
    class DownLLM:
        def invoke(self, messages):
            raise RuntimeError("503 UNAVAILABLE")

    email = Email.model_validate({"id": "x", "received_at": "2026-11-20T10:00:00", "from": "a@example.com",
                                  "subject": "Fuga", "body": "agua"})
    decision, stats = CoverageAssessor(retriever, DownLLM()).assess(email, Category.NEW_CLAIM, repo.get_policy("NH-100001"))
    assert decision is None and "503" in stats["error"] and stats["retrieved"]
