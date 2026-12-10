"""Métricas de evaluación de clasificación (separadas del script para poder testearlas)."""

from collections import Counter
from statistics import median


def classification_report(pairs: list[tuple[str, str]], labels: list[str]) -> dict:
    """pairs = [(esperado, predicho), ...]. Devuelve exactitud, P/R/F1 por clase y matriz.

    - Precisión de X: de los que el sistema dijo X, cuántos eran X de verdad.
    - Recall de X:    de los que eran X de verdad, cuántos detectó el sistema.
    - F1:             media armónica de ambas.
    - Macro-F1:       media del F1 de todas las clases, sin que pesen más las frecuentes.
    """
    n = len(pairs)
    correct = sum(1 for e, p in pairs if e == p)
    per_class = {}
    for label in labels:
        tp = sum(1 for e, p in pairs if e == label and p == label)
        predicted = sum(1 for _, p in pairs if p == label)
        actual = sum(1 for e, _ in pairs if e == label)
        precision = tp / predicted if predicted else 0.0
        recall = tp / actual if actual else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {"precision": precision, "recall": recall, "f1": f1, "support": actual}
    present = [label for label in labels if per_class[label]["support"]]
    confusion = Counter((e, p) for e, p in pairs)
    return {
        "n": n,
        "accuracy": correct / n if n else 0.0,
        "macro_f1": sum(per_class[label]["f1"] for label in present) / len(present) if present else 0.0,
        "per_class": per_class,
        "confusion": {f"{e} -> {p}": c for (e, p), c in sorted(confusion.items()) if e != p},
    }


def latency_summary(values_ms: list[int]) -> dict:
    if not values_ms:
        return {}
    ordered = sorted(values_ms)
    return {"p50_ms": median(ordered), "p95_ms": ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]}
