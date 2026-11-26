"""Índice vectorial de las condiciones y búsqueda con filtro por metadatos.

Con 27 artículos, una búsqueda exacta en memoria con NumPy tarda microsegundos:
una base de datos vectorial no aportaría nada todavía. En la fase 6 los
vectores pasarán a PostgreSQL con pgvector, junto al resto de datos.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from .chunking import Chunk, load_all_chunks

INDEX_PATH = Path(__file__).resolve().parents[3] / "data" / "index" / "conditions.json"
EMBEDDING_MODEL = "models/gemini-embedding-001"
DIMENSIONS = 768


class Embedder(Protocol):
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


class GeminiEmbedder:
    """Embeddings de Gemini (capa gratuita). Documentos y consultas se codifican
    con un 'task_type' distinto: el modelo está entrenado para emparejarlos."""

    def __init__(self, api_key: str, dimensions: int = DIMENSIONS):
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        self.dimensions = dimensions
        self.model = GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL, google_api_key=api_key)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.model.embed_documents(texts, task_type="RETRIEVAL_DOCUMENT", output_dimensionality=self.dimensions)

    def embed_query(self, text: str) -> list[float]:
        return self.model.embed_query(text, task_type="RETRIEVAL_QUERY", output_dimensionality=self.dimensions)


def _normalize(m: np.ndarray) -> np.ndarray:
    # Al recortar dimensiones el vector deja de tener longitud 1: hay que renormalizar
    # para que el producto escalar vuelva a ser la similitud coseno.
    return m / np.linalg.norm(m, axis=-1, keepdims=True)


def _corpus_hash(chunks: list[Chunk]) -> str:
    return hashlib.sha256("".join(c.indexed_text for c in chunks).encode()).hexdigest()[:12]


def build_index(embedder: Embedder, chunks: list[Chunk] | None = None, path: Path = INDEX_PATH) -> Path:
    chunks = chunks or load_all_chunks()
    vectors = embedder.embed_documents([c.indexed_text for c in chunks])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "model": EMBEDDING_MODEL, "dimensions": len(vectors[0]), "corpus_hash": _corpus_hash(chunks),
        "chunks": [c.to_dict() for c in chunks], "vectors": vectors,
    }), encoding="utf-8")
    return path


@dataclass
class Hit:
    chunk: Chunk
    score: float


class ConditionsRetriever:
    def __init__(self, embedder: Embedder, path: Path = INDEX_PATH):
        data = json.loads(path.read_text(encoding="utf-8"))
        self.chunks = [Chunk(**c) for c in data["chunks"]]
        if data["corpus_hash"] != _corpus_hash(load_all_chunks()):
            raise RuntimeError("Las condiciones han cambiado desde que se creó el índice: ejecuta scripts/build_index.py")
        self.vectors = _normalize(np.array(data["vectors"], dtype=np.float32))
        self.embedder = embedder

    def search(self, query: str, line: str | None = None, k: int = 3) -> list[Hit]:
        q = _normalize(np.array(self.embedder.embed_query(query), dtype=np.float32))
        scores = self.vectors @ q
        candidates = [i for i, c in enumerate(self.chunks) if line is None or c.line == line]
        best = sorted(candidates, key=lambda i: scores[i], reverse=True)[:k]
        return [Hit(self.chunks[i], float(scores[i])) for i in best]

    def by_coverage(self, coverage: str) -> Chunk | None:
        return next((c for c in self.chunks if c.coverage == coverage), None)
