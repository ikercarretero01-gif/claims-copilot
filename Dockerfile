# Imagen de la demo pública: API de FastAPI + panel de Next.js exportado, en un
# solo contenedor. No lleva claves ni llama a ningún LLM (modo demo).

# --- 1. Panel: exportación estática -------------------------------------------
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
ENV STATIC_EXPORT=1 NEXT_TELEMETRY_DISABLED=1
RUN npm run build

# --- 2. API -------------------------------------------------------------------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    OPENBLAS_NUM_THREADS=1 DEMO_MODE=true
WORKDIR /app

# Dependencias primero (capa cacheable), luego el código.
COPY pyproject.toml README.md ./
COPY src/ src/
RUN pip install -e .

COPY data/ data/
COPY --from=web /web/out web/out

# Sin privilegios: solo puede escribir en var/ (la base de datos de la demo).
RUN useradd --create-home --uid 10001 app && mkdir -p var && chown app:app var
USER app

EXPOSE 8000
CMD ["uvicorn", "claims_copilot.api:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
