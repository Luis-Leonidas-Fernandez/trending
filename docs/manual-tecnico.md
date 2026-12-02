# Manual Técnico — Sistema Trending

Este documento consolida la arquitectura, el modelo de datos, los contratos de interfaz, la configuración y los procedimientos de operación, pruebas y mantenimiento del **Sistema Trending para Instagram**. Actúa como guía técnica maestra y punto de entrada hacia la documentación detallada en [`docs/`](README.md).

---

## 1. Visión General y Stack Tecnológico

**Trending** es una aplicación local desacoplada que automatiza el descubrimiento de tendencias, filtrado de duplicados, selección de tema, generación de texto e imagen con IA, persistencia y publicación simulada, auditoría de calidad y observabilidad histórica.

### Stack verificado ([`python_backend/requirements.txt`](../python_backend/requirements.txt) y [`.python-version`](../.python-version))
* **Runtime:** Python `3.14.5`.
* **Framework API:** FastAPI `0.128.8` + Uvicorn (`uvicorn[standard]==0.39.0`).
* **Validación de contratos:** Pydantic `2.13.4` (`pydantic==2.13.4`).
* **ORM y Persistencia:** SQLAlchemy `2.0.44` + SQLite 3 (con `PRAGMA foreign_keys=ON`).
* **Cliente HTTP:** HTTPX `0.28.1` (con soporte de cancelación cooperativa).
* **Configuración:** `python-dotenv==1.2.1`.
* **Frontend:** Vanilla HTML5, CSS y JavaScript ES2020 sin compiladores ni dependencias Node.js, servido con `python -m http.server`.
* **Calidad y Pruebas:** Pytest `8.4.2` y Ruff `0.15.15`.

### Topología de procesos y puertos
| Servicio | Comando / Origen | URL por defecto | Rol |
|---|---|---|---|
| **Backend API** | `uvicorn python_backend.main:app` | `http://127.0.0.1:8000` | API REST (`/api/*`), Swagger (`/docs`) y estáticos (`/assets/participante-5/`). |
| **Frontend Web** | `python -m http.server 5173 --directory frontend` | `http://127.0.0.1:5173` | Dashboard ([`index.html`](../frontend/index.html)) e Historial ([`history.html`](../frontend/history.html)). |
| **Spartan Provider** | Servicio externo auxiliar (opcional) | `http://127.0.0.1:20128` | Gateway local para inferencia de texto/imagen y flujo OAuth (`codex`, `gemini`). |

> [!NOTE]
> Más contexto en [architecture/overview.md](architecture/overview.md) y en los 16 registros de decisión arquitectónica ([adr/README.md](adr/README.md)).

---

## 2. Estructura del Repositorio y Capas

```text
trending/
├── python_backend/
│   ├── main.py                  # App FastAPI, CORS, StaticFiles, manejo 422 y routers
│   ├── data.py                  # Datos iniciales / utilidades de carga
│   ├── requirements.txt         # Dependencias Python fijadas
│   ├── database/
│   │   ├── connection.py        # Engine SQLite, sesiones e initialize_database()
│   │   ├── schema.sql           # DDL de referencia (4 tablas + 5 índices)
│   │   └── trending.sqlite      # Base de datos local por defecto
│   ├── models/                  # Modelos ORM SQLAlchemy (Base, Topic, Post, Log, PipelineRun)
│   ├── schemas/                 # Contratos Pydantic v2 (topic, post, log, output)
│   ├── repositories/            # Acceso a datos y transacciones (topic, post, log)
│   ├── routers/                 # Endpoints REST (/api/health, /topics, /posts, /logs, /ai, /pipeline)
│   └── services/                # Lógica de negocio por fase y servicios transversales
├── frontend/
│   ├── index.html               # Dashboard principal + controlador JS embebido
│   ├── history.html             # Vista de historial y reutilización de temas
│   └── history.js               # Controlador JS del historial
├── output/                      # Artefactos JSON versionados por participante + PNGs + pipeline_state.json
├── tools/
│   ├── pipeline_state.py        # CLI para inspeccionar, resetear o reconstruir pipeline_state.json
│   └── validate_output.py       # Validador CLI de contratos ParticipantOutput y assets
├── tests/                       # 11 módulos de pruebas automatizadas con Pytest
├── docs/                        # Manuales, arquitectura, ADRs, fases, API y guías operativas
├── Makefile                     # Atajos de desarrollo, estado, pruebas y linter
├── run.sh                       # Script unificado de instalación, chequeo y arranque
└── .env.example                 # Plantilla oficial de variables de entorno
```

