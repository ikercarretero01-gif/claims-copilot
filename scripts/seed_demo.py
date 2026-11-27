"""Mete en la cola un conjunto variado de emails del dataset para la demo.

    python scripts/seed_demo.py              # selección por defecto (14 casos)
    python scripts/seed_demo.py e001 e007    # o los que indiques

Después, `python -m claims_copilot.worker --once` los procesa (unos 20-30 s por caso
por el límite de la capa gratuita de Gemini).
"""

import json
import sys
from pathlib import Path

from claims_copilot.domain.cases import Email
from claims_copilot.runtime import database_path
from claims_copilot.store import CaseStore

EMAILS = Path(__file__).resolve().parents[1] / "data" / "emails" / "emails.jsonl"

# Uno o dos de cada tipo: siniestros con factura y presupuesto, importe alto,
# intento de manipulación, colisión sin culpa, sin cobertura, identidad no
# verificada, consultas, cambio de cuenta sospechoso, reclamación, spam y catalán.
DEMO = ["e001", "e007", "e015", "e044", "e003", "e008", "e013", "e016",
        "e024", "e029", "e033", "e034", "e039", "e041"]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ids = sys.argv[1:] or DEMO
    rows = {r["id"]: r for r in map(json.loads, open(EMAILS, encoding="utf-8"))}
    store = CaseStore(database_path())
    for i in ids:
        email = Email.model_validate({k: v for k, v in rows[i].items() if k not in ("expected", "note")})
        print(f"{i}: {'en cola' if store.enqueue(email) else 'ya existía'} · {email.subject}")


if __name__ == "__main__":
    main()
