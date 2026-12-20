# Design

## Context

See `proposal.md` for motivation and `specs/resilient-bed-assignment/spec.md` for normative behavior.

Observed baseline:
- `ConectorCamasHTTP.asignar_box` is a **single** `POST /asignar` with `CAMAS_TIMEOUT_SEG` (default 3 s) and classified `ResultadoAsignacionCamas` (`RT-03` D3).
- `UrgenciaConfig` already validates `CAMAS_REINTENTOS_MAX` (default 2).
- SQLite already has `asignacion_box` and `intento_asignacion` (`intento_asignacion.clave` FK → `asignacion_box.clave`; `asignacion_box.paciente_id` FK → `paciente`).
- `Repositorio` / `RepositorioEnMemoria` have **no** assignment-attempt methods.
- Application layer has no assignment use case (`aplicacion/` is events, queue, alerts, temporal evaluation).
- Simulator `POST /asignar` exists (`HU-07`). `POST /asignaciones-box` is documented in `docs/api-spec.yml` but is not implemented.

## Goals / Non-Goals

**Goals:**
- Own retries in `aplicacion/` so each HTTP attempt can be persisted and so adapter tests remain single-POST.
- Keep write transactions short: never wrap `asignar_box` in `ejecutar_en_transaccion`.
- Reuse existing schema; inject `reintentos_max: int` and `Reloj` without importing `UrgenciaConfig` into domain.

**Non-Goals:**
- New migrations, new env vars, circuit breaker, retry backoff, or `GET /estado` reconciliation.
- Closing assignment/episode state (that is the third phase of F4, `HU-05-02`).

## Decisions

1. **Retry loop in `ejecutar_llamadas_asignacion_resiliente` (`aplicacion/asignacion_camas.py`)**
   - Rationale: `RT-03` D3 rejected adapter retries because each attempt must be recorded and coordinated with `asignacion_box`.
   - Alternative: retries inside `ConectorCamasHTTP` — rejected; would hide attempts from persistence and violate the single-attempt port spec.

2. **Retryable set is the classified enum, not raw HTTP**
   - Retry: `timeout`, `error_conexion`, `http_503`, `http_5xx`.
   - Stop: `ok`, `http_4xx`, `respuesta_invalida`.
   - Rationale: adapter already maps transport/status to `EstadoIntentoCamas`; the use case must not re-parse HTTP.
   - Alternative: retry all non-`ok` — rejected (`architecture.md` §8.2).

3. **No sleep/backoff between attempts (`[DECISIÓN]` D9, no circuit breaker)**
   - Rationale: R5 is a fixed 3-attempt budget; a breaker that opens early would break CA5. Backoff would make tests slow and is not required.
   - Alternative: exponential backoff — rejected for this challenge.

4. **Minimal parent `asignacion_box` upsert; do not write `box` on HTTP success**
   - Insert if missing: `estado=EN_CURSO`, `box=NULL`, `total_intentos=0`, `en_curso_desde=Reloj.ahora()`.
   - If the row exists for the same `clave`, reuse it; **increment** `total_intentos` by one per persisted attempt (never assign `total_intentos` from a per-command loop index); set `ultimo_error` after each failed attempt; leave `estado` and `box` unchanged.
   - `numero_intento` is append-only per `clave`: next value is `1 + max(existing, 0)`, so a second command on the same `clave` continues `4`, `5`, … rather than rewriting `1`.
   - Rationale: FK requires a parent; writing `box` / `BOX_ASIGNADO` would steal `HU-05-02` close semantics. Loop-local numbering would reset counters when `HU-05-02` retries the command.
   - Alternative: drop the FK for this HU — rejected (schema already shipped).
   - Alternative: require a prior reserve from `HU-05-02` — rejected (circular dependency).

5. **Require an existing `paciente` row; classify assignment-parent integrity only**
   - Tests insert a `paciente` fixture (minimal `paciente_id`). Map SQLite `IntegrityError` **inside `asegurar_asignacion_box`** without leaking `sqlite3`:
     - Foreign-key failure on `paciente` → `paciente_desconocido`.
     - Unique conflict on `(paciente_id, episodio)` → `conflicto_episodio`.
     - Existing `clave` whose stored `paciente_id` or `episodio` differs from the caller → `conflicto_clave`.
   - Other repository writes keep an unclassified `ConflictoIntegridadError` (no assignment `codigo`).
   - In-memory repository enforces unique-episode and clave-identity rules so unit tests match SQLite.
   - Rationale: clinical episode creation is `HU-01`; a second `clave` for the same episode is not “unknown patient”; reusing a `clave` for another patient must not attach HTTP attempts to the original parent.
   - Alternative: insert `paciente` from the use case — rejected (would invent clinical state).
   - Alternative: map every `ConflictoIntegridadError` in `_ejecutar_escritura` — rejected (adversarial review; pollutes event-ingestion uniqueness).

