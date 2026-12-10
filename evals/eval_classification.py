"""Evalúa el clasificador de emails contra el dataset etiquetado.

    python evals/eval_classification.py --split dev      # para mejorar el sistema
    python evals/eval_classification.py --split test     # SOLO para la nota final

Las respuestas del LLM se guardan en caché (por email, modelo y versión del
prompt): repetir la evaluación sin cambiar nada no gasta cuota de la API.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path

from claims_copilot.config import get_settings
from claims_copilot.domain.cases import Category, LabeledEmail
from claims_copilot.evaluation import classification_report, latency_summary
from claims_copilot.llm import structured_llm
from claims_copilot.triage.classifier import (
    PROMPT_VERSION,
    ClassificationResult,
    EmailClassification,
    EmailClassifier,
)

ROOT = Path(__file__).resolve().parents[1]
EMAILS = ROOT / "data" / "emails"
CACHE = ROOT / "evals" / ".cache" / "classification"
RESULTS = ROOT / "evals" / "results"


def load_split(split: str) -> list[LabeledEmail]:
    ids = set(json.loads((EMAILS / "split.json").read_text(encoding="utf-8"))[split])
    with open(EMAILS / "emails.jsonl", encoding="utf-8") as f:
        rows = [LabeledEmail.model_validate(json.loads(line)) for line in f if line.strip()]
    return [r for r in rows if r.id in ids]


def cache_path(email: LabeledEmail, models: str) -> Path:
    key = hashlib.sha256(f"{models}|{PROMPT_VERSION}|{email.model_dump_json(exclude={'expected', 'note'})}".encode())
    return CACHE / f"{email.id}-{key.hexdigest()[:12]}.json"


def classify_with_cache(classifier: EmailClassifier, email: LabeledEmail, models: str, delay: float) -> tuple[ClassificationResult, bool]:
    path = cache_path(email, models)
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        data["classification"] = EmailClassification.model_validate(data["classification"]) if data["classification"] else None
        return ClassificationResult(**data), True
    result = classifier.classify(email)
    if not result.error:  # los errores (cuota, red) no se cachean: se reintentan la próxima vez
        path.parent.mkdir(parents=True, exist_ok=True)
        data = asdict(result)
        data["classification"] = result.classification.model_dump(mode="json")
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    time.sleep(delay)
    return result, False


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    ap.add_argument("--delay", type=float, default=4.0, help="segundos entre llamadas (cuota gratuita)")
    args = ap.parse_args()

    settings = get_settings()
    classifier = EmailClassifier(structured_llm(EmailClassification, settings))
    emails = load_split(args.split)
    print(f"Clasificando {len(emails)} emails ({args.split}) · prompt {PROMPT_VERSION} · modelos {settings.llm_models}\n")

    rows, pairs, latencies, cached_n = [], [], [], 0
    for i, email in enumerate(emails, 1):
        result, cached = classify_with_cache(classifier, email, settings.llm_models, args.delay)
        cached_n += cached
        expected = email.expected.category.value
        predicted = result.classification.category.value if result.classification else "ERROR"
        ok = expected == predicted
        pairs.append((expected, predicted))
        if not cached and not result.error:
            latencies.append(result.latency_ms)
        mark = "ok   " if ok else "FALLO"
        print(f"[{i:2}/{len(emails)}] {email.id} {mark} esperado={expected:<22} predicho={predicted:<22} {'(caché)' if cached else result.model or ''}")
        rows.append({
            "id": email.id, "expected": expected, "predicted": predicted, "ok": ok,
            "expected_line": email.expected.line, "predicted_line": result.classification.line if result.classification else None,
            "rationale": result.classification.rationale if result.classification else None,
            "model": result.model, "error": result.error,
            "input_tokens": result.input_tokens, "output_tokens": result.output_tokens,
        })

    report = classification_report(pairs, [c.value for c in Category])
    with_line = [r for r in rows if r["expected_line"] is not None]
    report["line_accuracy"] = sum(r["expected_line"] == r["predicted_line"] for r in with_line) / len(with_line) if with_line else None
    report["errors"] = sum(1 for r in rows if r["error"])
    report["latency"] = latency_summary(latencies)
    report["tokens"] = {k: sum(r[k] or 0 for r in rows) for k in ("input_tokens", "output_tokens")}

    print(f"\nExactitud: {report['accuracy']:.1%} ({sum(r['ok'] for r in rows)}/{len(rows)}) · Macro-F1: {report['macro_f1']:.3f}"
          f" · Ramo correcto: {report['line_accuracy']:.1%} · Errores de API: {report['errors']} · En caché: {cached_n}")
    print("\n| Categoría | Precisión | Recall | F1 | Nº |\n|---|---|---|---|---|")
    for label, m in report["per_class"].items():
        if m["support"] or m["precision"]:
            print(f"| {label} | {m['precision']:.2f} | {m['recall']:.2f} | {m['f1']:.2f} | {m['support']} |")
    if report["confusion"]:
        print("\nConfusiones (esperado -> predicho):")
        for k, v in report["confusion"].items():
            print(f"  {k}: {v}")
    print("\nFallos explicados por el modelo:")
    for r in rows:
        if not r["ok"]:
            print(f"  {r['id']}: {r['rationale'] or r['error']}")

    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"classification_{args.split}.json"
    out.write_text(json.dumps({"prompt_version": PROMPT_VERSION, "models": settings.llm_models,
                               "report": report, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nResultados en {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
