# Copiloto de siniestros con IA

[![CI](https://github.com/ikercarretero01-gif/claims-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/ikercarretero01-gif/claims-copilot/actions/workflows/ci.yml)
[![Demo](https://img.shields.io/badge/demo-online-2563eb)](https://claims-copilot-demo.icycoast-4973620f.germanywestcentral.azurecontainerapps.io/)
![Python](https://img.shields.io/badge/python-3.11%2B-3776ab)
[![Licencia: MIT](https://img.shields.io/badge/licencia-MIT-16a34a)](LICENSE)

Copiloto para el equipo de siniestros de una aseguradora de hogar y auto (**Nórtica Seguros, ficticia**). Lee los emails de los clientes y sus adjuntos, identifica la póliza, comprueba la cobertura en las condiciones generales y deja preparado el caso y la respuesta para que **un gestor lo revise y decida**.

**▶ [Probar la demo](https://claims-copilot-demo.icycoast-4973620f.germanywestcentral.azurecontainerapps.io/)**: haz de gestor y revisa, edita y aprueba casos ya procesados por la IA. Datos ficticios; la primera carga puede tardar unos segundos porque la aplicación se apaga cuando nadie la usa.

![Recorrido por el panel del gestor](docs/demo.gif)

## Qué hace

1. **Anonimiza** el email (DNI/NIE, IBAN, tarjetas, teléfonos, emails) antes de que lo vea ningún LLM.
2. **Clasifica** la petición e **identifica** cliente, póliza y siniestro, detectando suplantaciones.
3. **Lee facturas y presupuestos** (Azure AI Document Intelligence o Gemini) y los **valida** en código: CIF, IVA y totales.
4. **Valora la cobertura** con RAG sobre las condiciones generales, citando el artículo; cada cita se verifica.
5. Aplica **reglas de negocio en código**: póliza no vigente, fuera de plazo, importe alto (perito), identidad no verificada, intento de manipulación...
6. **Redacta la respuesta** y se detiene: el gestor aprueba, edita, rechaza o escala. Solo las consultas de bajo riesgo de clientes verificados se responden solas. Todo queda en un **registro de auditoría**.

> **La IA propone, el código aplica las reglas y la persona decide.**

## Arquitectura

![Arquitectura: entrada, grafo LangGraph y revisión humana](docs/architecture.png)

Cada email entra por la API y espera en una cola; un worker lo procesa con un grafo de **LangGraph** que se **pausa** antes de responder y guarda su estado, de modo que el caso sobrevive a reinicios hasta que el gestor decide desde el panel. La API nunca llama a un LLM.

## Resultados

Evaluación de extremo a extremo sobre **15 emails de test** que no se usaron para ajustar nada (cada paso recibe la salida real del anterior):

| Métrica | Resultado |
|---|---|
| Categoría, cliente, póliza, siniestro y cobertura | 100 % |
| Casos de riesgo escalados a un supervisor | 100 % (sin escalados de más) |
| Respuestas automáticas que debían haber ido a una persona | 0 |
| Alertas | 93 % (1 falsa alarma, en el sentido seguro) |
| Tiempo por email | mediana 4,2 s · p95 11,6 s |

Son datos sintéticos y un conjunto pequeño: los números muestran que el sistema generaliza a casos no vistos, no que sea perfecto. El detalle de cada componente está en [Evaluación](#evaluación).

## Decisiones de diseño

- **Híbrido antes que agente.** La identificación usa reglas y solo recurre a un agente con herramientas cuando no bastan: más acierto que el agente solo (96,8 % frente a 93,5 %), con LLM en el 13 % de los emails y ~85 % menos tokens.
- **Lo que se puede decidir con datos, en código.** Vigencia, plazos, carencias, culpa en colisiones, importes y escalado. El LLM interpreta; no decide.
- **Validaciones que no dependen del modelo.** Una factura con el CIF o los totales mal leídos no pasa, venga de Gemini o de Azure.
- **Comparación medida, no supuesta.** Gemini y Azure Document Intelligence empatan con estos documentos, y la confianza por campo de Azure no separó el único error: la red principal son las validaciones.
- **Seguridad desde el diseño.** Datos personales ocultos al LLM, contenido del cliente tratado siempre como datos (no instrucciones), herramientas de solo lectura con minimización de datos y deserialización restringida a tipos propios.
- **Transparencia (AI Act).** El aviso de IA se añade al enviar y es veraz: distinto si lo revisó una persona o fue automático.
- **Demo sin claves.** La versión pública muestra casos ya procesados, no llama a ningún LLM y se reinicia limpia; coste ~0 € con escalado a cero.

## Tecnologías

| Capa | Tecnologías |
|---|---|
| IA | LangGraph · LangChain · Gemini (salida estructurada, embeddings) · Azure AI Document Intelligence |
| Backend | Python · FastAPI · Pydantic · SQLite (cola y checkpointer de LangGraph) |
| Frontend | Next.js · TypeScript · Tailwind CSS |
| Calidad | pytest (68 tests, sin red ni LLM) · ruff · ESLint · evaluaciones propias |
| Despliegue | Docker · GitHub Actions · GitHub Container Registry · Azure Container Apps |

## Ejecutar en local

**Demo, sin claves** (igual que la versión online):

```bash
docker build -t claims-copilot .
docker run -p 8000:8000 claims-copilot      # http://localhost:8000
```

**Desarrollo completo**, procesando emails con Gemini (requiere una clave gratuita de [Google AI Studio](https://aistudio.google.com/apikey) en `.env`; ver [.env.example](.env.example)):

```bash
python -m venv .venv && .venv\Scripts\activate          # en Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
pytest                                                   # tests, sin red ni LLM

uvicorn claims_copilot.api:app --port 8000               # 1. API
python scripts/seed_demo.py && python -m claims_copilot.worker   # 2. encola 14 emails y los procesa
cd web && npm ci && npm run build && npm start           # 3. panel en http://localhost:3000
```

Un caso suelto por consola: `python scripts/run_case.py e044 --decision aprobar`.

## Estructura

```
src/claims_copilot/
├── graph.py            # grafo LangGraph: pasos, pausa y auditoría
├── privacy.py          # anonimización antes del LLM
├── triage/             # clasificación
├── identification/     # reglas + agente con herramientas
├── documents/          # extracción (Gemini / Azure) y validación de facturas
├── rag/ · coverage/    # índice de las condiciones y valoración de cobertura
├── business_rules.py   # alertas, escalado y envío automático
├── reply.py            # borrador y aviso de IA
├── api.py · service.py · store.py · worker.py   # aplicación
web/                    # panel del gestor (Next.js)
evals/                  # scripts de evaluación y resultados (evals/results)
data/                   # datos sintéticos: clientes, pólizas, condiciones, emails, adjuntos
docs/diseno.md          # documento de diseño: problema, reglas, arquitectura, seguridad
```

## Evaluación

Dataset propio de **46 emails etiquetados** (31 de desarrollo, 15 de test) con el resultado esperado de cada paso. Todas las cifras se pueden reproducir con los scripts de `evals/`.

<details>
<summary><b>Clasificación</b>: 7 categorías con salida estructurada</summary>

| Conjunto | Exactitud | Macro-F1 |
|---|---|---|
| Desarrollo (31) | 96,8 % | 0,972 |
| Test (15) | 100 % | 1,000 |

Con 15 emails, un fallo equivale a casi 7 puntos.
</details>

<details>
<summary><b>Identificación</b>: ¿hace falta un LLM?</summary>

| Método (desarrollo, 31 emails) | Todos los campos correctos | Suplantación detectada | Emails con LLM | Tokens |
|---|---|---|---|---|
| Reglas | 93,5 % | 50 % | 0 % | 0 |
| Agente (Gemini + 7 herramientas de solo lectura) | 93,5 % | 100 % | 100 % | ~102.000 |
| **Híbrido** (reglas primero, agente si no bastan) | **96,8 %** | **100 %** | **13 %** | **~15.900** |

Las herramientas nunca devuelven DNI, IBAN, teléfono ni dirección, y la verificación de identidad la decide el código.
</details>

<details>
<summary><b>Cobertura</b>: RAG sobre las condiciones generales</summary>

Las condiciones se trocean **por artículo** (27 fragmentos con metadatos de ramo, cobertura y modalidades) y se buscan filtrando primero por el ramo de la póliza.

| Métrica (desarrollo, 14 casos) | k = 4 | **k = 6** |
|---|---|---|
| Artículo correcto entre los recuperados | 85,7 % | **100 %** |
| Cobertura correcta | 85,7 % | **92,9 %** |
| Cubierto / no cubierto correcto | 100 % | **100 %** |
| Citas a artículos no recuperados | 0 | **0** |

En una colisión sin culpa del cliente, el modelo proponía "daños propios" (con franquicia) en lugar de reclamar al responsable. Se resolvió extrayendo los hechos (otro vehículo, culpa) y decidiendo la vía en código.
</details>

<details>
<summary><b>Extremo a extremo</b>: desarrollo y test</summary>

| Métrica | Desarrollo (31) | Test (15) |
|---|---|---|
| Categoría | 96,8 % | 100 % |
| Cliente / póliza / siniestro | 100 / 100 / 96,8 % | 100 / 100 / 100 % |
| Cobertura / cubierto | 96,8 / 96,8 % | 100 / 100 % |
| Alertas | 96,8 % | 93,3 % |
| Escalado (recall / precisión) | 100 / 100 % | 100 / 100 % |
| Respondidos solos que debían escalarse | 0 de 8 | 0 de 5 |

- En desarrollo, un intento de manipulación se clasificó mal y aun así se escaló: la detección está en las reglas, no depende de la clasificación.
- En test, la falsa alarma fue un CIF leído con confianza del 77 % (umbral 80 %). El umbral no se tocó: ajustarlo mirando el test invalidaría la evaluación.
- Tiempo mediano por paso: clasificación 0,8 s, hechos 0,9 s, cobertura con RAG 1,4 s, borrador 1,0 s; los pasos de código, menos de 1 ms.
</details>

<details>
<summary><b>Documentos</b>: Gemini frente a Azure Document Intelligence</summary>

7 facturas y presupuestos sintéticos en dos versiones (escaneado y foto de móvil con giro, sombra y ruido), dos con errores deliberados:

| Motor | Documentos con todos los campos bien | Valores incorrectos | Errores deliberados detectados | Falsas alarmas | Tiempo |
|---|---|---|---|---|---|
| Gemini | 14/14 | 0 | 2/2 | 0 | ~3 s |
| Azure Document Intelligence | 13/14 | 1 (una tilde) | 2/2 | 0 | ~7 s |

La confianza por campo de Azure no separó el error (0,89, dentro del rango de los correctos). Con documentos limpios ambos empatan: en producción decidirían la residencia de datos y las garantías contractuales.
</details>

## Despliegue

`git push` → GitHub Actions construye la imagen (Dockerfile de dos etapas), la **arranca y la prueba** y la publica en GitHub Container Registry → **Azure Container Apps** (Germany West Central, plan de consumo, escala 0-1, sin almacenamiento de registros). FastAPI sirve la API y el panel exportado: un solo contenedor sin claves, con usuario sin privilegios y solo HTTPS.

<details>
<summary>Comandos (Azure CLI)</summary>

```bash
az containerapp env create -n cae-claims-copilot -g rg-claims-copilot -l germanywestcentral --logs-destination none
az containerapp create -n claims-copilot-demo -g rg-claims-copilot --environment cae-claims-copilot \
  --image ghcr.io/ikercarretero01-gif/claims-copilot:latest --target-port 8000 --ingress external \
  --cpu 0.5 --memory 1.0Gi --min-replicas 0 --max-replicas 1

# nueva versión
az containerapp update -n claims-copilot-demo -g rg-claims-copilot --image ghcr.io/ikercarretero01-gif/claims-copilot:<commit>
```
</details>

## Limitaciones

- Datos sintéticos y conjunto de test pequeño (15 emails).
- La demo pública no procesa emails nuevos (para no exponer una clave de LLM) y no tiene autenticación; en producción, Microsoft Entra ID.
- No se analizan las fotos de daños, solo facturas y presupuestos.
- SQLite basta para una demo; para varios workers, PostgreSQL (el checkpointer y la cola se cambian sin tocar el resto).

El diseño completo, con el problema de negocio, las reglas y las decisiones que cambiaron por el camino, está en [docs/diseno.md](docs/diseno.md).

## English summary

AI copilot for the claims team of a fictional home and car insurer. It anonymises incoming emails, classifies them, identifies the customer and policy, reads and validates invoices (Azure AI Document Intelligence / Gemini), checks coverage with RAG over the policy conditions with verified citations, applies business rules in code and drafts a reply that a human handler approves, edits, rejects or escalates, with a full audit trail. On a held-out test set it escalated 100 % of risky cases and never auto-answered one that needed a human. Stack: LangGraph, FastAPI, Next.js, Docker, Azure Container Apps. **[Live demo](https://claims-copilot-demo.icycoast-4973620f.germanywestcentral.azurecontainerapps.io/)** (synthetic data).

## Licencia

[MIT](LICENSE). Todos los datos (clientes, pólizas, condiciones y emails) son ficticios.
