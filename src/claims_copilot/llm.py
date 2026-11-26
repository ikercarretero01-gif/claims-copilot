"""Acceso al LLM, independiente del proveedor.

El resto del código pide "un modelo que devuelva este esquema Pydantic" y no
sabe si detrás hay Gemini, Azure OpenAI u otro. Para cambiar de proveedor
basta con cambiar esta función.
"""

from langchain_core.runnables import Runnable
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel

from .config import Settings, get_settings


class LLMNotConfigured(RuntimeError):
    pass


def _chat_model(name: str, settings: Settings) -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(
        model=name,
        google_api_key=settings.gemini_api_key,
        temperature=settings.llm_temperature,
        timeout=settings.llm_timeout_s,
        max_retries=2,  # reintentos con espera creciente ante 429/503
    )


def chat_models(settings: Settings | None = None) -> list[ChatGoogleGenerativeAI]:
    """La cadena de modelos, en orden de preferencia (para usar con herramientas)."""
    settings = settings or get_settings()
    if not settings.gemini_api_key:
        raise LLMNotConfigured("Falta GEMINI_API_KEY en el fichero .env")
    return [_chat_model(name, settings) for name in settings.model_chain]


def structured_llm(schema: type[BaseModel], settings: Settings | None = None) -> Runnable:
    """Modelo que devuelve `{"raw": mensaje, "parsed": objeto, "parsing_error": ...}`.

    - `parsed` es una instancia validada de `schema`.
    - `raw` conserva el mensaje original (tokens consumidos, modelo usado).
    Si el primer modelo de la cadena falla, LangChain prueba el siguiente.
    """
    settings = settings or get_settings()
    if not settings.gemini_api_key:
        raise LLMNotConfigured("Falta GEMINI_API_KEY en el fichero .env")
    chain = [
        _chat_model(name, settings).with_structured_output(schema, include_raw=True)
        for name in settings.model_chain
    ]
    return chain[0].with_fallbacks(chain[1:]) if len(chain) > 1 else chain[0]
