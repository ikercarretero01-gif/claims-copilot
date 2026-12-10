"""Evaluación de extremo a extremo: el grafo completo sobre el dataset.

    python evals/eval_pipeline.py --split dev
    python evals/eval_pipeline.py --split dev --ids e005 e015   # solo algunos

Mide lo que importa al negocio: ¿clasifica bien?, ¿identifica bien?, ¿marca
las alertas correctas?, ¿escala cuando debe? En escalado importa sobre todo
el recall: un caso de riesgo que no se escala es el error caro.
Cada email evaluado se guarda en caché (los que fallan por la API, no).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from statistics import median

from claims_copilot.domain.cases import Flag, LabeledEmail
from claims_copilot.evaluation import latency_summary
from claims_copilot.graph import build_graph, default_services, make_checkpointer

NODES = ["anonimizar", "clasificar", "identificar", "hechos", "adjuntos", "cobertura", "reglas", "borrador"]

ROOT = Path(__file__).resolve().parents[1]
EMAILS = ROOT / "data" / "emails"
RESULTS = ROOT / "evals" / "results"
CACHE = ROOT / "evals" / ".cache" / "pipeline"


def evaluate(email: LabeledEmail, state: dict) -> dict:
    x = email.expected
    c, ident, d, cov = state.get("classification"), state.get("identification"), state.get("decision"), state.get("coverage")
    predicted_flags = sorted(f.value for f in (d.flags if d else []))
    return {
        "id": email.id,
        "category": [x.category.value, c.category.value if c else None],
        "customer_id": [x.customer_id, ident.customer_id if ident else None],
        "policy_number": [x.policy_number, ident.policy_number if ident else None],
        "claim_number": [x.claim_number, ident.claim_number if ident else None],
        "coverage": [x.coverage.value if x.coverage else None, cov.coverage.value if cov and cov.coverage else None],
        "covered": [x.covered, cov.covered if cov else None],
        "flags": [sorted(f.value for f in x.flags), predicted_flags],
        "escalate": [x.escalate, d.escalate if d else True],
        "auto_sent": state.get("status") == "respondido_automaticamente",
        "errors": state.get("errors", []),
        "reasons": d.reasons if d else [],
        "step_ms": {a["node"]: a.get("ms") for a in state.get("audit", []) if a.get("ms") is not None},
    }


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    ap.add_argument("--ids", nargs="*")
    ap.add_argument("--delay", type=float, default=6.0)
    ap.add_argument("--fresh", action="store_true", help="ignora la caché")
    args = ap.parse_args()

    ids = set(json.loads((EMAILS / "split.json").read_text(encoding="utf-8"))[args.split])
    with open(EMAILS / "emails.jsonl", encoding="utf-8") as f:
        emails = [e for line in f if line.strip() and (e := LabeledEmail.model_validate(json.loads(line))).id in ids]
    if args.ids:
        emails = [e for e in emails if e.id in args.ids]

    app = build_graph(default_services(), make_checkpointer())
    rows = []
    for i, email in enumerate(emails, 1):
        path = CACHE / f"{email.id}.json"
        if path.exists() and not args.fresh:
            row = json.loads(path.read_text(encoding="utf-8"))
            tag = "(caché)"
        else:
            t0 = time.perf_counter()
            state = app.invoke({"email": email}, {"configurable": {"thread_id": f"eval-{email.id}-{time.time()}"}})
            row = evaluate(email, state)
            row["latency_s"] = round(time.perf_counter() - t0, 1)
            tag = f"{row['latency_s']} s"
            if not row["errors"]:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(row, ensure_ascii=False, indent=2), encoding="utf-8")
            time.sleep(args.delay)
        rows.append(row)
        wrong = [k for k in ("category", "customer_id", "policy_number", "claim_number", "coverage", "covered", "flags", "escalate")
                 if row[k][0] != row[k][1]]
        print(f"[{i:2}/{len(emails)}] {email.id} {'ok   ' if not wrong else 'FALLO'} {', '.join(wrong)} {tag}"
              + (f" ERRORES: {row['errors']}" if row["errors"] else ""))

    n = len(rows)
    acc = {k: sum(r[k][0] == r[k][1] for r in rows) / n
           for k in ("category", "customer_id", "policy_number", "claim_number", "coverage", "covered", "flags", "escalate")}
    must = [r for r in rows if r["escalate"][0]]
    flagged = {f.value: [r for r in rows if f.value in r["flags"][0]] for f in Flag}
    summary = {
        "n": n, "accuracy": acc,
        "escalate_recall": sum(r["escalate"][1] for r in must) / len(must) if must else None,
        "escalate_precision": (sum(r["escalate"][0] for r in rows if r["escalate"][1]) / max(1, sum(r["escalate"][1] for r in rows))),
        "flag_recall": {f: sum(f in r["flags"][1] for r in rs) / len(rs) for f, rs in flagged.items() if rs},
        "auto_sent": sum(r["auto_sent"] for r in rows),
        "auto_sent_wrongly": sum(r["auto_sent"] and r["escalate"][0] for r in rows),
        "emails_with_errors": sum(bool(r["errors"]) for r in rows),
        "latency_s": {k.replace("_ms", ""): v for k, v in
                      latency_summary([r["latency_s"] for r in rows if r.get("latency_s") is not None]).items()},
        "step_ms_p50": {node: median(v) for node in NODES
                        if (v := [r["step_ms"][node] for r in rows if node in r.get("step_ms", {})])},
    }
    print(f"\nExtremo a extremo · {args.split} · {n} emails")
    print("| Campo | Acierto |\n|---|---|")
    for k, v in acc.items():
        print(f"| {k} | {v:.1%} |")
    if summary["escalate_recall"] is not None:
        print(f"\nEscalado: recall {summary['escalate_recall']:.0%} · precisión {summary['escalate_precision']:.0%}")
    print("Recall por alerta:", {k: f"{v:.0%}" for k, v in summary["flag_recall"].items()})
    print(f"Respondidos automáticamente: {summary['auto_sent']} (de ellos, que debían escalarse: {summary['auto_sent_wrongly']})")
    print(f"Emails con errores de API: {summary['emails_with_errors']}")
    if summary["latency_s"]:
        print(f"Tiempo por email: mediana {summary['latency_s']['p50']} s · p95 {summary['latency_s']['p95']} s")
        print("Mediana por paso (ms):", summary["step_ms_p50"])
    print("\nDiferencias:")
    for r in rows:
        diffs = [f"{k}: {r[k][0]} -> {r[k][1]}" for k in ("category", "customer_id", "policy_number", "claim_number",
                                                           "coverage", "covered", "flags", "escalate") if r[k][0] != r[k][1]]
        if diffs:
            print(f"  {r['id']}: " + "; ".join(diffs))

    RESULTS.mkdir(parents=True, exist_ok=True)
    if not args.ids:
        (RESULTS / f"pipeline_{args.split}.json").write_text(
            json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
