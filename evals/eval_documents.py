"""Evalúa la extracción de facturas y presupuestos, campo a campo.

    python evals/eval_documents.py --engine gemini
    python evals/eval_documents.py --engine azure     # requiere el recurso F0 configurado

Para cada documento (versión escaneada y foto de móvil) mide:
  - acierto por campo (importes con tolerancia de 1 céntimo),
  - campos "inventados": el motor devuelve un valor y es incorrecto,
  - si las validaciones en código detectan los documentos con errores
    deliberados y no dan falsas alarmas en los correctos.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import date
from pathlib import Path

from claims_copilot.config import get_settings
from claims_copilot.documents.models import ExtractionResult, InvoiceData
from claims_copilot.documents.validation import validate_invoice

ROOT = Path(__file__).resolve().parents[1]
ATTACHMENTS = ROOT / "data" / "attachments"
RESULTS = ROOT / "evals" / "results"
CACHE = ROOT / "evals" / ".cache" / "documents"
FIELDS = ["supplier_name", "supplier_tax_id", "number", "issue_date", "base_amount", "vat_amount", "total"]


def same(field: str, expected, predicted) -> bool:
    if expected is None or predicted is None:
        return expected == predicted
    if field in ("base_amount", "vat_amount", "total"):
        return abs(float(expected) - float(predicted)) <= 0.01
    if field in ("supplier_name", "number", "supplier_tax_id"):
        def norm(s):
            return str(s).lower().replace(" ", "").replace(".", "").replace("-", "")
        return norm(expected) == norm(predicted)
    return str(expected) == str(predicted)


def make_extractor(engine: str):
    settings = get_settings()
    if engine == "azure":
        from claims_copilot.documents.extractors import AzureDocumentIntelligenceExtractor

        if not (settings.azure_docintel_endpoint and settings.azure_docintel_key):
            sys.exit("Configura AZURE_DOCINTEL_ENDPOINT y AZURE_DOCINTEL_KEY en el .env")
        return AzureDocumentIntelligenceExtractor(settings.azure_docintel_endpoint, settings.azure_docintel_key)
    from claims_copilot.documents.extractors import GeminiInvoiceExtractor
    from claims_copilot.llm import structured_llm

    return GeminiInvoiceExtractor(structured_llm(InvoiceData, settings))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["gemini", "azure"], default="gemini")
    ap.add_argument("--delay", type=float, default=5.0)
    args = ap.parse_args()

    extractor = make_extractor(args.engine)
    truth = json.loads((ATTACHMENTS / "ground_truth.json").read_text(encoding="utf-8"))
    rows = []
    for t in truth:
        expected = InvoiceData.model_validate(t["expected"])
        for variant, rel in t["files"].items():
            path = ATTACHMENTS / rel
            key = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
            cache = CACHE / f"{args.engine}-{t['doc_id']}-{variant}-{key}.json"
            if cache.exists():
                result, tag = ExtractionResult.model_validate_json(cache.read_text(encoding="utf-8")), "(caché)"
            else:
                t0 = time.perf_counter()
                result = extractor.extract(path)
                tag = f"{time.perf_counter() - t0:.1f} s"
                if not result.error:
                    cache.parent.mkdir(parents=True, exist_ok=True)
                    cache.write_text(result.model_dump_json(indent=2), encoding="utf-8")
                time.sleep(args.delay)

            got = result.data or InvoiceData()
            fields = {f: same(f, getattr(expected, f), getattr(got, f)) for f in FIELDS}
            invented = [f for f in FIELDS if not fields[f] and getattr(got, f) is not None]
            issues = validate_invoice(got, date(2026, 11, 21)) if result.data else ["sin datos"]
            row = {"doc": t["doc_id"], "variant": variant, "fields": fields, "invented": invented,
                   "issues": issues, "expected_problems": t["expected_problems"],
                   "confidence": result.confidence, "error": result.error}
            rows.append(row)
            wrong = [f for f, ok in fields.items() if not ok]
            print(f"{t['doc_id']} {variant:<9} {'ok   ' if not wrong else 'FALLO'} {', '.join(wrong)}"
                  f"{' · validación: ' + '; '.join(issues) if issues else ''} {tag}" + (f" ERROR {result.error}" if result.error else ""))

    n = len(rows)
    per_field = {f: sum(r["fields"][f] for r in rows) / n for f in FIELDS}
    broken = [r for r in rows if r["expected_problems"]]
    clean = [r for r in rows if not r["expected_problems"]]
    summary = {
        "engine": args.engine, "documents": n,
        "field_accuracy": per_field,
        "all_fields_ok": sum(all(r["fields"].values()) for r in rows) / n,
        "invented_values": sum(len(r["invented"]) for r in rows),
        "broken_detected": sum(bool(r["issues"]) for r in broken) / len(broken),
        "false_alarms": sum(bool(r["issues"]) for r in clean),
        "by_variant": {v: sum(all(r["fields"].values()) for r in rows if r["variant"] == v) / sum(r["variant"] == v for r in rows)
                       for v in ("escaneado", "foto")},
    }
    print(f"\nExtracción con {args.engine} · {n} documentos ({len(truth)} x escaneado/foto)")
    print("| Campo | Acierto |\n|---|---|")
    for f, v in per_field.items():
        print(f"| {f} | {v:.0%} |")
    print(f"\nDocumentos con todos los campos bien: {summary['all_fields_ok']:.0%} "
          f"(escaneado {summary['by_variant']['escaneado']:.0%}, foto {summary['by_variant']['foto']:.0%})")
    print(f"Valores incorrectos devueltos como si fueran buenos: {summary['invented_values']}")
    print(f"Documentos con errores deliberados detectados por las validaciones: {summary['broken_detected']:.0%}")
    print(f"Falsas alarmas en documentos correctos: {summary['false_alarms']}")

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"documents_{args.engine}.json").write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
