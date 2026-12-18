# Tasks

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create feature branch `feature/hu-01-02-event-validation-and-rejection-backend` from main branch
- [x] 0.2 Verify branch creation and current branch status (`git branch --show-current`)

## 1. Domain Validation & Rejection Coverage (TDD)

- [x] 1.1 Write failing unit tests in `tests/unitarios/test_validacion_y_rechazos.py` covering all domain rejection codes (`payload_invalido` for invalid `categoria` / missing `box` / timezone-aware `fecha_hora`, `paciente_desconocido`, `llegada_repetida`, `tiempo_no_monotonico`, `transicion_invalida`) and `CERRADO` re-entry vs non-`llegada` rejection; verify tests fail or expose gaps before edits
- [x] 1.2 Verify/harden `src/urgencia/dominio/estados.py` (`_validar_payload`, `aplicar_evento`) so all domain validation rules and precedence pass the unit tests without importing infrastructure modules

## 2. Application & HTTP Contract Alignment (TDD)

- [x] 2.1 Write failing integration tests in `tests/integracion/test_api_validacion_rechazos.py` verifying `POST /eventos` returns `201` on accepted events, `400` (`ErrorResponse`) on malformed JSON / missing `event_id` or `paciente_id`, `422` (`EventoRechazadoResponse`) on `payload_invalido` (`tipo`, `fecha_hora`, `categoria`, `box`) and all domain rejections, `POST /eventos/lote` mixed valid/invalid/missing-id batches, and zero mutations on `paciente` / `cambio_estado` on rejection
- [x] 2.2 Update `src/urgencia/api/rutas/eventos.py` (`_map_resultado_http`) to return `201 Created` on `ResultadoRecepcion.ACEPTADO` per `docs/api-spec.yml`, and verify/harden `src/urgencia/aplicacion/procesar_evento.py` for any edge cases exposed by tests in 2.1; verify `tests/integracion/test_api_validacion_rechazos.py` passes

## 3. Review and Update Existing Unit Tests (MANDATORY)

- [x] 3.1 Review `tests/unitarios/test_estados_dominio.py`, `tests/unitarios/test_procesar_evento_auditoria.py`, and `tests/integracion/test_api_eventos_auditoria.py` for `201` status alignment and complete rejection-code assertions; update any assertions expecting `200` on `POST /eventos` acceptance

## 4. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 4.1 Capture pre-test SQLite baseline for impacted tables (`evento_recibido`, `paciente`, `cambio_estado`)
- [x] 4.2 Run targeted pytest suite (`pytest tests/unitarios/test_validacion_y_rechazos.py tests/integracion/test_api_validacion_rechazos.py tests/integracion/test_api_eventos_auditoria.py`)
- [x] 4.3 Run full `pytest` suite and `ruff check .`
- [x] 4.4 Verify post-test SQLite state and restore/clean any temporary test artifacts
- [x] 4.5 Create verification report `openspec/changes/hu-01-02-event-validation-and-rejection/specs/hu-01-02-event-validation-and-rejection/reports/2026-12-17-step-4-unit-test-and-db-verification.md` (or `specs/<change-name>/reports/YYYY-MM-DD-step-4-unit-test-and-db-verification.md`)
- [x] 4.6 Mark step complete only after tests pass, linter is clean, and report exists

## 5. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 5.1 Start `urgencia` (`uvicorn urgencia.api.app:app --port 8000`) against a temporary test SQLite DB
- [x] 5.2 Execute `curl` requests to `POST /eventos` and `POST /eventos/lote` verifying `201` (accepted), `200` (duplicate), `400` (malformed JSON, missing `event_id`/`paciente_id`), and `422` (`payload_invalido`, `paciente_desconocido`, `llegada_repetida`, `tiempo_no_monotonico`, `transicion_invalida`) plus DB non-mutation on rejections
- [x] 5.3 Document executed `curl` commands and observed responses in the verification report
- [x] 5.4 Stop the test server and remove/reset the temporary SQLite database

## 6. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Run `pytest tests/extremo_a_extremo/` (no GUI in scope)
- [x] 6.2 Document E2E test outcomes

## 7. Update Technical Documentation (MANDATORY)

- [x] 7.1 Verify and update `docs/api-spec.yml`, `docs/data-model.md`, `docs/backend-standards.md`, or `docs/development_guide.md` if any contract, rejection code, or behavior note changed
