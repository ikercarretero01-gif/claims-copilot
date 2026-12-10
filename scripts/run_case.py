"""Procesa un email del dataset con el grafo completo y muestra la vista del gestor.

    python scripts/run_case.py e044                      # se detiene en la revisión
    python scripts/run_case.py e044 --decision aprobar   # y después la aprueba
"""

import argparse
import json
import sys
from pathlib import Path

from langgraph.types import Command

from claims_copilot.domain.cases import Email
from claims_copilot.graph import build_graph, default_services, make_checkpointer

EMAILS = Path(__file__).resolve().parents[1] / "data" / "emails" / "emails.jsonl"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("email_id")
    ap.add_argument("--decision", choices=["aprobar", "editar", "rechazar", "escalar"])
    args = ap.parse_args()

    row = next(json.loads(line) for line in open(EMAILS, encoding="utf-8") if json.loads(line)["id"] == args.email_id)
    email = Email.model_validate(row)
    app = build_graph(default_services(), make_checkpointer())
    cfg = {"configurable": {"thread_id": email.id}}

    state = app.invoke({"email": email}, cfg)
    print(f"\n=== Caso {email.id}: {email.subject} ===")
    print("\nRegistro de auditoría:")
    for a in state["audit"]:
        print(f"  [{a['node']}] {a['detail']}")
    if state.get("errors"):
        print("\nErrores:", state["errors"])
    d = state.get("decision")
    if d:
        print(f"\nAcción propuesta: {d.proposed_action} · Escalar: {'SÍ' if d.escalate else 'no'}")
        for r in d.reasons:
            print(f"  - {r}")
    if state.get("draft"):
        print(f"\nBorrador para el cliente:\nAsunto: {state['draft'].subject}\n{state['draft'].body}")

    if "__interrupt__" in state:
        print("\n⏸  El caso espera la decisión del gestor.")
        if args.decision:
            final = app.invoke(Command(resume={"decision": args.decision, "reviewer": "demo"}), cfg)
            print(f"▶  Decisión '{args.decision}' -> estado final: {final['status']}")
    else:
        print(f"\nEstado final: {state['status']}")


if __name__ == "__main__":
    main()
