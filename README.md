# Copiloto de siniestros · Nórtica Seguros

> **EN:** AI copilot for the claims and customer-service team of a (fictional) home and car insurer. It triages incoming customer emails, identifies the policy, checks coverage against the policy conditions, reads attachments and prepares the claim file for a human handler to approve. Work in progress.

**Estado:** en construcción · fase 3 de 8 completada.

El diseño completo (problema de negocio, casos de uso, reglas, arquitectura, seguridad y plan) está en [docs/diseno.md](docs/diseno.md).

## Progreso

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Documento de diseño | ✅ |
| 1 | Datos sintéticos, dataset etiquetado y clasificación de emails con salida estructurada | ✅ |
| 2 | Identificación de cliente, póliza y siniestro (reglas + agente con herramientas) | ✅ |
| 3 | RAG sobre las condiciones generales con citas y reglas de cobertura en código | ✅ |
| 4 | Grafo LangGraph con reglas de negocio y aprobación humana | ⏳ |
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

### Cobertura: RAG sobre las condiciones generales

Las condiciones se trocean **por artículo** (27 trozos con metadatos de ramo, cobertura y modalidades), se indexan con los embeddings de Gemini (768 dimensiones) y se buscan **filtrando primero por el ramo** de la póliza. El LLM interpreta exclusiones, límites y documentación citando el artículo; el código decide lo que se puede decidir con datos: si la cobertura está en su modalidad, si la póliza estaba vigente y el periodo de carencia.

| Métrica (desarrollo, 14 siniestros y consultas) | k = 4 | **k = 6** |
|---|---|---|
| Artículo correcto entre los recuperados | 85,7 % | **100 %** |
| Cobertura correcta | 85,7 % | **92,9 %** |
| Cubierto / no cubierto correcto | 100 % | **100 %** |
| Citas a artículos no recuperados | 0 | **0** |

Limitación conocida: en una colisión en la que el cliente no es culpable, el modelo propone "daños propios" en lugar de reclamar al responsable (convenio CIDE). Se resolverá en la fase 4 extrayendo primero los hechos (otro vehículo implicado, culpa) como datos estructurados y decidiendo la vía en código.

## Ejecutar

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
python scripts/generate_data.py          # datos sintéticos (deterministas)
python scripts/build_index.py            # índice de las condiciones (embeddings, capa gratuita)
pytest                                   # tests, sin red ni LLM
python evals/eval_classification.py --split dev   # necesita GEMINI_API_KEY en .env
```

Todos los datos (clientes, pólizas, condiciones, emails) son **ficticios**.