### Reglas de arquitectura en capas ([ADR-0002](adr/ADR-0002-layered-architecture.md) / [components.md](architecture/components.md))
* **`routers/`**: reciben peticiones HTTP, validan parámetros y delegan en `repositories/` o `services/`. No contienen SQL ni lógica de negocio pesada.
* **`schemas/`**: validan payloads de entrada/salida y el contrato estándar `ParticipantOutput`.
* **`models/`**: declaran tablas, relaciones e índices ORM.
* **`repositories/`**: encapsulan consultas y escrituras SQLite con transacciones explícitas.
* **`services/`**: implementan la lógica pura de cada fase (`trends`, `duplicates`, `topic_selector`, `ai`, `instagram`, `metrics`) y la coordinación transversal (`pipeline`).

---

## 3. Modelo de Datos (SQLite)

Definido en [`python_backend/database/schema.sql`](../python_backend/database/schema.sql) y detallado en [architecture/database.md](architecture/database.md).

| Tabla | Clave Primaria | Relaciones / Índices | Propósito |
|---|---|---|---|
| `trending_topics` | `id` (INTEGER AI) | — | Temas descubiertos (`title`, `normalized_title`, `source`, `score`, `used` `0\|1`, `created_at`). |
| `generated_posts` | `id` (INTEGER AI) | `FK topic_id -> trending_topics(id)` | Posts generados (`image_url`, `caption`, `description`, `hashtags`, `status`: `draft` / `published_simulated`). |
| `publication_logs` | `id` (INTEGER AI) | `FK post_id -> generated_posts(id)` | Bitácora de publicaciones simuladas (`platform`, `status`, `response_json`, `error_message`). |
| `pipeline_runs` | `run_id` (TEXT PK) | Índices en `updated_at`, `status`, `topic_id`, `topic_title`, `post_id` | Historial correlacionado por corrida (`execution_mode`, JSON de pasos, outputs, errores, evidencia, `quality_score`). |

---

## 4. Pipeline por Fases, Contratos y Transversalidades

### 4.1. Contratos inter-fase (`output/`)
Cada fase produce un JSON validable que cumple el esquema `ParticipantOutput` ([`schemas/output_schema.py`](../python_backend/schemas/output_schema.py)) con `schema_version`, `run_id`, `participant`, `stage`, `generated_at`, `status` (`success` | `draft` | `error`), `data` y `errors`:

| Fase | Nombre UI | Participante / Servicio | Output en disco | Detalle técnico |
|---|---|---|---|---|
| **1** | Base | `database/`, `models/`, `repositories/`, `routers/` | — | [phase-01-backend.md](phases/phase-01-backend.md) |
| **2** | Descubrir | `participante-2` · [`trends_service.py`](../python_backend/services/trends/trends_service.py) | `output/participante-2/trends_v1_{id}.json` | [phase-02-discovery.md](phases/phase-02-discovery.md) |
| **3** | Filtrar | `participante-3` · [`duplicates_service.py`](../python_backend/services/duplicates/duplicates_service.py) | `output/participante-3/duplicates_v1_{id}.json` | [phase-03-duplicates.md](phases/phase-03-duplicates.md) |
| **4** | Elegir | `participante-4` · [`topic_selector_service.py`](../python_backend/services/topic_selector/topic_selector_service.py) | `output/participante-4/topic_selector_v1_{id}.json` | [phase-04-selection.md](phases/phase-04-selection.md) |
| **5** | Crear | `participante-5` · [`ai_service.py`](../python_backend/services/ai/ai_service.py) + [`spartan_auth_service.py`](../python_backend/services/ai/spartan_auth_service.py) | `output/participante-5/ai_v1_{id}.json` + `assets/*.png` | [phase-05-ai.md](phases/phase-05-ai.md) |
| **6** | Publicar | `participante-6` · [`instagram_service.py`](../python_backend/services/instagram/instagram_service.py) | `output/participante-6/instagram_v1_{id}.json` | [phase-06-publication.md](phases/phase-06-publication.md) |
| **7** | Medir / UI | `participante-7` · [`metrics_service.py`](../python_backend/services/metrics/metrics_service.py) + [`frontend/`](../frontend/index.html) | `output/participante-7/metrics_v1_{id}.json` | [phase-07-metrics-ui.md](phases/phase-07-metrics-ui.md) |

### 4.2. Scoring de Calidad Local (Fase 7)
[`metrics_service.py`](../python_backend/services/metrics/metrics_service.py) evalúa **8 comprobaciones** sobre el post, su archivo de imagen, su bitácora y el tema asociado:
1. `post_published_simulated`
2. `has_image`
3. `image_file_exists`
4. `has_caption`
5. `has_hashtags`
6. `has_publication_log`
7. `publication_log_success`
8. `topic_marked_used`

