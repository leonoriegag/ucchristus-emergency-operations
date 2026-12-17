# Tasks

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create feature branch `feature/rt-06-clock-abstraction-temporal-evaluation-backend` from current main branch (`git checkout -b feature/rt-06-clock-abstraction-temporal-evaluation-backend`)
- [x] 0.2 Verify branch creation and current branch status (`git branch --show-current`)

## 1. Domain Port, Clock Doubles, and In-Memory Repository (TDD)

- [x] 1.1 Write failing unit tests in `tests/unitarios/test_puertos_y_dobles.py` verifying `RelojFijo` rejects timezone-aware datetimes, `RepositorioEnMemoria` supports `listar_episodios_en_cola`, `listar_claves_alerta_excedido`, `obtener_ultima_saturacion_en`, and `registrar_evaluacion_temporal` with rollback, and `actualizar_reloj_dominio` is monotonic; run `pytest tests/unitarios/test_puertos_y_dobles.py` to confirm failure
- [x] 1.2 Extend `Repositorio` protocol in `src/urgencia/dominio/puertos.py` with temporal evaluation read/write methods and update `RelojSistema` / `RelojFijo` / `RepositorioEnMemoria` in `src/urgencia/infraestructura/reloj.py` and `tests/dobles.py`; verify `pytest tests/unitarios/test_puertos_y_dobles.py` passes

## 2. Application Use Case: `ejecutar_evaluacion_temporal` (TDD)

- [x] 2.1 Write failing unit tests in `tests/unitarios/test_evaluacion_temporal_app.py` covering: advancing `RelojFijo` without incoming events triggers `tiempo_excedido`, `escalamiento`, and `saturacion`; repeated runs at same/later `RelojFijo` time are idempotent; `reloj_de_dominio` stays independent of `ahora_operativo`; run `pytest tests/unitarios/test_evaluacion_temporal_app.py` to confirm failure
- [x] 2.2 Implement `ejecutar_evaluacion_temporal` and `ResultadoEvaluacionOperativa` in `src/urgencia/aplicacion/evaluacion_temporal.py` using injected `Reloj` and `Repositorio`; verify `pytest tests/unitarios/test_evaluacion_temporal_app.py` passes

## 3. SQLite Repository & FastAPI Clock Injection (TDD)

- [x] 3.1 Write failing integration tests in `tests/integracion/test_repositorio_sqlite.py` and `tests/integracion/test_smoke_arranque.py` verifying `RepositorioSQLite` persists `escalamiento` + `alerta` atomically, enforces `clave_dedup` idempotency and monotonic `reloj_de_dominio`, and `create_app(config=..., reloj=RelojFijo(...))` injects `app.state.reloj`; run `pytest tests/integracion/` to confirm failure
- [x] 3.2 Implement the new `Repositorio` methods in `src/urgencia/infraestructura/persistencia/repositorio.py` and add optional `reloj: Reloj | None = None` injection in `src/urgencia/api/app.py`; verify `pytest tests/integracion/` passes

## 4. Review and Update Existing Unit Tests (MANDATORY)

- [x] 4.1 Review all existing tests in `tests/unitarios/` and `tests/integracion/` for compatibility with the extended `Repositorio` protocol and `create_app` signature; verify `pytest tests/unitarios tests/integracion` passes

## 5. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 5.1 Capture pre-test SQLite baseline (`PRAGMA user_version`, row counts of `sistema`, `paciente`, `cambio_estado`, `alerta`) on a temporary verification DB
- [x] 5.2 Run targeted unit and integration tests (`pytest tests/unitarios/test_evaluacion_temporal_app.py tests/integracion/test_repositorio_sqlite.py`)
- [x] 5.3 Run full `pytest` suite and `ruff check .` and record counts, runtime, and lint status
- [x] 5.4 Verify post-test SQLite state and clean/restore any temporary DB artifacts
- [x] 5.5 Create verification report `openspec/changes/rt-06-clock-abstraction-temporal-evaluation/specs/rt-06-clock-abstraction-temporal-evaluation/reports/2026-12-17-step-5-unit-test-and-db-verification.md`
- [x] 5.6 Mark Step 5 complete only after all tests pass, `ruff check .` is clean, and the report exists

## 6. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Start `urgencia` (`uvicorn urgencia.api.app:create_app --factory --port 8000`) against a temporary SQLite DB
- [x] 6.2 Test `GET /salud` (and any registered endpoints) with `curl`, verifying HTTP `200` and JSON payload
- [x] 6.3 Document executed `curl` commands and responses in the verification notes and stop the server
- [x] 6.4 Remove/restore the temporary SQLite database file

## 7. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 7.1 Run `pytest tests/extremo_a_extremo/` (Playwright MCP is not applicable because GUI is out of scope)
- [x] 7.2 Document E2E test outcomes

## 8. Update Technical Documentation (MANDATORY)

- [x] 8.1 Update `docs/backend-standards.md` to mark Alignment Point #1 as resolved and add the Time-Source Matrix (event time vs. `ahora_operativo`)
- [x] 8.2 Verify `docs/data-model.md` and `docs/api-spec.yml` remain consistent with implemented behavior (update if any discrepancy is found)
