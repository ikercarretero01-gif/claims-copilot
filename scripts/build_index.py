"""Crea el índice vectorial de las condiciones generales (27 llamadas de embeddings, gratis).

    python scripts/build_index.py
"""

from claims_copilot.config import get_settings
from claims_copilot.rag.retriever import GeminiEmbedder, build_index

if __name__ == "__main__":
    path = build_index(GeminiEmbedder(get_settings().gemini_api_key))
    print(f"Índice creado en {path}")