El puntaje se calcula como `round((passed / len(checks)) * 100)`. Cuando todas pasan (`score == 100`), el output se emite con `status = "success"`; en caso contrario, degrada a `status = "draft"` con `warnings`.

### 4.3. Mecanismos Transversales
* **Estado dual ([ADR-0014](adr/ADR-0014-dual-pipeline-state.md)):** El estado activo vive en [`output/pipeline_state.json`](../output/pipeline_state.json) (`pipeline_state_service.py`) y cada corrida se sincroniza en la tabla `pipeline_runs` (`pipeline_history_service.py`) correlacionada por `run_id`.
* **Reutilización manual (`manual_history_reuse`, [ADR-0009](adr/ADR-0009-pure-topic-selection.md)):** `POST /api/pipeline/topics/{topic_id}/reuse` genera un output de Fase 4 explícito, inicializa una nueva corrida en `idle` con `selected_steps = ["crear"]` y bloquea con HTTP `409 Conflict` los pasos previos (`descubrir`, `filtrar`, `elegir`) hasta reiniciar estado.
* **Cancelación cooperativa ([ADR-0015](adr/ADR-0015-cooperative-request-cancellation.md)):** `POST /api/pipeline/cancel` registra la cancelación en `pipeline_cancel_service.py` para abortar peticiones HTTPX en curso hacia Google Trends o Spartan y actualizar el estado a `cancelled`.
* **Resiliencia y fallbacks:**
  * Fase 2 ([ADR-0007](adr/ADR-0007-trends-rss-fallback.md)): si Google Trends RSS falla, emite tendencias de respaldo determinísticas y estado `draft`.
  * Fase 5 ([ADR-0010](adr/ADR-0010-spartan-ai-provider.md)): si `AI_DRY_RUN=true` o `AI_FALLBACK_ON_ERROR=true` ante fallo/timeout de Spartan, usa `DryRunAIClient` y marca `draft`.
  * Fase 6 ([ADR-0012](adr/ADR-0012-two-step-publication.md)): persiste el post en `draft` (`POST /api/pipeline/publish`) y simula la publicación en un segundo paso (`POST /api/pipeline/publish-simulated` o `POST /api/posts/{id}/publish-simulated`) sin contactar a Meta Graph API.

---

## 5. Catálogo Resumido de API REST

Todos los routers están montados en [`python_backend/main.py`](../python_backend/main.py) bajo el prefijo `/api` (excepto `/` y `/assets/participante-5`). Ver especificación detallada de payloads en [api/endpoints.md](api/endpoints.md) y documentación interactiva en `http://127.0.0.1:8000/docs`.

* **Sistema y estáticos:** `GET /`, `GET /api/health`, `GET /assets/participante-5/{filename}`
* **Temas:** `GET /api/topics`, `GET /api/topics/{topic_id}`, `POST /api/topics`
* **Posts y auditoría:** `GET /api/posts`, `GET /api/posts/{post_id}`, `POST /api/posts`, `GET /api/posts/audit/latest`, `GET /api/posts/{post_id}/audit`, `POST /api/posts/{post_id}/publish-simulated`
* **Logs:** `GET /api/logs`, `GET /api/logs/{log_id}`, `POST /api/logs`
* **Proveedores IA (Spartan OAuth):** `GET /api/ai/providers/status`, `GET /api/ai/providers/{provider}/status`, `POST /api/ai/providers/{provider}/connect`
* **Orquestación e historial del pipeline:**
  * `GET /api/pipeline/state`, `DELETE /api/pipeline/state`
  * `POST /api/pipeline/discover`, `POST /api/pipeline/filter`, `POST /api/pipeline/select`, `POST /api/pipeline/create`, `POST /api/pipeline/publish`
  * `POST /api/pipeline/publish-simulated`, `POST /api/pipeline/run`, `POST /api/pipeline/cancel`
  * `POST /api/pipeline/topics/{topic_id}/reuse`
  * `GET /api/pipeline/metrics/latest`
  * `GET /api/pipeline/runs`, `GET /api/pipeline/runs/{run_id}`, `GET /api/pipeline/history`

Los errores de validación Pydantic retornan HTTP `422` con formato `{ "success": false, "message": "JSON inválido", "errors": [...] }`.

---

## 6. Configuración (`.env`)

Plantilla base en [`.env.example`](../.env.example) y referencia completa en [operations/configuration.md](operations/configuration.md):

