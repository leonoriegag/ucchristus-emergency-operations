# Proposal

## Why

`R5` / `HU-05-01` requires `urgencia` to call the bed system with a 3-second per-attempt timeout, at most two extra retries on transient failures, a stable idempotency `clave`, and an audit row per HTTP attempt. `RT-03` already classifies a **single** `POST /asignar` call, and `HU-07` supplies the simulator, but no application use case owns the retry loop or persists `intento_asignacion` outside SQLite write transactions. Without that layer, `HU-05-02` cannot orchestrate assignment and CA5/CA6 cannot be proven.

## What Changes

- Add application use case `ejecutar_llamadas_asignacion_resiliente` that, given `paciente_id`, `episodio`, and a caller-supplied `clave`:
  - Ensures a parent `asignacion_box` row exists (FK for `intento_asignacion`).
  - Invokes `ConectorCamas.asignar_box` **outside** any write transaction.
  - Retries timeout, connection error, and HTTP 5xx (including 503) up to `CAMAS_REINTENTOS_MAX` extra times (default 2; 3 attempts total).
  - Does **not** retry HTTP 4xx or `respuesta_invalida`.
  - Reuses the exact same `clave` on every attempt.
  - Persists each attempt in `intento_asignacion` in a short write transaction **after** the HTTP call.
  - Returns a structured aggregate result (`exito`, `box`, attempt count, last outcome) without changing episode lifecycle.
  - Classifies assignment-parent integrity (`paciente_desconocido`, `conflicto_episodio`, `conflicto_clave`) and refuses invocation inside an open write transaction (`transaccion_abierta`).
- Extend `Repositorio` (SQLite + `RepositorioEnMemoria`) with assignment-attempt persistence methods. Tables already exist in `001_inicial.sql`; no schema change.
- Keep `ConectorCamasHTTP.asignar_box` as a **single** HTTP attempt (`[DECISIÓN]` RT-03 D3). Do **not** add retries, backoff, or a circuit breaker in the adapter (`[DECISIÓN]` D9).
- Document that retries are application-owned (`docs/development_guide.md`). No new `urgencia` HTTP route in this change.

### Out of Scope

- Graphical user interface, a real hospital bed system, and user authentication (`05_urgencia/`, `user-stories.md`).
- Patient selection, `POST /asignaciones-box`, episode `estado_box` transitions (`BOX_ASIGNADO` / `PENDIENTE_DE_BOX`), `pendiente_de_box` / `inconsistencia_camas` alerts, and `cambio_estado` of type `box` (`HU-05-02`).
- Idempotency-key format freeze, exclusive occupancy, and concurrent two-episode races (`HU-05-03`).
- Continuity of intake/queue while beds are down (`HU-05-04A`) and late-response / `GET /estado` reconciliation (`HU-05-04B`).
- `GET /metricas` (`HU-05-05`, P1) and structured logging as a blocker (`RT-05`, P1).
- Simulator contract changes (`HU-07` / `05_urgencia/sistema_camas_simulado.md`).

### Architectural Alignment Resolution

- **Box Assignment Trigger & Recovery (`docs/backend-standards.md` Open Point 2, D7/D9 vs `HU-05-02`/`HU-05-04B`)**: Remains **open**. This change implements only the resilient **call** (timeout, retries, same `clave`, attempt audit). It does **not** choose manual `POST /asignaciones-box` versus automatic orchestration, and it does **not** add background recovery.
- **Three-phase assignment**: Confirmed. HTTP stays outside write transactions. Reserve/close of clinical box state is deferred to `HU-05-02`; this HU only upserts a minimal `asignacion_box` parent so attempt rows can be stored.

## Capabilities

### New Capabilities

- `resilient-bed-assignment`: Application-owned retry policy for `POST /asignar`, same-`clave` retries, classified stop rules, and append-only `intento_asignacion` persistence outside SQLite write transactions.

### Modified Capabilities

- `ports-and-adapters`: Clarify that `ConectorCamas.asignar_box` remains a single attempt and that retry orchestration belongs in the application layer (existing single-attempt requirement stays; add the application-owned retry boundary).

## Impact

- **Code:** `src/urgencia/aplicacion/asignacion_camas.py` (new); `src/urgencia/dominio/puertos.py`; `src/urgencia/infraestructura/persistencia/repositorio.py`; `tests/dobles.py`. `ConectorCamasHTTP` unchanged except tests proving it is still one POST per call.
- **Tests:** `tests/unitarios/test_asignacion_resiliente.py`; `tests/integracion/test_asignacion_resiliente_sqlite.py`; connector-layer tests that the use case retries via `httpx.MockTransport` without sleeping 3–6 s.
- **API:** No new `urgencia` routes. Consumes existing `simulador_camas` `POST /asignar`.
- **Docs:** `docs/development_guide.md` (retries are application-owned). `docs/data-model.md` / `docs/api-spec.yml` unchanged unless a field mapping was previously underspecified for repository methods.
- **Dependencies:** `RT-03`, `RT-02`, `HU-07` (simulator). `CAMAS_TIMEOUT_SEG` and `CAMAS_REINTENTOS_MAX` already in `UrgenciaConfig`.
