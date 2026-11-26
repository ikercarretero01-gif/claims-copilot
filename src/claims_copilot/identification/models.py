"""Resultado de la identificación: quién escribe y a qué póliza y siniestro se refiere."""

from typing import Literal

from pydantic import BaseModel, Field


class Identification(BaseModel):
    customer_id: str | None = Field(default=None, description="Cliente al que se refiere el email, o null si no es cliente.")
    policy_number: str | None = Field(default=None, description="Póliza afectada, o null si no se puede determinar una sola.")
    claim_number: str | None = Field(default=None, description="Siniestro existente al que se refiere, o null.")
    line: Literal["hogar", "auto"] | None = None
    identity_verified: bool = Field(
        default=False,
        description="Lo calcula el código, no el LLM: el remitente es el titular y los datos le pertenecen.",
    )
    notes: str = ""  # explicación breve, útil para el gestor y para depurar