6. **`reintentos_max` and clock are explicit parameters**
   - Signature sketch: `ejecutar_llamadas_asignacion_resiliente(repo, conector, reloj, paciente_id, episodio, clave, reintentos_max: int = 2)`.
   - Callers with `UrgenciaConfig` pass `CAMAS_REINTENTOS_MAX`. Domain stays free of pydantic-settings.
   - `intento_asignacion.creado_en` and new `en_curso_desde` use `Reloj.ahora()` (operational time), not `datetime.now()`.

7. **Repository surface**
   - `asegurar_asignacion_box(...)` — insert-if-absent parent.
   - `registrar_intento_asignacion(...)` — append attempt; update `total_intentos` / `ultimo_error`.
   - `listar_intentos_asignacion(clave)` — ordered by `numero_intento` for tests and later metrics.
   - Implement on `RepositorioSQLite` and `RepositorioEnMemoria` with the same contract.

8. **Transaction-boundary test and nested-TX rejection**
   - `Repositorio.en_transaccion` is true while `ejecutar_en_transaccion` is active (`RepositorioSQLite`: `_conn is not None`).
   - The use case MUST raise `ErrorAsignacionCamas(codigo=transaccion_abierta)` if invoked with that flag already true, before any bed-system call. `HU-05-02` must call this command **outside** its reserve/close transactions.
   - `RepositorioEnMemoria` (and/or a test spy) records whether `asignar_box` ran while `ejecutar_en_transaccion` was active. Fail the test if true.
   - Connector tests for the use case use `httpx.MockTransport` that raises `ReadTimeout` / `ConnectError` or returns status codes; **never** `time.sleep(3)`.

9. **No `urgencia` HTTP route in this change**
   - Curl **and** `TestClient` verification: `POST /asignaciones-box` remains unimplemented (expect FastAPI 404); exercise `simulador_camas` `POST /asignar` plus an in-process use-case call (pytest), not a new public API.

10. **Persist failure aborts the remaining HTTP budget**
    - After `asignar_box` returns, if `registrar_intento_asignacion` raises, the use case MUST propagate and MUST NOT continue the retry loop. Already-committed attempt rows stay.

## Risks / Trade-offs

- **[Risk] Leaving `asignacion_box` in `EN_CURSO` after success looks like an abandoned lock to `HU-05-02` (30 s rule)** → Mitigation: `HU-05-02` will own close/abandon. Tests for this HU assert `box` stays null and episode rows are untouched. Document the hand-off in `docs/development_guide.md`.
- **[Risk] Unique `(paciente_id, episodio)` conflicts if a different `clave` is used for the same episode** → Mitigation: map to `conflicto_episodio`. `HU-05-03` still freezes `box:{paciente_id}:{triage_event_id}` so callers do not mint colliding keys.
- **[Risk] Same `clave` reused with a different `paciente_id`/`episodio`** → Mitigation: map to `conflicto_clave` and do not call the bed system. Concurrent duplicate `numero_intento` remains out of scope (single-process challenge).
- **[Risk] Real simulator latency (up to 6 s) makes retries slow** → Mitigation: unit/integration tests use doubles/`MockTransport`; optional HU-07 `MODO_RAPIDO` / `POST /control` only if an in-process simulator test is added; no wall-clock 3–6 s sleeps.
- **[Risk] `HU-07` still open as an OpenSpec change** → Mitigation: implementation of this change assumes simulator routes already exist in code; archive `HU-07` before or alongside apply if process requires a single active change.

## Migration Plan

- No SQLite migration. Deploy is additive Python + tests.
- Rollback: revert the use case and repository methods; existing empty assignment tables remain valid.
- No production data to backfill.

## Open Questions

None that affect specs or task breakdown. Manual vs automatic assignment trigger stays Open Point 2 for `HU-05-02`.
