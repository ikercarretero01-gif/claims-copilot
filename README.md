# Copiloto de siniestros · Nórtica Seguros

> **EN:** AI copilot for the claims and customer-service team of a (fictional) home and car insurer. It triages incoming customer emails, identifies the policy, checks coverage against the policy conditions, reads attachments and prepares the claim file for a human handler to approve. Work in progress.

**Estado:** en construcción · fase 1 de 8 completada.

El diseño completo (problema de negocio, casos de uso, reglas, arquitectura, seguridad y plan) está en [docs/diseno.md](docs/diseno.md).

## Progreso

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Documento de diseño | ✅ |
| 1 | Datos sintéticos, dataset etiquetado y clasificación de emails con salida estructurada | ✅ |
| 2 | Herramientas: identificar cliente, póliza y siniestros | ⏳ |
| 3 | RAG sobre las condiciones generales | |
| 4 | Grafo LangGraph con reglas de negocio y aprobación humana | |
| 5 | Lectura de adjuntos (PDF e imágenes) | |
| 6 | API, cola, worker y panel del gestor | |
| 7 | Evaluación completa y observabilidad | |
| 8 | Despliegue en Azure con IaC y CI/CD | |

## Resultados hasta ahora

Clasificación de emails en 7 categorías con Gemini (capa gratuita) y salida estructurada validada con Pydantic, sobre un dataset propio de 46 emails etiquetados (separado en desarrollo y test):

| Conjunto | Exactitud | Macro-F1 |
|---|---|---|
| Desarrollo (31) | 96,8 % | 0,972 |
| Test (15, evaluado una sola vez) | 100 % | 1,000 |

Con 15 emails de test, un fallo equivale a casi 7 puntos: el resultado indica que la clasificación funciona bien con este tipo de emails, no que sea perfecta.

## Ejecutar

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
python scripts/generate_data.py          # datos sintéticos (deterministas)
pytest                                   # tests, sin red ni LLM
python evals/eval_classification.py --split dev   # necesita GEMINI_API_KEY en .env
```

Todos los datos (clientes, pólizas, condiciones, emails) son **ficticios**.
