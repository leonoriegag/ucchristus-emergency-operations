# Development Guide

Operator-facing install, run, replay, and delivery steps live in the root [`README.md`](../README.md). This guide keeps the longer development reference.

This guide provides setup, configuration, execution, and testing instructions for the **Emergency Triage & Bed Assignment Service** (`urgencia`) and its **Simulated Bed System** (`simulador_camas`).

## Prerequisites

- **Python 3.12**
- **pip** (or `uv` / virtual environment tooling)
- **Git**
- **OpenSpec CLI** (optional, for spec-driven workflow): Node.js `20.19.0+` and `@fission-ai/openspec`

## 1. Environment Setup

Create and activate a virtual environment, then install the project in editable mode with development dependencies:

```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows PowerShell:
.venv\Scripts\Activate.ps1

pip install -e ".[dev]"
```

> [!NOTE]
> Core runtime dependencies (`fastapi`, `pydantic`, `uvicorn`, `httpx`, `pydantic-settings`, `pytest`) are standard; `ruff` is used for linting and formatting.

## 2. Environment Configuration

Copy `.env.example` to `.env` and adjust values as needed. All settings are validated at startup via `pydantic-settings`.

### Emergency Service (`urgencia`) Variables

| Variable | Default | Description |
|---|---|---|
| `URGENCIA_BD` | `data/urgencia.db` | Path to the SQLite database file |
| `URL_CAMAS` | `http://localhost:8001` | Base URL of the Simulated Bed System |
| `CAMAS_TIMEOUT_SEG` | `3` | Maximum wait time per bed-system HTTP attempt (R5). Applied by `ConectorCamasHTTP`. |
| `CAMAS_REINTENTOS_MAX` | `2` | Extra retries after the first attempt (R5). Owned by `ejecutar_llamadas_asignacion_resiliente`, not by the HTTP adapter. Same `clave` on every attempt; each attempt is stored in `intento_asignacion` after the HTTP call (outside the SQLite write transaction). |
| `ASIGNACION_EN_CURSO_TTL_SEG` | `30` | Age in seconds at which an `EN_CURSO` lock can be claimed again. A younger lock makes `POST /asignaciones-box` return HTTP 422 `asignacion_en_curso`. |
| `RUTA_TIEMPOS_OBJETIVO` | `05_urgencia/tiempos_objetivo.json` | Target wait-time configuration by category (R2) |
| `SATURACION_UMBRAL_C3` | `5` | Minimum effective C3 waiting count for saturation alert (R7) |
| `SATURACION_VENTANA_MIN` | `60` | Rolling cooldown window in minutes for saturation alerts (R7) |
| `EVALUACION_INTERVALO_SEG` | `10.0` | Polling interval in seconds for autonomous temporal evaluation (HU-09) |
| `EVALUACION_AUTONOMA_HABILITADA` | `true` | Enables/disables the periodic background temporal evaluation task (HU-09) |

### Bed Simulator (`simulador_camas`) Variables

| Variable | Default | Description |
|---|---|---|
| `SEMILLA` | *(unset)* | Optional random seed for reproducible failure/latency sequences |
| `MODO_RAPIDO` | `false` | When `true`, divides simulated latencies by 10 for fast testing |
| `CANTIDAD_BOXES` | `8` | Size of the rotating box-label pool (`BOX-1` through `BOX-N`, then wrap) |
| `PROB_FALLO` | `0.2` | Probability of HTTP 503 response (1 in 5) |
| `LATENCIA_MAX_SEG` | `6` | Maximum simulated response latency in seconds |

Assignments live only in the simulator process. A new `clave` receives the next label, and after `CANTIDAD_BOXES` successes the next label is `BOX-1` again. Wrapping does not release a box, and the simulator never returns an exhaustion error. HTTP 503 does not store the `clave`.

`POST /control` accepts `fallos_consecutivos` (the next N new attempts return HTTP 503) and `retardo_seg` (forced wait in seconds, divided by 10 when `MODO_RAPIDO` is true). Send `retardo_seg: null` to return to the random wait. Omit a property to leave it unchanged. A successful attempt stores the `clave` before sleeping, so a later call for that `clave` returns the original box and ignores control. Pair `fallos_consecutivos` with `retardo_seg` when the client must observe a timeout before any box is stored.

## 3. Database Initialization

No external database server or ORM migration tool is required. SQLite (`sqlite3` with WAL mode) automatically applies versioned SQL migrations from `src/urgencia/infraestructura/persistencia/migraciones/` on application startup, tracked via `PRAGMA user_version`.

## 4. Running the Services

### Start the Simulated Bed System (port 8001)

```bash
python -m simulador_camas
```

For fast local testing with a deterministic seed:

```bash
# PowerShell
$env:SEMILLA="42"; $env:MODO_RAPIDO="true"; python -m simulador_camas

# Bash
SEMILLA=42 MODO_RAPIDO=true python -m simulador_camas
```

### Start the Emergency Triage Service (port 8000)

```bash
python -m urgencia servir
```

OpenAPI interactive documentation is available at `http://localhost:8000/docs`.

## 5. CLI Usage

The CLI (`src/urgencia/cli.py`) shares the same application use cases as the REST API. Implemented commands are `servir`, `cargar`, and `evaluar`. `cola` is **not implemented**; query the queue with `GET /cola`.

`cargar` reads UTF-8 JSONL in file order, one transaction per line, and prints a JSON summary (`recibidos`, `aceptados`, `duplicados`, `rechazados`). Optional `--corte YYYY-MM-DDTHH:MM` skips parseable `fecha_hora` after that cut. It does not call the bed system and does not run temporal evaluation.

