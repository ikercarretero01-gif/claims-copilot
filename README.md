# Copiloto de siniestros · Nórtica Seguros

> **EN:** AI copilot for the claims and customer-service team of a (fictional) home and car insurer. It triages incoming customer emails, identifies the policy, checks coverage against the policy conditions, reads attachments and prepares the claim file for a human handler to approve. Work in progress.

**Estado:** en construcción · fase 2 de 8 completada.

El diseño completo (problema de negocio, casos de uso, reglas, arquitectura, seguridad y plan) está en [docs/diseno.md](docs/diseno.md).

## Progreso

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Documento de diseño | ✅ |
| 1 | Datos sintéticos, dataset etiquetado y clasificación de emails con salida estructurada | ✅ |
| 2 | Identificación de cliente, póliza y siniestro (reglas + agente con herramientas) | ✅ |
| 3 | RAG sobre las condiciones generales | ⏳ |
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

### Identificación: ¿hace falta un LLM?

Antes de usar un agente se midió una alternativa sin LLM. Resultado en desarrollo (31 emails):

| Método | Todos los campos correctos | Suplantación detectada | Emails que usan el LLM | Tokens |
|---|---|---|---|---|
| Reglas (email del remitente + expresiones regulares) | 93,5 % | 50 % | 0 % | 0 |
| Agente (Gemini + 7 herramientas de solo lectura) | 93,5 % | 100 % | 100 % | ~102.000 |
| **Híbrido** (reglas primero, agente solo si no bastan) | **96,8 %** | **100 %** | **13 %** | **~15.900** |

Se usa el híbrido. Las herramientas aplican minimización de datos (nunca devuelven DNI, IBAN, teléfono ni dirección) y la verificación de identidad la decide siempre el código, no el LLM.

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
