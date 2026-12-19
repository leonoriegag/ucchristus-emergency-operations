# Design

## Context

See `proposal.md` for motivation. Currently, `ejecutar_evaluacion_temporal` (`src/urgencia/aplicacion/evaluacion_temporal.py`) encapsulates atomic temporal evaluation using `Repositorio` and `Reloj` ports, and `create_app` (`src/urgencia/api/app.py`) stores `app.state.config` (`UrgenciaConfig`) and `app.state.reloj` (`RelojSistema` or injected test clock). However, no scheduler invokes `ejecutar_evaluacion_temporal` automatically.

Constraints from `docs/backend-standards.md`:
- `dominio/` must remain pure (no FastAPI, `sqlite3`, `httpx`, or wall-clock imports).
- SQLite uses `BEGIN IMMEDIATE` write transactions with `busy_timeout=5000` and WAL mode.
- Tests must be deterministic without real-time `sleep` waits.

## Goals / Non-Goals

**Goals:**
- Run `ejecutar_evaluacion_temporal` periodically in the background during the FastAPI service lifecycle.
- Isolate errors per tick so transient failures are logged as structured JSON and do not terminate the loop.
- Provide a clean, synchronous single-tick application function (`ejecutar_ciclo_temporal`) usable by the async `lifespan` loop (via `asyncio.to_thread`), by `python -m urgencia evaluar`, and directly by tests.

**Non-Goals:**
- Adding new SQLite tables or migrations (existing `alerta.clave_dedup` and `episodio.escalada` already enforce idempotency).
- Adding a new HTTP endpoint to `docs/api-spec.yml`.
- Multi-process distributed locking (the service is a single-process modular monolith).

## Decisions

1. **FastAPI `lifespan` async task + `asyncio.to_thread` over a daemon `threading.Thread`:**
   - *Rationale:* FastAPI's `lifespan` context manager integrates cleanly with Uvicorn startup/shutdown and `TestClient(app)` context entry/exit. Offloading the synchronous `RepositorioSQLite` call to `asyncio.to_thread` prevents blocking the ASGI event loop during `BEGIN IMMEDIATE` transactions.
   - *Alternative considered:* Raw `threading.Thread` with `threading.Event`—harder to integrate cleanly with `asyncio` lifecycle and ASGI test harnesses.

2. **Dedicated single-cycle runner `ejecutar_ciclo_temporal(config, reloj)` in `src/urgencia/aplicacion/planificador_temporal.py`:**
   - *Rationale:* Decouples single-cycle execution and error handling from the `asyncio` loop, enabling deterministic unit/integration testing without sleeping and reuse by the `evaluar` CLI subcommand.
   - *Alternative considered:* Putting `try/except` and repository wiring directly inside `app.py`—would violate SRP and couple application orchestration to FastAPI.

3. **Explicit configuration flags in `UrgenciaConfig` (`EVALUACION_INTERVALO_SEG`, `EVALUACION_AUTONOMA_HABILITADA`):**
   - *Rationale:* Allows tuning the polling interval in `.env` (default `10.0` s) and disabling background scheduling in isolated HTTP tests when testing read-only `GET` behavior.

## Risks / Trade-offs

- **[SQLite write contention under concurrent `POST /eventos` and periodic tick]** → Mitigation: Transactions are short (`BEGIN IMMEDIATE` + `busy_timeout=5000`); if a lock timeout still occurs, `ejecutar_ciclo_temporal` logs the error and retries on the next tick.
- **[Test flakiness if background loop runs concurrently with `TestClient`]** → Mitigation: Default `EVALUACION_AUTONOMA_HABILITADA=True` works cleanly with `lifespan`, and tests that verify `GET` read-only invariants or deterministic step-by-step ticks can set `EVALUACION_AUTONOMA_HABILITADA=False` and call `ejecutar_ciclo_temporal` directly.