Replay R7 after ingest: `python -m urgencia evaluar --referencia 2026-12-16T12:00`. Without `--referencia`, `evaluar` uses `Reloj.ahora()` (live HU-09). Dataset tests inject `RelojFijo` / `referencia` and never wait on wall clock.

```bash
python -m urgencia cargar 05_urgencia/eventos.jsonl --corte 2026-12-16T12:00
python -m urgencia evaluar --referencia 2026-12-16T12:00

# Display the prioritized queue (not implemented; use GET /cola)
# python -m urgencia cola --referencia 2026-12-16T11:05

python -m urgencia evaluar
```

## 6. Testing & Verification

### Run All Automated Tests

```bash
pytest
```

### Run by Test Layer

```bash
pytest tests/unitarios/          # Pure domain rules (no DB, no network)
pytest tests/integracion/        # HTTP contract + SQLite transactions
pytest tests/conector/           # Single-attempt adapter + application retries (MockTransport)
pytest tests/simulador/          # Bed simulator contract & fault injection
pytest tests/extremo_a_extremo/ tests/integracion/test_asignar_box_sqlite.py  # HU-08-03: CA1–CA6, dataset oracle, plus box-exclusivity concurrency
```

Retries for the bed system are application-owned (`src/urgencia/aplicacion/asignacion_camas.py`). Each HTTP attempt is appended to `intento_asignacion` with a monotonic `numero_intento` per `clave`; `total_intentos` increments and is not reset on a later command. Persistence integrity on the assignment parent is classified (`paciente_desconocido`, `conflicto_episodio`, `conflicto_clave`); other SQLite uniqueness failures stay unclassified. The resilient use case raises `transaccion_abierta` if invoked inside `ejecutar_en_transaccion`.

`POST /asignaciones-box` (`src/urgencia/aplicacion/asignar_box.py`) assigns one episode per command. An omitted body, `{}`, or null `paciente_id` selects the first eligible `EN_COLA` episode; an explicit id targets that patient. Reserve and close each use their own write transaction, and the bed HTTP call runs only after the reserve commits. The route reads the body on the event loop and runs the use case with `asyncio.to_thread` so other requests stay responsive. `ASIGNACION_EN_CURSO_TTL_SEG` bounds a fresh `EN_CURSO` lock. The first stored box returns HTTP 201 and leaves the patient `EN_COLA`. A repeat, a conflicting returned label for the same `clave`, or exhausted retries return HTTP 200. Exhausted retries set `PENDIENTE_DE_BOX` and keep the patient in the queue. When the returned label is already `BOX_ASIGNADO` to another episode and this episode has no stored box, the close is `box_ocupado`: HTTP 200 `pendiente_de_box`, `box` null, and one `inconsistencia_camas` alert. Pool wrap is not a release. The same `clave` is reused. A stored box on that `clave` is kept even if the new label is occupied. A free label after re-entry is the first response for the new `clave`; a `clave` the bed system already stored is not given a different label on a later command. If confirming the stored box hits the active-label index, that box stays and the command is `conflicto_integridad`.

Ingest (`POST /eventos`) and `GET /cola` do not call the bed system. When every attempt of a command times out or fails to connect, the episode stays `PENDIENTE_DE_BOX` in the queue. Recovery is the next `POST /asignaciones-box` for that episode, not a worker and not `GET /estado` from `urgencia`. If the last attempt of a command times out after the simulator has already stored the `clave` (store-before-sleep), `GET /estado` on the simulator lists that assignment while local state is still pending; the following command confirms the same box and does not add a second `pendiente_de_box` alert. If the episode leaves `EN_COLA` in that window (`inicio_atencion` or discharge), Group 1 does not release the external row and does not reconcile via `GET /estado`. HU-07 task 7.1 is evidenced on this branch by `pytest tests/extremo_a_extremo/` (dataset, CA1–CA6, out-of-order monotonicity). HU-08-03 also requires `pytest tests/integracion/test_asignar_box_sqlite.py` for box-exclusivity concurrency. Archiving `hu-07-bed-simulator` remains a separate process step.

Official simulator contract: `POST /asignar` and `GET /estado`. Extensions for tests: `SEMILLA`, `MODO_RAPIDO`, `CANTIDAD_BOXES`, `POST /control`. HTTP 503 does not bind a `clave`. Pool wrap is not a release. There is no box-release operation.

```bash
pytest tests/unitarios/test_asignar_box.py
pytest tests/integracion/test_asignar_box_sqlite.py
pytest tests/integracion/test_asignaciones_box_http.py
pytest tests/integracion/test_continuidad_camas_caidas.py
pytest tests/simulador/test_servicio_camas.py
pytest tests/extremo_a_extremo/
pytest tests/extremo_a_extremo/test_recuperacion_pendiente_respuesta_tardia.py
```

### Coverage & Linting

```bash
pytest --cov=src --cov-report=term-missing
ruff check .
ruff format --check .
```

### Reference Dataset Verification

Run the verification script to contrast full dataset processing against `05_urgencia/ejemplos_aceptacion.json`:

```bash
python scripts/verificar_ejemplos.py
python scripts/verificar_ejemplos.py --saturacion-dia
```

Figures are computed from processing versus `05_urgencia/ejemplos_aceptacion.json`; they are not hardcoded in production code. Default mode is the 12:00 `dia_completo` oracle. `--saturacion-dia` is a second replay through the last listed saturation minute.
