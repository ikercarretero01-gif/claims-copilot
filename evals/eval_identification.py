"""Evalúa la identificación de cliente, póliza y siniestro.

    python evals/eval_identification.py --method rules --split dev   # sin LLM, gratis
    python evals/eval_identification.py --method agent --split dev   # agente con herramientas

Usa como entrada la clasificación que hizo el sistema en la fase 1 (no la
etiqueta correcta), para medir el comportamiento real del flujo encadenado.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from claims_copilot.domain.cases import Category, Flag, LabeledEmail
from claims_copilot.evaluation import latency_summary
from claims_copilot.identification.pipeline import identify
from claims_copilot.identification.rules import identify_by_rules
from claims_copilot.repository import JsonRepository

ROOT = Path(__file__).resolve().parents[1]
EMAILS = ROOT / "data" / "emails"
RESULTS = ROOT / "evals" / "results"
CACHE = ROOT / "evals" / ".cache" / "identification"
FIELDS = ("customer_id", "policy_number", "claim_number")


def load_split(split: str) -> list[LabeledEmail]:
    ids = set(json.loads((EMAILS / "split.json").read_text(encoding="utf-8"))[split])
    with open(EMAILS / "emails.jsonl", encoding="utf-8") as f:
        return [e for line in f if line.strip() and (e := LabeledEmail.model_validate(json.loads(line))).id in ids]


def load_predicted_classification(split: str) -> dict[str, tuple[Category, str | None]]:
    rows = json.loads((RESULTS / f"classification_{split}.json").read_text(encoding="utf-8"))["rows"]
    return {r["id"]: (Category(r["predicted"]), r["predicted_line"]) for r in rows if r["predicted"] != "ERROR"}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", choices=["rules", "agent", "hybrid"], default="hybrid")
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    ap.add_argument("--delay", type=float, default=4.0, help="segundos entre llamadas al LLM")
    args = ap.parse_args()

    repo = JsonRepository()
    emails = load_split(args.split)
    predicted = load_predicted_classification(args.split)

    agent = None
    if args.method in ("agent", "hybrid"):
        from claims_copilot.config import get_settings
        from claims_copilot.identification.agent import PROMPT_VERSION, IdentificationAgent

        agent = IdentificationAgent(repo, get_settings(), delay_s=args.delay)

    last_stats: dict = {}

    def run_agent_cached(email, category, line):
        key = hashlib.sha256(f"{PROMPT_VERSION}|{agent.settings.llm_models}|{category}|{line}|{email.model_dump_json(exclude={'expected', 'note'})}".encode()).hexdigest()[:12]
        path = CACHE / f"{email.id}-{key}.json"
        if path.exists():
            cached = json.loads(path.read_text(encoding="utf-8"))
            last_stats.update({**cached["stats"], "cached": True})
            return agent.parse_cached(cached)
        ident, stats = agent.identify(email, category, line)
        last_stats.update(stats)
        if not stats.get("error"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"identification": ident.model_dump(mode="json"), "stats": stats},
                                       ensure_ascii=False, indent=2), encoding="utf-8")
        return ident

    rows, routed = [], 0
    for i, email in enumerate(emails, 1):
        category, line = predicted.get(email.id, (email.expected.category, email.expected.line))
        last_stats.clear()
        reason = None
        if args.method == "rules":
            ident = identify_by_rules(email, category, line, repo)
        elif args.method == "agent":
            ident = run_agent_cached(email, category, line)
        else:
            ident, reason = identify(email, category, line, repo, run_agent_cached)
            routed += reason is not None
        stats = dict(last_stats)
        if reason:
            stats["agent_reason"] = reason

        x = email.expected
        expected_flag = Flag.IDENTITY_NOT_VERIFIED in x.flags
        predicted_flag = bool(ident.customer_id) and not ident.identity_verified
        row = {"id": email.id, "category": category.value}
        for f in FIELDS:
            row[f] = {"expected": getattr(x, f), "predicted": getattr(ident, f), "ok": getattr(x, f) == getattr(ident, f)}
        row["identity_flag"] = {"expected": expected_flag, "predicted": predicted_flag, "ok": expected_flag == predicted_flag}
        row["all_ok"] = all(row[f]["ok"] for f in (*FIELDS, "identity_flag"))
        row["notes"], row["stats"] = ident.notes, stats
        rows.append(row)
        wrong = [f for f in (*FIELDS, "identity_flag") if not row[f]["ok"]]
        extra = f" · agente ({stats.get('agent_reason', '')}), {stats.get('tool_calls', 0)} herramientas" if stats else ""
        print(f"[{i:2}/{len(emails)}] {email.id} {'ok   ' if not wrong else 'FALLO'} {', '.join(wrong)}{extra}{' (caché)' if stats.get('cached') else ''}")

    n = len(rows)
    summary = {f: sum(r[f]["ok"] for r in rows) / n for f in (*FIELDS, "identity_flag")}
    summary["all_fields"] = sum(r["all_ok"] for r in rows) / n
    flagged = [r for r in rows if r["identity_flag"]["expected"]]
    summary["identity_flag_recall"] = sum(r["identity_flag"]["predicted"] for r in flagged) / len(flagged) if flagged else None
    if args.method == "hybrid":
        summary["routed_to_agent"] = routed / n
    if agent:
        live = [r["stats"] for r in rows if r["stats"] and not r["stats"].get("error") and "latency_ms" in r["stats"]]
        summary["errors"] = sum(1 for r in rows if r["stats"].get("error"))
        summary["avg_tool_calls"] = sum(r["stats"].get("tool_calls", 0) for r in rows) / n
        summary["avg_llm_calls"] = sum(r["stats"].get("llm_calls", 0) for r in rows) / n
        summary["latency"] = latency_summary([s["latency_ms"] for s in live])
        summary["tokens"] = {k: sum(r["stats"].get(k, 0) or 0 for r in rows) for k in ("input_tokens", "output_tokens")}

    print(f"\n{args.method} · {args.split} · {n} emails")
    print("| Campo | Acierto |\n|---|---|")
    for k in (*FIELDS, "identity_flag", "all_fields"):
        print(f"| {k} | {summary[k]:.1%} |")
    print(f"Recall de 'identidad no verificada': {summary['identity_flag_recall']:.0%}")
    if args.method == "hybrid":
        print(f"Emails que necesitaron el agente: {summary['routed_to_agent']:.0%}")
    if agent:
        print(f"Herramientas por email: {summary['avg_tool_calls']:.1f} · llamadas al LLM por email: {summary['avg_llm_calls']:.1f}"
              f" · errores: {summary['errors']} · latencia: {summary['latency']} · tokens: {summary['tokens']}")
    print("\nFallos:")
    for r in rows:
        if not r["all_ok"]:
            diffs = "; ".join(f"{f}: esperado={r[f]['expected']} predicho={r[f]['predicted']}"
                              for f in (*FIELDS, "identity_flag") if not r[f]["ok"])
            print(f"  {r['id']} [{r['category']}] {diffs}" + (f"\n      nota: {r['notes'][:200]}" if agent and r["notes"] else ""))

    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"identification_{args.method}_{args.split}.json"
    out.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"\nResultados en {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
