---
description: Backend development standards, architecture, resilience patterns, and testing conventions for the Emergency Triage Service and Simulated Bed System (Python 3.12, FastAPI, SQLite, httpx).
globs: ["src/**/*.py", "tests/**/*.py", "scripts/**/*.py", "pyproject.toml"]
alwaysApply: true
---

# Backend Project Standards and Best Practices

## Table of Contents

- [Overview](#overview)
- [Technology Stack](#technology-stack)
- [Architecture Overview](#architecture-overview)
- [Domain Rules and Invariants](#domain-rules-and-invariants)
- [Architectural Alignment Points (Open)](#architectural-alignment-points-open)
- [SOLID and DRY Principles](#solid-and-dry-principles)
- [Coding Standards](#coding-standards)
- [API and Integration Standards](#api-and-integration-standards)
- [Database and Concurrency Patterns](#database-and-concurrency-patterns)
- [Testing Standards](#testing-standards)
- [Security and Configuration](#security-and-configuration)
- [Development Workflow](#development-workflow)

---

## Overview

This document defines the architecture, conventions, and engineering standards for the **Emergency Triage & Bed Assignment Service** (`urgencia`) and its **Simulated Bed System** (`simulador_camas`).

The system ingests emergency room events, maintains a prioritized waiting queue, detects wait-time SLA breaches and C3 saturation, escalates priorities deterministically, records a full state-change audit log, and assigns boxes through an unreliable external bed system.

**Out of Scope:** Graphical User Interface (GUI), real hospital bed system integration, and user authentication.

---

## Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| Language | Python 3.12 | Core runtime with full type annotations |
| Web / API | FastAPI 0.128, Pydantic 2.12, Uvicorn 0.44 | HTTP endpoints, schema validation, OpenAPI at `/docs` |
| Persistence | SQLite via `sqlite3` (stdlib, WAL mode) | Transactional storage with versioned SQL migrations |
| HTTP Client | `httpx` 0.28 (sync) | Explicit per-attempt timeout and mockable transport |
| Configuration | `pydantic-settings` 2.13 | Environment variable loading and startup validation |
| Testing | `pytest` 9.0, FastAPI `TestClient`, `httpx` | Unit, integration, connector, simulator, and E2E tests |
| Bed Simulator | FastAPI (separate app in same repo) | Simulates `/asignar`, `/estado`, and test `/control` |
| Code Quality | `ruff` | Linting and formatting |
| Data Formats | JSON (UTF-8), JSONL | API payloads and batch dataset ingestion |

---

## Architecture Overview

### Modular Monolith with Clean / Hexagonal Architecture

The backend is a **single-process modular monolith** (`urgencia`) accompanied by a small standalone simulator app (`simulador_camas`) in the same repository. Business logic lives in a **pure domain core** isolated behind explicit ports (interfaces).

**Dependency Rule:**
- `api/` and `cli.py` (input adapters) -> call only `aplicacion/`
- `aplicacion/` (use cases) -> calls `dominio/` and port interfaces in `dominio/puertos.py`
- `infraestructura/` (output adapters) -> implements `dominio/puertos.py`
- `dominio/` -> **zero imports** from FastAPI, `sqlite3`, `httpx`, or wall-clock `datetime.now()`

### Component Responsibilities

| Component | Type | Responsibility | Must NOT Do |
|---|---|---|---|
| `src/urgencia/api/` | Input adapter | Expose HTTP contract (`docs/api-spec.yml`), validate request shapes, map domain results to HTTP codes | Contain business rules |
| `src/urgencia/cli.py` | Input adapter | Load JSONL files, display queue and processing summary | Contain business rules |
| `src/urgencia/aplicacion/` | Use cases | Manage transaction boundaries; coordinate domain, repository, and bed connector | Compute domain rules directly |
| `src/urgencia/dominio/` | Pure core | State machine (R1), wait targets (R2), queue ordering (R3), escalation (R4), saturation (R7), reference-time evaluation | Perform I/O, DB access, or read wall clock |
| `src/urgencia/dominio/puertos.py` | Interfaces | `Repositorio`, `ConectorCamas`, `Reloj` protocols/ABCs | Contain concrete implementations |
| `src/urgencia/infraestructura/persistencia/` | Output adapter | Execute SQLite reads/writes in transactions; run migrations | Enforce business rules |
| `src/urgencia/infraestructura/camas/` | Output adapter | Call `POST /asignar` once with per-attempt timeout and classify the outcome | Retry, persist attempts, or select which patient gets a box |
| `src/urgencia/infraestructura/registro.py` | Infrastructure | Structured JSON logging and metric helpers | — |
| `src/simulador_camas/` | Separate app | Implement bed contract (`05_urgencia/sistema_camas_simulado.md`) with seed, fast mode, and `/control` | Track patient clinical state |

### Project Structure

```text
.
├── docs/                              # LIDR Specboot standards, API spec, data model, dev guide
├── openspec/                          # OpenSpec specs, changes, and config
├── 05_urgencia/                       # Original challenge fixtures and contracts
├── pyproject.toml                     # Dependencies, pytest, and ruff configuration
├── .env.example                       # Environment variable template
├── src/
│   ├── urgencia/
│   │   ├── __main__.py                # Entry point: python -m urgencia <command>
│   │   ├── cli.py                     # Commands: servir, cargar, evaluar (cola not implemented; use GET /cola)
│   │   ├── config.py                  # pydantic-settings configuration
│   │   ├── api/
│   │   │   ├── app.py
│   │   │   ├── errores.py
│   │   │   ├── esquemas.py
│   │   │   └── rutas/                 # eventos, cola, alertas, pacientes, registro, asignaciones, metricas, salud
│   │   ├── aplicacion/                # procesar_evento, cargar_jsonl, consultar_cola, asignar_box, evaluacion_temporal, etc.
│   │   ├── dominio/
│   │   │   ├── modelos.py
│   │   │   ├── estados.py             # State machine and rejection codes
│   │   │   ├── reglas.py              # R2, R3, R4, R7
│   │   │   ├── evaluacion.py          # Temporal evaluation
│   │   │   └── puertos.py             # Repository, BedConnector, Clock interfaces
│   │   └── infraestructura/
│   │       ├── persistencia/          # bd.py, repositorio.py, migraciones/001_inicial.sql
│   │       ├── camas/                 # conector_http.py
│   │       └── registro.py            # Structured JSON logger
│   └── simulador_camas/
│       ├── __main__.py
│       ├── app.py                     # /asignar, /estado, /control
│       └── servicio.py
├── tests/
│   ├── unitarios/
│   ├── integracion/
│   ├── conector/
│   ├── simulador/
│   └── extremo_a_extremo/             # Acceptance criteria CA1–CA6 & out-of-order tests
└── scripts/
    └── verificar_ejemplos.py          # Reproducible check against 05_urgencia/ejemplos_aceptacion.json
```

---

## Domain Rules and Invariants

For full schema details see [Data Model](./data-model.md); for HTTP contracts see [API Specification](./api-spec.yml).

### Key Domain Decisions (from `architecture.md`)
- **Explicit Domain Time**: Rules are evaluated against `fecha_hora` (event timestamp) or an explicit query `referencia` (`YYYY-MM-DDTHH:MM`, local time without timezone). Wall-clock time is used only for operational metadata (`recibido_en`, `en_curso_desde`) or default `referencia` when omitted.
- **Arrival-Order Processing**: Events are processed in arrival order without reordering. Out-of-order events for a patient are validated against current episode state, rejected with a stable `motivo_codigo`, and recorded for traceability.
- **Single Transaction per Event**: State transition, audit log (`cambio_estado`), and triggered alerts commit atomically. Duplicate `event_id` with identical payload is a no-op (`duplicado`); different payload is rejected (`duplicado_inconsistente`).
- **Deterministic Idempotency Key**: `box:{paciente_id}:{event_id_del_triage}` ensures retries never assign a second box and patient re-entries do not reuse a previous episode's box.
- **Informational `inicio_atencion.box`**: Stored as `box_evento` without cross-checking against the bed simulator (the dataset contains overlapping `box` values across concurrent attendances).

### System Invariants
1. An `event_id` produces domain side effects at most once.
2. A patient has at most one open episode at any time (re-entry is allowed only after `CERRADO`).
3. An episode escalates at most once (`C3 -> C2`, `C4 -> C3`, `C5 -> C4`); `C1` and `C2` never escalate.
4. At most one `saturacion` alert is emitted per 60-minute rolling window (based on effective `C3` count >= 5).
5. An episode has at most one assigned box, only when returned by the bed system.
6. `reloj_de_dominio` never moves backward.
7. A `PENDIENTE_DE_BOX` patient remains in `EN_COLA` and preserves priority.

---

## Architectural Alignment Points (Open)

The following tensions exist between `architecture.md` and `user-stories.md` and MUST be resolved explicitly during OpenSpec `enrich-us` / `propose` before implementation:

1. **Temporal Evaluation & Read-Only `GET` (`D6` vs `RT-06`, `HU-02`, `HU-03`, `HU-04`, `HU-09`) — RESOLVED (`RT-06`)**:
   - `GET` endpoints (`GET /cola`, `GET /alertas`, etc.) are strictly **read-only** and compute projections at `referencia` (explicit query parameter or `Reloj.ahora()`) without persisting alerts or escalations.
   - Persisting SLA breaches (`tiempo_excedido`), escalations (`escalamiento`), and saturation (`saturacion`) independently of incoming events is handled by `ejecutar_evaluacion_temporal` (`src/urgencia/aplicacion/evaluacion_temporal.py`) using the injectable `Reloj` port (`ahora_operativo`), which will be scheduled periodically by `HU-09`.

### Time-Source Matrix (`RT-06`)

| Rule / Operation | Time Source | Notes |
|---|---|---|
| Episode state transitions & monotonicity (`llegada`, `triage`, `inicio_atencion`, `alta`, `hospitalizacion`) | Event time (`fecha_hora`) | Validated against `paciente.ultimo_evento_en` |
| `sistema.reloj_de_dominio` | Event time (`fecha_hora`) | Monotonic high-water mark of accepted events |
| Operational SLA breaches (`tiempo_excedido`), escalations (`escalamiento`), and C3 `saturacion` | Operational time (`Reloj.ahora()` / `ahora_operativo`) | Evaluated via `ejecutar_evaluacion_temporal` without requiring new events |
| Read-only queue projection (`GET /cola`) | Explicit `referencia` or `Reloj.ahora()` | No DB writes on `GET` |
| Operational metadata (`recibido_en`, `en_curso_desde`) & retry scheduling | Operational time (`Reloj.ahora()`) | Injectable `RelojFijo` in tests |
2. **Box Assignment Trigger (`D7`/`D9` vs `HU-05-02`) — RESOLVED (`HU-05-02`); recovery — RESOLVED (`HU-05-04A` / reduced `HU-05-04B`)**:
   - The only trigger is `POST /asignaciones-box`. Omitting `paciente_id` selects the first eligible `EN_COLA` episode. Event ingestion, `GET`, and the CLI do not call the bed system. Ingest and `GET /cola` stay available when the bed system refuses connections (`HU-05-04A`).
   - Recovery of `PENDIENTE_DE_BOX` is a later `POST /asignaciones-box` with the stored `clave` `box:{paciente_id}:{triage_event_id}`. There is no worker, scheduler, circuit breaker, or `GET /estado` reconciliation inside `urgencia` (reduced `HU-05-04B`). If the last attempt of a command times out after the simulator has already bound that `clave`, the next command confirms the same box and does not emit a second `pendiente_de_box` alert. If the episode leaves `EN_COLA` while that `clave` is already stored externally, Group 1 does not release the box. HU-07 task 7.1 is evidenced by `pytest tests/extremo_a_extremo/` (dataset + CA1–CA6); archiving `hu-07-bed-simulator` is a separate step.
   - Local exclusivity (HU-05-03) is the partial unique index `uq_asignacion_box_box_activo`. D10 still means the simulator does not release labels; pool wrap is not a release.
3. **Unparseable Event Auditing (`architecture.md` §6.3 vs `HU-01-03`) — RESOLVED (`HU-01-03`)**:
   - `HU-01-03` takes precedence: every received payload, including malformed JSON and payloads missing `event_id`/`paciente_id`, is persisted append-only in `evento_recibido` (using a synthetic `INVALID:<uuid4>` `event_id` when missing/unparseable and `motivo_codigo = 'payload_invalido'`) before returning HTTP `400`.

---

## SOLID and DRY Principles

- **SRP**: Separate HTTP routing (`api/`), transaction orchestration (`aplicacion/`), pure rules (`dominio/`), and persistence/HTTP adapters (`infraestructura/`).
- **OCP / DIP**: Depend on `Repositorio`, `ConectorCamas`, and `Reloj` protocols in `dominio/puertos.py`; inject concrete adapters at startup or in tests.
- **ISP**: Keep port interfaces focused on the exact operations required by use cases.
- **DRY**: Centralize state transition rules in `dominio/estados.py`, temporal evaluation in `dominio/evaluacion.py`, and error mapping in `api/errores.py`. Never duplicate validation or escalation logic across `POST /eventos`, `POST /eventos/lote`, and `cli.py`. `POST /eventos/lote` runs the sequential batch off the event loop (`asyncio.to_thread`).

---

## Coding Standards

### Language and Naming Conventions
- **Python Style**: Follow PEP 8 enforced by `ruff` (line length, import sorting, lint rules in `pyproject.toml`).
- **Naming**: `snake_case` for modules, functions, variables, and methods; `PascalCase` for classes, Pydantic models, and enums; `UPPER_SNAKE_CASE` for constants.
- **Type Annotations**: Explicit parameter and return types on all functions and methods. Avoid `Any` unless strictly required at raw JSON boundaries.
- **Docstrings & Comments**: Write concise English docstrings for public classes/functions; comment non-obvious *why*, not *what*.

### Error Handling
- Define domain/application exception classes with stable `codigo` and `mensaje` attributes.
- Map all errors centrally in `api/errores.py` to the standard JSON error envelope:
  ```json
  {"error": {"codigo": "...", "mensaje": "...", "detalles": {}}}
  ```
- Never swallow database integrity conflicts silently; catch `sqlite3.IntegrityError` on `event_id` races and re-query to return `duplicado` or `duplicado_inconsistente`.

### Logging Standards
- Emit structured JSON logs to `stdout` via `infraestructura/registro.py`.
- Include correlation fields when available: `componente`, `operacion`, `event_id`, `paciente_id`, `clave`, `resultado`, `duracion_ms`.

---

## API and Integration Standards

### HTTP Conventions
- UTF-8 JSON payloads; timestamps in `YYYY-MM-DDTHH:MM` (local time, no timezone).
- Expose OpenAPI documentation at `/docs`.
- Keep all endpoints documented in [API Specification](./api-spec.yml).

### Resilient Bed System Connector (`infraestructura/camas/` + `aplicacion/asignacion_camas.py`)
- **Contract** (`05_urgencia/sistema_camas_simulado.md`): `POST /asignar` (`{"paciente_id", "clave"}` -> `{"paciente_id", "box"}`), latency 0–6 s, HTTP 503 ~20% of the time, idempotent by `clave`. The simulator rotates labels `BOX-1` through `BOX-{CANTIDAD_BOXES}` (default 8) and does not release boxes or report exhaustion (architecture D10).
- **Adapter (`ConectorCamasHTTP`)**: one `POST /asignar` per `asignar_box` call, timeout `CAMAS_TIMEOUT_SEG` (default `3` s), classified outcome (`ok`, `timeout`, `error_conexion`, `http_503`, `http_5xx`, `http_4xx`, `respuesta_invalida`).
- **Application policy (`ejecutar_llamadas_asignacion_resiliente`, HU-05-01, R5)**:
  - Retries: up to `CAMAS_REINTENTOS_MAX` (default `2`, i.e., 3 attempts total; max ~9 s per command) on timeout, connection error, or HTTP 5xx. No backoff and no circuit breaker (D9).
  - Do **not** retry on HTTP 4xx or `respuesta_invalida`.
  - Reuse the exact same `clave` across all attempts.
  - Record every HTTP attempt in `intento_asignacion` after the call, never inside an open write transaction. `numero_intento` is append-only per `clave`; `total_intentos` increments by one per row.
  - Refuse invocation while `Repositorio.en_transaccion` is true (`transaccion_abierta`). Classify assignment-parent integrity only: missing patient as `paciente_desconocido`, a second `clave` for the same episode as `conflicto_episodio`, and `clave` reuse with a mismatched patient/episode as `conflicto_clave`.
  - Do **not** close episode/`estado_box` to `BOX_ASIGNADO` or `PENDIENTE_DE_BOX` in this use case (`HU-05-02`).
  - If the bed system later returns a different `box` for an already-known `clave`, preserve the original box and emit an `inconsistencia_camas` alert (`HU-05-02`).

### Three-Phase Box Assignment (No External I/O in DB Transactions)
1. **Reserve** (short write transaction): Verify patient is `EN_COLA`, insert/update `asignacion_box` to `EN_CURSO`.
2. **Call Bed System** (outside any DB transaction): Execute up to 3 attempts with 3 s timeout and fixed `clave`.
3. **Close** (short write transaction):
   - Box returned and no other row holds it as `BOX_ASIGNADO` -> `BOX_ASIGNADO`, update patient, record `cambio_estado`.
   - Box returned that another row already holds as `BOX_ASIGNADO`, and this row has no stored box -> `PENDIENTE_DE_BOX`, `ultimo_error` `box_ocupado`, both box fields stay null, one `inconsistencia_camas` alert. A stored box on the same `clave` is kept. If confirming that stored box hits the active-label index, the box stays and the command is `conflicto_integridad`.
   - Retries exhausted or non-retryable error -> `PENDIENTE_DE_BOX`, keep patient in `EN_COLA`, emit `pendiente_de_box` alert once.
   - Patient left queue during HTTP call -> mark `ANULADA`, do not alter episode lifecycle.
   - Abandoned `EN_CURSO` reservations older than 30 s (wall clock) become eligible again.

---

## Database and Concurrency Patterns

- **SQLite WAL Mode**: Enable `PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON`, and `PRAGMA busy_timeout=5000` on connection startup.
- **Short Write Transactions**: Use `BEGIN IMMEDIATE` for write use cases so writers serialize cleanly while readers remain non-blocking.
- **Versioned Migrations**: Store schema in numbered SQL files (`infraestructura/persistencia/migraciones/001_inicial.sql`), applied inside a transaction at startup tracked via `PRAGMA user_version`.
- **Database-Enforced Integrity**: Rely on unique indexes (`evento_recibido(event_id)` for non-duplicates, `asignacion_box.clave`, `asignacion_box(paciente_id, episodio)`, `uq_asignacion_box_box_activo` on active `box` labels, `alerta.clave_dedup`), not just application checks.

---

## Testing Standards

- **TDD**: Write failing tests before implementing new domain rules or use cases.
- **Coverage Target**: >= 90% across domain, application, and adapter modules (`pytest --cov`).
- **Structure**: Follow the Arrange–Act–Assert (AAA) pattern with descriptive English test names (`test_should_<behavior>_when_<condition>`).
- **Test Levels**:
  - `tests/unitarios/`: Pure domain rules (transitions, R2, R3 tie-breaking, R4 single escalation & template, R7 rolling window) using in-memory objects only.
  - `tests/integracion/`: HTTP contract, SQLite transactions, unique constraints, rollback, migrations via `TestClient` + temp SQLite file.
  - `tests/conector/`: `httpx.MockTransport` for timeouts, retries, fixed key, 4xx/5xx/invalid body.
  - `tests/simulador/`: Simulator contract, deterministic seed, fast mode (`/10` latency), `POST /control`.
  - `tests/extremo_a_extremo/` plus `tests/integracion/test_asignar_box_sqlite.py`: HU-08-03 command — CA1–CA6, full dataset verification against `05_urgencia/ejemplos_aceptacion.json`, bed-system outage, out-of-order events, and box-exclusivity concurrency.
- **Determinism**: Use fast mode and injectable/mocked clocks in tests; never sleep for real 3–6 s delays in unit/integration suites.

---

## Security and Configuration

- Load all settings via `pydantic-settings` (`src/urgencia/config.py`) from environment variables or `.env` (never commit `.env` or secrets; maintain `.env.example`).
- Validate required configuration at startup (`URGENCIA_BD`, `URL_CAMAS`, `CAMAS_TIMEOUT_SEG`, `CAMAS_REINTENTOS_MAX`, `RUTA_TIEMPOS_OBJETIVO`, `SATURACION_UMBRAL_C3`, `SATURACION_VENTANA_MIN`).
- Authentication is explicitly out of scope for the challenge; document clearly in `README.md` that the service is intended for local/evaluation environments only.

---

## Development Workflow

- **Feature Branches**: Create a dedicated branch (`feature/<change-name>-backend`) before making changes.
- **Quality Gates**: Run `ruff check .` and `pytest` before committing; verify OpenAPI/data-model docs remain in sync with code changes.
- **Reference Verification**: Run `scripts/verificar_ejemplos.py` after dataset-related changes to confirm exact match with `05_urgencia/ejemplos_aceptacion.json`.
