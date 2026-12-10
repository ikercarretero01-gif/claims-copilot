"""Evalúa el RAG de condiciones y la valoración de cobertura.

    python evals/eval_coverage.py --split dev

Evalúa este componente aislado: usa la póliza correcta del dataset como
entrada, para que los errores de fases anteriores no se mezclen con los suyos.
Mide:
  - recuperación: ¿el artículo de la cobertura correcta está entre los recuperados?
  - cobertura: ¿identifica la cobertura correcta?
  - cubierto: ¿acierta si está cubierto o no?
  - citas inválidas: artículos citados que no estaban entre los recuperados.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

from claims_copilot.config import get_settings
from claims_copilot.coverage.assessment import PROMPT_VERSION, TOP_K, CoverageAnalysis, CoverageAssessor, decide
from claims_copilot.domain.cases import Category, LabeledEmail
from claims_copilot.llm import structured_llm
from claims_copilot.rag.retriever import ConditionsRetriever, GeminiEmbedder, Hit
from claims_copilot.repository import JsonRepository

ROOT = Path(__file__).resolve().parents[1]
EMAILS = ROOT / "data" / "emails"
RESULTS = ROOT / "evals" / "results"
CACHE = ROOT / "evals" / ".cache" / "coverage"
CATEGORIES = {Category.NEW_CLAIM, Category.COVERAGE_QUESTION}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    ap.add_argument("--delay", type=float, default=4.0)
    args = ap.parse_args()

    settings = get_settings()
    repo = JsonRepository()
    retriever = ConditionsRetriever(GeminiEmbedder(settings.gemini_api_key))
    assessor = CoverageAssessor(retriever, structured_llm(CoverageAnalysis, settings))

    ids = set(json.loads((EMAILS / "split.json").read_text(encoding="utf-8"))[args.split])
    with open(EMAILS / "emails.jsonl", encoding="utf-8") as f:
        emails = [e for line in f if line.strip() and (e := LabeledEmail.model_validate(json.loads(line))).id in ids]
    emails = [e for e in emails if e.expected.category in CATEGORIES and e.expected.policy_number]

    rows = []
    for i, email in enumerate(emails, 1):
        x = email.expected
        policy = repo.get_policy(x.policy_number)
        key = hashlib.sha256(f"{PROMPT_VERSION}|{settings.llm_models}|{TOP_K}|{email.model_dump_json(exclude={'expected', 'note'})}".encode()).hexdigest()[:12]
        path = CACHE / f"{email.id}-{key}.json"
        if path.exists():  # se cachea el análisis del LLM; las reglas del código se reaplican siempre
            stats = json.loads(path.read_text(encoding="utf-8"))
            hits = [Hit(next(c for c in retriever.chunks if c.id == cid), 0.0) for cid in stats["retrieved"]]
            decision = decide(CoverageAnalysis.model_validate(stats["analysis"]), policy, email.received_at.date(), hits)
            from_cache = True
        else:
            decision, stats = assessor.assess(email, x.category, policy)
            from_cache = False
            if decision:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
            time.sleep(args.delay)

        expected_article = next((c.id for c in retriever.chunks if x.coverage and c.coverage == x.coverage.value), None)
        row = {
            "id": email.id,
            "retrieval_hit": expected_article in stats["retrieved"] if expected_article else None,
            "coverage": {"expected": x.coverage, "predicted": decision.coverage if decision else None},
            "covered": {"expected": x.covered, "predicted": decision.covered if decision else None},
            "invalid_citations": decision.invalid_citations if decision else [],
            "explanation": decision.explanation if decision else stats.get("error"),
            "reasons": decision.reasons if decision else [],
        }
        row["coverage"]["ok"] = row["coverage"]["expected"] == row["coverage"]["predicted"]
        row["covered"]["ok"] = row["covered"]["expected"] == row["covered"]["predicted"]
        rows.append(row)
        status = "ok   " if row["coverage"]["ok"] and row["covered"]["ok"] else "FALLO"
        print(f"[{i:2}/{len(emails)}] {email.id} {status} cobertura={row['coverage']['predicted']} cubierto={row['covered']['predicted']}"
              f" recuperado={'sí' if row['retrieval_hit'] else 'NO'}{' (caché)' if from_cache else ''}")

    n = len(rows)
    with_article = [r for r in rows if r["retrieval_hit"] is not None]
    summary = {
        "n": n,
        "retrieval_hit_at_k": sum(r["retrieval_hit"] for r in with_article) / len(with_article),
        "coverage_accuracy": sum(r["coverage"]["ok"] for r in rows) / n,
        "covered_accuracy": sum(r["covered"]["ok"] for r in rows) / n,
        "invalid_citations": sum(len(r["invalid_citations"]) for r in rows),
    }
    print(f"\nCobertura y RAG · {args.split} · {n} emails (siniestros nuevos y consultas de cobertura)")
    print(f"| Métrica | Valor |\n|---|---|\n| Artículo correcto recuperado (top {TOP_K}) | {summary['retrieval_hit_at_k']:.1%} |"
          f"\n| Cobertura correcta | {summary['coverage_accuracy']:.1%} |\n| Cubierto / no cubierto correcto | {summary['covered_accuracy']:.1%} |"
          f"\n| Citas inválidas | {summary['invalid_citations']} |")
    print("\nFallos:")
    for r in rows:
        if not (r["coverage"]["ok"] and r["covered"]["ok"]):
            print(f"  {r['id']}: cobertura {r['coverage']['expected']} -> {r['coverage']['predicted']}; "
                  f"cubierto {r['covered']['expected']} -> {r['covered']['predicted']}\n      {r['explanation']}")
    print("\nEjemplos de explicación para el gestor:")
    for r in rows[:3]:
        print(f"  {r['id']}: {r['explanation']}")

    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"coverage_{args.split}.json"
    out.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"\nResultados en {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
