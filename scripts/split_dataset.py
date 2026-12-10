"""Divide el dataset de emails en desarrollo (dev) y test, estratificado por categoría.

- dev:  se puede mirar y usar para mejorar prompts.
- test: NO se mira mientras se mejora el sistema; solo sirve para la nota final.

Estratificado = cada categoría aparece en ambas partes en proporción parecida,
para que el test no se quede, por ejemplo, sin ninguna reclamación.

    python scripts/split_dataset.py
"""

import json
import random
from collections import defaultdict
from pathlib import Path

SEED = 7
TEST_FRACTION = 0.35
EMAILS = Path(__file__).resolve().parents[1] / "data" / "emails"


def main() -> None:
    rows = [json.loads(line) for line in open(EMAILS / "emails.jsonl", encoding="utf-8") if line.strip()]
    by_category: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        by_category[r["expected"]["category"]].append(r["id"])

    rng = random.Random(SEED)
    split = {"dev": [], "test": []}
    for _category, ids in sorted(by_category.items()):
        ids = sorted(ids)
        rng.shuffle(ids)
        n_test = max(1, round(len(ids) * TEST_FRACTION))
        split["test"] += ids[:n_test]
        split["dev"] += ids[n_test:]
    split = {k: sorted(v) for k, v in split.items()}

    (EMAILS / "split.json").write_text(json.dumps(split, indent=2), encoding="utf-8")
    print(f"dev: {len(split['dev'])} emails · test: {len(split['test'])} emails")


if __name__ == "__main__":
    main()
