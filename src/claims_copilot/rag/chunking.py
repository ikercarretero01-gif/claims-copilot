"""Troceo de las condiciones generales por artículo.

La unidad es el artículo: es lo que el gestor cita ("art. 8.2") y lo que el
cliente necesita leer. Cortar cada N caracteres partiría las exclusiones de su
cobertura. Cada trozo lleva metadatos (ramo, código de cobertura, modalidades)
para poder filtrar ANTES de la búsqueda semántica.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

CONDITIONS_DIR = Path(__file__).resolve().parents[3] / "data" / "conditions"
FILES = {"hogar": "condiciones_hogar.md", "auto": "condiciones_auto.md"}

ARTICLE_RE = re.compile(r"^## Artículo (\d+)\. (.+)$", re.M)
CODE_RE = re.compile(r"Código de cobertura: `([a-z_]+)` · Modalidades: (.+)")


@dataclass
class Chunk:
    id: str            # p. ej. "hogar-art-8"
    line: str          # hogar | auto
    article: int
    title: str
    text: str
    coverage: str | None = None
    plans: list[str] = field(default_factory=list)

    @property
    def citation(self) -> str:
        return f"Condiciones {self.line}, art. {self.article} ({self.title})"

    @property
    def indexed_text(self) -> str:
        """Lo que se convierte en embedding: cabecera de contexto + texto."""
        return f"Seguro de {self.line}. Artículo {self.article}. {self.title}\n{self.text}"

    def to_dict(self) -> dict:
        return asdict(self)


def parse_conditions(markdown: str, line: str) -> list[Chunk]:
    matches = list(ARTICLE_RE.finditer(markdown))
    chunks = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(markdown)
        body = markdown[m.end():end].strip()
        code = CODE_RE.search(body)
        chunks.append(Chunk(
            id=f"{line}-art-{m.group(1)}",
            line=line,
            article=int(m.group(1)),
            title=m.group(2).strip(),
            text=body,
            coverage=code.group(1) if code else None,
            plans=[p.strip() for p in code.group(2).split(",")] if code else [],
        ))
    return chunks


def load_all_chunks(directory: Path = CONDITIONS_DIR) -> list[Chunk]:
    chunks = []
    for line, filename in FILES.items():
        chunks += parse_conditions((directory / filename).read_text(encoding="utf-8"), line)
    return chunks
