# Tasks

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create feature branch `feature/hu-04-c3-saturation-alerts-backend` from the current main branch and verify creation
- [x] 0.2 Verify current branch status (`git status`) before making any code or test edits

## 1. Domain & Application Saturation Tests (TDD)

- [x] 1.1 Add unit tests in `tests/unitarios/test_reglas_y_evaluacion.py` covering `C3 -> C2` escalation exit, `inicio_atencion`/`alta` removal from `EN_COLA`, `C4 -> C3` escalation entry pushing count from `4` to `5` without new events, and custom threshold/window values; run `pytest tests/unitarios/test_reglas_y_evaluacion.py` to verify
- [x] 1.2 Add application unit tests in `tests/unitarios/test_evaluacion_temporal_app.py` verifying `RelojFijo` operational time advance across `59`-minute suppression and `60`-minute re-emission without incoming events, plus `UrgenciaConfig` (`SATURACION_UMBRAL_C3`, `SATURACION_VENTANA_MIN`) propagation into `ejecutar_evaluacion_temporal`; run `pytest tests/unitarios/test_evaluacion_temporal_app.py` to verify

## 2. Configuration Wiring & SQLite / API Integration Tests

- [x] 2.1 Verify `UrgenciaConfig.SATURACION_UMBRAL_C3` and `UrgenciaConfig.SATURACION_VENTANA_MIN` wiring (add a thin convenience parameter or helper in `src/urgencia/aplicacion/evaluacion_temporal.py` if needed while keeping `dominio/` pure) and confirm `pytest tests/unitarios/` passes
- [x] 2.2 Add SQLite integration tests in `tests/integracion/test_evaluacion_temporal_sqlite.py` verifying `saturacion` persistence (`tipo='saturacion'`, `paciente_id IS NULL`, `episodio IS NULL`, `datos_json`), `clave_dedup` uniqueness, and restart-safe cooldown suppression across `RepositorioSQLite` instances; run `pytest tests/integracion/test_evaluacion_temporal_sqlite.py` to verify
- [x] 2.3 Add API integration test in `tests/integracion/test_api_alertas.py` verifying `GET /alertas?tipo=saturacion` returns persisted saturation alerts with `cantidad_c3` and `umbral` and performs zero database writes; run `pytest tests/integracion/test_api_alertas.py` to verify

## 3. Review and Update Existing Unit Tests (MANDATORY)

- [x] 3.1 Review existing tests in `tests/unitarios/test_reglas_y_evaluacion.py` and `tests/unitarios/test_evaluacion_temporal_app.py` for any stale assertions, DRY opportunities, or missing boundary cases and update as needed

## 4. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 4.1 Capture pre-test SQLite baseline for impacted tables (`alerta`, `cambio_estado`, `paciente`, `sistema`) if a persistent DB file exists
- [x] 4.2 Run targeted pytest suites (`pytest tests/unitarios/test_reglas_y_evaluacion.py tests/unitarios/test_evaluacion_temporal_app.py tests/integracion/test_evaluacion_temporal_sqlite.py tests/integracion/test_api_alertas.py`)
- [x] 4.3 Run full `pytest` suite and `ruff check .` and confirm zero failures or lint errors
- [x] 4.4 Verify post-test SQLite state and restore clean state if needed
- [x] 4.5 Create verification report at `openspec/changes/hu-04-c3-saturation-alerts/specs/hu-04-c3-saturation-alerts/reports/YYYY-MM-DD-step-4-unit-test-and-db-verification.md` (using the exact date of execution)
- [x] 4.6 Mark step complete only after all tests pass and the verification report exists

## 5. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 5.1 Start `urgencia` (`uvicorn`) against a temporary test SQLite database, ingest 5 `C3` arrivals + triages, and execute `ejecutar_evaluacion_temporal` (or verify via test DB setup)
- [x] 5.2 Execute `curl` requests against `GET /alertas?tipo=saturacion` and `GET /cola`, verifying HTTP `200`, `datos.cantidad_c3 >= 5`, `datos.umbral == 5`, and read-only behavior (no new rows on repeated `GET`)
- [x] 5.3 Record executed `curl` commands and responses in the verification notes and remove the temporary test SQLite database

## 6. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Run `pytest tests/extremo_a_extremo/` to verify end-to-end acceptance scenarios without regressions
- [x] 6.2 Document E2E test outcomes in the verification report

## 7. Update Technical Documentation (MANDATORY)

- [x] 7.1 Review `docs/backend-standards.md`, `docs/data-model.md`, and `docs/api-spec.yml` to confirm `saturacion` alert rules, `UrgenciaConfig` fields, and `GET /alertas?tipo=saturacion` contract remain accurate and update if any discrepancy is found

## Workflow follow-up

- Run `/adversarial-review` before archiving the OpenSpec change.
- Run `/openspec-archive-change` once all tasks and review findings are resolved, then `/commit` on the feature branch.