| Variable | Valor por defecto | Función |
|---|---|---|
| `PYTHON_DB_FILE` | `./python_backend/database/trending.sqlite` | Ruta al archivo SQLite. |
| `AI_PROVIDER` | `spartan` | Proveedor de IA configurado. |
| `AI_DRY_RUN` | `true` | `true` usa `DryRunAIClient` sin red; `false` consulta Spartan. |
| `AI_FALLBACK_ON_ERROR` | `true` | Activa fallback determinístico ante error o timeout de IA. |
| `AI_IMAGE_ENABLED` | `false` | Habilita generación de imagen PNG en Fase 5B (`/v1/images/generations`). |
| `SPARTAN_PROVIDER_BASE_URL` | `http://127.0.0.1:20128` | URL base del gateway Spartan. |
| `SPARTAN_PROVIDER_MODEL` | `gpt-5` | Modelo para generación de texto. |
| `SPARTAN_PROVIDER_IMAGE_MODEL` | *(vacío)* | Modelo específico de imagen (si se omite, hereda `SPARTAN_PROVIDER_MODEL`). |
| `SPARTAN_PROVIDER_IMAGE_SIZE` | `1024x1024` | Resolución de imagen solicitada. |
| `SPARTAN_PROVIDER_TIMEOUT_SECONDS` | `20` | Timeout HTTP para texto (segundos). |
| `SPARTAN_PROVIDER_IMAGE_TIMEOUT_SECONDS` | `120` | Timeout HTTP para imagen (segundos). |
| `SPARTAN_AUTH_TIMEOUT_SECONDS` | `10` | Timeout HTTP para consulta OAuth de proveedores. |
| `SPARTAN_APP_CLIENT_API_KEY` | *(vacío)* | Clave de cliente requerida cuando `AI_DRY_RUN=false`. |

En [`run.sh`](../run.sh) también pueden sobrescribirse `PYTHON_BIN`, `HOST` (`127.0.0.1`), `PORT` (`8000`), `FRONTEND_PORT` (`5173`) y `RELOAD` (`1`).

---

## 7. Operación, Herramientas CLI, Pruebas y Linter

### Comandos principales ([`Makefile`](../Makefile) y [`run.sh`](../run.sh))
```bash
# Instalación y verificación inicial
make install          # Equivalente a: ./run.sh --install --check
make check            # Verifica .venv, SQLite y dependencias sin levantar servidores

# Ejecución de servidores
make dev              # Equivalente a: ./run.sh (FastAPI :8000 + UI :5173)
make pipeline         # Ejecuta Fases 2 -> 3 -> 4 y luego levanta servidores
make api              # Solo FastAPI (--api-only)
./run.sh --no-reload  # Desactiva hot-reload de Uvicorn

# Pruebas y linter
make test             # .venv/bin/python -m pytest -q
make lint             # .venv/bin/python -m ruff check .
```

### Herramientas de diagnóstico y validación (`tools/`)
* **Estado del pipeline ([`tools/pipeline_state.py`](../tools/pipeline_state.py)):**
  * `make state` (`show`): muestra `output/pipeline_state.json` (o crea uno vacío si falta).
  * `make state-reset` (`reset`): limpia el progreso y genera un nuevo estado `idle` con nuevo `run_id`.
  * `make state-delete` (`delete`): elimina `output/pipeline_state.json`.
  * `make state-bootstrap` (`bootstrap-current`): reconstruye el estado a partir de los últimos outputs en disco de Fases 2, 3 y 4.
* **Validador de contratos ([`tools/validate_output.py`](../tools/validate_output.py)):**
  ```bash
  .venv/bin/python tools/validate_output.py output/participante-2/trends_v1_02b0af11.json
  ```
  Valida esquema Pydantic `ParticipantOutput`, convención de nombre `{stage}_v1_{id}.json` y existencia de assets PNG referenciados.

---

## 8. Guía de Mantenimiento y Extensión

1. **Agregar o modificar un endpoint:** definir/actualizar el esquema en `python_backend/schemas/`, implementar lógica en `services/` o `repositories/`, y exponer la ruta en `python_backend/routers/` sin incrustar SQL en el router.
2. **Cambiar el esquema de SQLite:** actualizar tanto el modelo ORM en `python_backend/models/` como el DDL en [`python_backend/database/schema.sql`](../python_backend/database/schema.sql) y verificar migración en [`connection.py`](../python_backend/database/connection.py).
3. **Modificar contratos de fase:** actualizar `schemas/output_schema.py`, [`tools/validate_output.py`](../tools/validate_output.py) y las pruebas en `tests/test_output_validation.py`.
4. **Verificación obligatoria antes de cerrar cambios:** ejecutar `make test` y `make lint`, y consultar [operations/troubleshooting.md](operations/troubleshooting.md) ante fallos de entorno, puertos o bloqueos de SQLite.
