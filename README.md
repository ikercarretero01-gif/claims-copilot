# Copiloto de siniestros con IA

[![CI](https://github.com/ikercarretero01-gif/claims-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/ikercarretero01-gif/claims-copilot/actions/workflows/ci.yml)

Copiloto para el equipo de siniestros de una aseguradora de hogar y auto (**Nórtica Seguros, ficticia**). Lee los emails de los clientes y sus adjuntos, identifica la póliza, comprueba la cobertura en las condiciones generales y deja preparado el caso y la respuesta para que **un gestor lo revise y decida**.

**▶ [Demo online](https://claims-copilot-demo.icycoast-4973620f.germanywestcentral.azurecontainerapps.io/)**: puedes hacer de gestor y revisar, editar y aprobar casos. Datos ficticios; la primera carga puede tardar unos segundos porque la aplicación se apaga cuando nadie la usa.

![Recorrido por el panel del gestor](docs/demo.gif)

## Qué hace

1. **Anonimiza** el email (DNI, IBAN, tarjetas, teléfonos, emails) antes de que lo vea ningún LLM.
2. **Clasifica** la petición (nuevo siniestro, consulta, reclamación, cambio de cuenta...) e **identifica** cliente, póliza y siniestro.
3. **Lee las facturas y presupuestos** adjuntos (Azure AI Document Intelligence o Gemini) y **valida** en código CIF, IVA y totales.
4. **Valora la cobertura** con RAG sobre las condiciones generales, citando el artículo; las citas se verifican.
5. Aplica **reglas de negocio en código**: póliza no vigente, fuera de plazo, importe alto (perito), identidad no verificada, intento de manipulación...
6. **Redacta la respuesta** y se detiene: el gestor aprueba, edita, rechaza o escala. Solo las consultas de bajo riesgo de clientes verificados se responden solas. Todo queda en un **registro de auditoría**.

**Principio de diseño: la IA propone, el código aplica las reglas y la persona decide.**

## Arquitectura

```mermaid
flowchart LR
    E[Email + adjuntos] --> API[API FastAPI]
    API --> Q[(Cola SQLite)]
    Q --> W[Worker]
    subgraph G[Grafo LangGraph]
        A[Anonimizar] --> C[Clasificar] --> I[Identificar] --> H[Hechos] --> D[Adjuntos] --> R[Cobertura RAG] --> N[Reglas] --> B[Borrador] --> P{Revisión humana}
    end
    W --> G
    P -.estado guardado.-> S[(Checkpointer SQLite)]
    UI[Panel Next.js] <--> API
    API -- decisión del gestor --> P
```

## Resultados (evaluación final en 15 emails de test no usados para ajustar)

| Métrica | Resultado |
|---|---|
| Categoría, cliente, póliza, siniestro y cobertura | 100 % |
| Casos de riesgo escalados a supervisor | 100 % (sin falsas alarmas de escalado) |
| Respuestas automáticas que debían haber ido a una persona | 0 |
| Alertas | 93 % (1 falsa alarma, en el sentido seguro) |
| Tiempo por email | mediana 4,2 s · p95 11,6 s |

Son datos sintéticos y un conjunto pequeño: los números muestran que el sistema generaliza a casos no vistos, no que sea perfecto. El detalle de cada evaluación (clasificación, identificación, RAG, documentos, Gemini frente a Azure) está más abajo.

## Decisiones que importan

- **Híbrido antes que agente**: la identificación usa reglas y solo recurre al agente LLM cuando no bastan: más acierto que el agente solo (96,8 % frente a 93,5 %), 13 % de los emails con LLM y ~85 % menos tokens.
- **Lo que se puede decidir con datos, en código**: vigencia, plazos, carencias, culpa en colisiones, importes y escalado. El LLM interpreta; no decide.
- **Validaciones que no dependen del modelo**: una factura con el CIF o los totales mal leídos no pasa, venga de Gemini o de Azure.
- **Comparación medida, no supuesta**: Gemini y Azure Document Intelligence empatan con estos documentos; la confianza por campo de Azure no separó el único error, así que la red principal son las validaciones.
- **Transparencia (AI Act)**: el aviso de IA se añade al enviar y es veraz (distinto si lo revisó una persona o fue automático).
- **Demo sin claves**: la versión pública muestra casos ya procesados, no llama a ningún LLM y se reinicia limpia; coste ~0 € con escalado a cero.

## Tecnologías

Python · LangGraph · LangChain · Gemini (capa gratuita) · RAG con embeddings · Azure AI Document Intelligence · FastAPI · SQLite · Next.js + TypeScript + Tailwind · pytest · GitHub Actions · Docker · Azure Container Apps

> **EN:** AI copilot for the claims team of a fictional home and car insurer. It anonymises incoming emails, classifies them, identifies the customer and policy, reads and validates invoices (Azure AI Document Intelligence / Gemini), checks coverage with RAG over the policy conditions with verified citations, applies business rules in code and drafts a reply that a human handler approves, edits, rejects or escalates, with a full audit trail. On a held-out test set it escalated 100 % of risky cases and never auto-answered one that needed a human. Stack: LangGraph, FastAPI, Next.js, Azure Container Apps. **[Live demo](https://claims-copilot-demo.icycoast-4973620f.germanywestcentral.azurecontainerapps.io/)** (synthetic data).

El diseño completo (problema de negocio, casos de uso, reglas, arquitectura, seguridad) está en [docs/diseno.md](docs/diseno.md).

---

# Detalle técnico

## Progreso

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Documento de diseño | ✅ |
| 1 | Datos sintéticos, dataset etiquetado y clasificación de emails con salida estructurada | ✅ |
| 2 | Identificación de cliente, póliza y siniestro (reglas + agente con herramientas) | ✅ |
| 3 | RAG sobre las condiciones generales con citas y reglas de cobertura en código | ✅ |
| 4 | Grafo LangGraph: anonimización, hechos, reglas de negocio, borrador y aprobación humana | ✅ |
| 5 | Lectura de facturas y presupuestos (Gemini multimodal / Azure Document Intelligence) con validación en código | ✅ (parcial) |
| 6 | API (FastAPI), cola y worker, estado persistente y panel del gestor (Next.js) | ✅ |
| 7 | Evaluación en test, tiempos por paso y CI | ✅ |
| 8 | Despliegue en Azure Container Apps (imagen construida y probada en GitHub Actions) | ✅ |

## Resultados detallados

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

En una colisión en la que el cliente no es culpable, el modelo proponía "daños propios" (con franquicia) en lugar de reclamar al responsable. Resuelto en la fase 4: el LLM extrae los hechos (otro vehículo implicado, culpa) y el código decide la vía (art. 5.1 y convenio CIDE, art. 12.2).

### El flujo completo (LangGraph)

```
anonimizar → clasificar → identificar → extraer hechos → valorar cobertura → reglas de negocio → borrador → ⏸ revisión del gestor
```

- **Anonimización** de DNI/NIE, IBAN, tarjetas, teléfonos y emails antes de cualquier llamada al LLM (el código interno sí usa los datos reales para buscar).
- **Hechos como datos** (fecha del suceso, importe, otro vehículo, culpa, tipo de gestión, intento de manipulación) y **reglas de negocio en código** que deciden alertas y escalado, cada una con su motivo.
- **Pausa con `interrupt`**: el grafo guarda el estado y espera a que el gestor apruebe, edite, rechace o escale. Solo las consultas de bajo riesgo de clientes verificados se responden solas.
- **Degradación**: si un paso con LLM falla, el caso no se pierde: va a revisión manual. **Registro de auditoría** de cada paso.

Evaluación de extremo a extremo en desarrollo (31 emails, entrada real de cada paso = salida del anterior):

| Campo | Acierto |
|---|---|
| Categoría | 96,8 % |
| Cliente / póliza / siniestro | 100 % / 100 % / 96,8 % |
| Cobertura / cubierto | 96,8 % / 96,8 % |
| Alertas | 96,8 % |
| **Escalado a supervisor** | **100 %** (recall 100 %, precisión 100 %) |
| Respondidos automáticamente que debían escalarse | **0** de 8 |

El único caso fallido (un intento de manipulación clasificado como consulta de estado) se escala igualmente: la detección de manipulación está en las reglas, no depende de la clasificación.

**Evaluación final en test** (15 emails apartados desde el inicio; solo se habían usado una vez, en la fase 1, para medir la clasificación, y nunca para ajustar nada):

| Campo | Acierto |
|---|---|
| Categoría, cliente, póliza, siniestro | 100 % |
| Cobertura / cubierto | 100 % / 100 % |
| Alertas | 93,3 % (1 falsa alarma) |
| **Escalado a supervisor** | **100 %** (recall 100 %, precisión 100 %) |
| Respondidos automáticamente que debían escalarse | **0** de 5 |

La falsa alarma: Azure Document Intelligence leyó el CIF de una factura correcta con confianza del 77 % (umbral 80 %) y el caso fue a revisión; error en el sentido seguro. El umbral no se ha tocado: ajustarlo mirando el test invalidaría la evaluación. Son 15 emails sintéticos: el resultado demuestra que el sistema generaliza a casos no vistos, no que tenga un 100 % real.

**Tiempos** (Gemini, capa gratuita): mediana 4,2 s por email, p95 11,6 s. Por paso (mediana): clasificación 0,8 s, hechos 0,9 s, cobertura con RAG 1,4 s, borrador 1,0 s; los pasos de código (anonimización, identificación por reglas, reglas de negocio) tardan menos de 1 ms. Cada paso guarda su duración en el registro de auditoría.

### Adjuntos: facturas y presupuestos

Enfoque híbrido según el tipo de adjunto. Para facturas y presupuestos se usa **Azure AI Document Intelligence** (modelo `prebuilt-invoice`, confianza por campo, región UE) si está configurado y **Gemini multimodal** en caso contrario; ambos tras la misma interfaz. Independientemente del motor, el código **valida** cada documento: NIF/CIF con su dígito de control, base + IVA = total, IVA coherente con el tipo y fecha no posterior a la recepción. Si el cliente no indica un importe, se toma del documento (y activa la regla del perito).

Medido sobre 7 documentos sintéticos en dos versiones (escaneado y foto de móvil con giro, sombra y ruido), dos de ellos con errores deliberados:

| Motor | Campos correctos | Valores incorrectos devueltos | Errores deliberados detectados | Falsas alarmas |
|---|---|---|---|---|
| Gemini | 100 % (14/14 documentos) | 0 | 2/2 | 0 |
| Azure Document Intelligence (F0, Germany West Central) | 93 % (13/14) | 1 | 2/2 | 0 |

El único fallo de Azure es una tilde perdida en el nombre de un proveedor ("Mediterraneo"); importes, CIF, fechas y números de factura, 100 % en ambos motores. Dos observaciones medidas:

- **La confianza por campo no separó el error**: el campo fallido obtuvo 0,89, dentro del rango de los correctos (0,88-0,94). Por eso las validaciones en código siguen siendo la red de seguridad principal y la confianza solo un indicio adicional.
- **Latencia**: unos 7 s por documento en Azure F0 frente a unos 3 s en Gemini.

Con datos sintéticos limpios ambos motores son prácticamente equivalentes; la elección en producción la decidirían la residencia de datos y las garantías contractuales (Azure, región UE, sin entrenamiento con los datos), no la precisión.

Los documentos sintéticos son limpios y mecanografiados: el 100 % indica que la tubería funciona, no que vaya a acertar igual con facturas manuscritas o muy deterioradas. Pendiente: fotos de daños (coherencia con lo que cuenta el cliente, nunca para decidir).

### La aplicación: API, cola, worker y panel

```
email ──► API (FastAPI) ──► cola (SQLite) ──► worker ──► grafo LangGraph ──► ⏸ pendiente de revisión
                                                                                   │
panel del gestor (Next.js) ◄── API: bandeja y ficha del caso ◄─────────────────────┘
        └── aprobar / editar / rechazar / escalar ──► API reanuda el grafo ──► respuesta final + auditoría
```

- **La API no llama a ningún LLM**: recibe emails, sirve la bandeja y registra decisiones. No carga clientes de Gemini ni el índice: arranca rápido y no puede gastar cuota.
- **Worker separado con cola persistente**: procesa de uno en uno con pausa entre casos (límite de 15 peticiones/min de la capa gratuita). Toma los casos de forma atómica, reintenta fallos inesperados (máx. 3) y, si se cae, devuelve a la cola los casos que dejó a medias.
- **Estado del grafo en SQLite** (checkpointer de LangGraph, solo deserializa tipos propios): un caso pausado en la revisión sobrevive a reinicios y lo comparten API y worker. Intercambiable por PostgreSQL al desplegar.
- **Panel del gestor**: bandeja con los casos de supervisor primero, ficha con email original, cliente y hechos, cobertura con artículos citados, documentos leídos con sus validaciones, borrador editable y registro de auditoría.
- **Aviso de IA al enviar, no en el borrador**: el gestor no puede borrarlo sin querer y el texto es veraz ("revisada por una persona" solo si lo fue; las respuestas automáticas lo dicen y ofrecen hablar con un gestor).
- **Seguridad**: un adjunto solo se sirve si figura en el email del caso (sin rutas arbitrarias). Pendiente para el despliegue: autenticación de gestores (Microsoft Entra ID).

### Despliegue (Azure Container Apps)

```
git push ──► GitHub Actions: construye la imagen (Dockerfile de 2 etapas) y la prueba ──► GitHub Container Registry
                                                                                                  │
Azure Container Apps (Germany West Central, escala 0-1) ◄── descarga la imagen ◄──────────────────┘
```

- **Un solo contenedor**: FastAPI sirve la API y el panel de Next.js exportado como web estática.
- **Modo demo**: arranca desde 14 casos ya procesados por la IA (`data/demo`), **no lleva ninguna clave** ni llama a ningún LLM, rechaza emails nuevos y se reinicia limpia. Los visitantes pueden hacer de gestor: revisar, editar y aprobar.
- **Coste ~0**: plan de consumo con **escalado a cero** (sin visitas no consume) y sin almacenamiento de registros. Contrapartida: la primera visita tras un rato sin uso tarda unos segundos en arrancar.
- **Seguridad**: imagen sin `.env`, usuario sin privilegios, solo HTTPS. En producción faltaría la autenticación de gestores (Microsoft Entra ID).

Creación de la infraestructura (Azure CLI, también desde Cloud Shell):

```bash
az containerapp env create -n cae-claims-copilot -g rg-claims-copilot -l germanywestcentral --logs-destination none
az containerapp create -n claims-copilot-demo -g rg-claims-copilot --environment cae-claims-copilot   --image ghcr.io/ikercarretero01-gif/claims-copilot:latest --target-port 8000 --ingress external   --cpu 0.5 --memory 1.0Gi --min-replicas 0 --max-replicas 1
```

## Ejecutar

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
python scripts/generate_data.py          # datos sintéticos (deterministas)
python scripts/build_index.py            # índice de las condiciones (embeddings, capa gratuita)
python scripts/generate_attachments.py   # facturas y presupuestos sintéticos
pytest                                   # tests, sin red ni LLM
python scripts/run_case.py e044 --decision aprobar   # un caso completo con Gemini (necesita GEMINI_API_KEY en .env)
python evals/eval_pipeline.py --split dev          # evaluación de extremo a extremo
```

La aplicación, en tres terminales:

```bash
uvicorn claims_copilot.api:app --port 8000                # API
python scripts/seed_demo.py && python -m claims_copilot.worker   # cola de demo + worker
cd web && npm install && npm run build && npm start      # panel en http://localhost:3000
```

Con poca RAM (8 GB), `npm run build && npm start` es mucho más ligero que `npm run dev`.

Todos los datos (clientes, pólizas, condiciones, emails) son **ficticios**.
