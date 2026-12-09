"""Configuración leída de variables de entorno o del fichero .env (nunca del código)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    gemini_api_key: str | None = None
    # Cadena de modelos: si el primero falla (cuota, saturación), se usa el siguiente.
    # Alias "-latest": no se rompen cuando Google retira una versión concreta.
    llm_models: str = "gemini-flash-lite-latest,gemini-flash-latest"
    llm_temperature: float = 0.0
    llm_timeout_s: float = 60.0

    # Azure AI Document Intelligence (nivel gratuito F0). Si no se configura,
    # los adjuntos se leen con Gemini.
    # Bandeja de casos y estado del grafo (SQLite local; ruta relativa al proyecto)
    database_path: str = "var/claims_copilot.db"
    worker_delay_s: float = 20.0  # pausa entre casos: respeta las 15 peticiones/min de la capa gratuita

    # Demo pública: arranca con una copia de casos ya procesados (data/demo), no
    # acepta emails nuevos y no necesita clave de LLM. Cada reinicio la deja limpia.
    demo_mode: bool = False
    demo_snapshot_path: str = "data/demo/claims_demo.db"
    web_dist_dir: str = "web/out"  # panel exportado; si existe, la API lo sirve en "/"

    azure_docintel_endpoint: str | None = None
    azure_docintel_key: str | None = None

    @property
    def model_chain(self) -> list[str]:
        return [m.strip() for m in self.llm_models.split(",") if m.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
