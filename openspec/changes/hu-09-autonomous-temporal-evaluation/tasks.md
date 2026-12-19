# Tasks

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create feature branch `feature/hu-09-autonomous-temporal-evaluation-backend` from main branch and verify `git branch --show-current` outputs `feature/hu-09-autonomous-temporal-evaluation-backend`.

## 1. Configuration & Single-Cycle Temporal Runner (TDD)

- [x] 1.1 Add failing unit tests in `tests/unitarios/test_planificador_temporal.py` for `UrgenciaConfig` (`EVALUACION_INTERVALO_SEG`, `EVALUACION_AUTONOMA_HABILITADA`), `ejecutar_ciclo_temporal` success, and recoverable error isolation across consecutive ticks; verify `pytest tests/unitarios/test_planificador_temporal.py` fails before implementation.
- [x] 1.2 Add `EVALUACION_INTERVALO_SEG: float = Field(default=10.0, gt=0)` and `EVALUACION_AUTONOMA_HABILITADA: bool = True` to `UrgenciaConfig` in `src/urgencia/config.py` and document them in `.env.example`; verify config tests pass.
- [x] 1.3 Implement `ejecutar_ciclo_temporal` in `src/urgencia/aplicacion/planificador_temporal.py` with structured JSON error logging and `TiemposObjetivo` construction; verify `pytest tests/unitarios/test_planificador_temporal.py` passes.

## 2. FastAPI Lifespan Scheduler & CLI Subcommand (TDD)

- [x] 2.1 Add failing unit tests in `tests/unitarios/test_cli.py` for `python -m urgencia evaluar` and failing integration tests in `tests/integracion/test_evaluacion_autonoma.py` for periodic `lifespan` execution, absence of incoming events, read-only `GET /cola` and `GET /alertas` when disabled, restart re-evaluation, and idempotency; verify new tests fail before implementation.
- [x] 2.2 Wire FastAPI `lifespan` background loop in `src/urgencia/api/app.py` (using `asyncio.to_thread` and clean `CancelledError` shutdown) and add `evaluar` subcommand in `src/urgencia/cli.py`; verify `pytest tests/unitarios/test_cli.py tests/integracion/test_evaluacion_autonoma.py` passes.
- [x] 2.3 Return exit code `1` from `python -m urgencia evaluar` when `ejecutar_ciclo_temporal` returns `None`, cover `lifespan` restart re-evaluation in `tests/integracion/test_evaluacion_autonoma.py`, and format `src/urgencia/api/app.py` with `ruff format`.

## 3. Review and Update Existing Unit Tests (MANDATORY)

- [x] 3.1 Review `tests/unitarios/test_evaluacion_temporal_app.py`, `tests/integracion/test_smoke_arranque.py`, and `tests/integracion/test_evaluacion_temporal_sqlite.py` to confirm compatibility with `lifespan` and updated `UrgenciaConfig`; verify targeted tests pass.

## 4. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 4.1 Capture pre-test SQLite baseline for impacted tables (`episodio`, `alerta`, `cambio_estado`, `PRAGMA user_version`) if a persistent DB file exists.
- [x] 4.2 Run targeted pytest suites (`pytest tests/unitarios/test_planificador_temporal.py tests/unitarios/test_cli.py tests/integracion/test_evaluacion_autonoma.py`) and verify all pass.
- [x] 4.3 Run full `pytest` suite and `ruff check .` and verify zero failures and zero lint errors.
- [x] 4.4 Verify post-test SQLite database state matches baseline and restore if needed.
- [x] 4.5 Create verification report `openspec/changes/hu-09-autonomous-temporal-evaluation/specs/hu-09-autonomous-temporal-evaluation/reports/YYYY-MM-DD-step-4-unit-test-and-db-verification.md` with executed commands, results, and DB comparison.

## 5. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 5.1 Start `urgencia` (`uvicorn`) against a temporary test SQLite DB with `EVALUACION_INTERVALO_SEG=1` and verify `GET /salud` returns `200`.
- [x] 5.2 Execute `curl` requests to `POST /eventos` (arrival + triage) and verify autonomous evaluation persists `tiempo_excedido`/`escalamiento` observable via `GET /alertas` and `GET /cola` without sending further events, and verify `GET` requests remain read-only.
- [x] 5.3 Record executed `curl` commands and responses in the verification report and clean up the temporary test SQLite database.

## 6. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Run `pytest tests/extremo_a_extremo/` and `python scripts/verificar_ejemplos.py` and verify all E2E and acceptance checks pass.

## 7. Update Technical Documentation (MANDATORY)

- [x] 7.1 Update `docs/development_guide.md` with `python -m urgencia evaluar`, `EVALUACION_INTERVALO_SEG`, and `EVALUACION_AUTONOMA_HABILITADA`, and verify `docs/api-spec.yml` and `docs/backend-standards.md` remain in sync.
