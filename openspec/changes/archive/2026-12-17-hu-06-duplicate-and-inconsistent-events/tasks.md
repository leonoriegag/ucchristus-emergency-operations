# Tasks: HU-06 Duplicate and Inconsistent Event Detection

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create and switch to feature branch `feature/hu-06-duplicate-and-inconsistent-events-backend` from the current main branch (`git checkout -b feature/hu-06-duplicate-and-inconsistent-events-backend`)
- [x] 0.2 Verify branch creation and clean working tree status (`git branch --show-current` and `git status`)

## 1. Canonical Equivalence, Side-Effect Isolation, and Concurrency Tests (TDD)

- [x] 1.1 Add unit tests in `tests/unitarios/test_procesar_evento_auditoria.py` verifying that key-reordered equivalent JSON payloads classify as `duplicado`, inconsistent payloads classify as `duplicado_inconsistente`, and neither mutates `paciente`, `cambio_estado`, `alerta`, `asignacion_box`, or `sistema.reloj_de_dominio` (run `pytest tests/unitarios/test_procesar_evento_auditoria.py`)
- [x] 1.2 Add integration tests in `tests/integracion/test_api_eventos_auditoria.py` verifying `POST /eventos` and `POST /eventos/lote` side-effect isolation (`cambio_estado`, `alerta`, `asignacion_box`, `sistema.reloj_de_dominio` row counts unchanged) on `duplicado` (`200`) and `duplicado_inconsistente` (`422`) (run `pytest tests/integracion/test_api_eventos_auditoria.py`)
- [x] 1.3 Add a real multi-threaded SQLite concurrency integration test in `tests/integracion/test_api_eventos_auditoria.py` submitting simultaneous `POST /eventos` requests with the same `event_id` (both identical and conflicting payloads) against a shared WAL-mode SQLite file, asserting zero HTTP `500` responses, exact `uq_evento_recibido_event_id_no_dup` enforcement, and at-most-once domain side effects (run `pytest tests/integracion/test_api_eventos_auditoria.py -k concurren`)
- [x] 1.4 Implement any edge-case fixes in `src/urgencia/aplicacion/procesar_evento.py` or `src/urgencia/infraestructura/persistencia/repositorio.py` if revealed by 1.1–1.3 and verify all targeted tests pass
- [x] 1.5 Add regression test and fix in `src/urgencia/aplicacion/procesar_evento.py` so a repeated `event_id` missing `paciente_id` resolves as `duplicado` (`200`) or `duplicado_inconsistente` (`422`) via `obtener_evento_original` / `ConflictoIntegridadError` instead of HTTP `500` (run `pytest tests/integracion/test_api_eventos_auditoria.py`)

## 2. Review and Update Existing Unit Tests (MANDATORY)

- [x] 2.1 Review existing deduplication tests in `tests/unitarios/test_procesar_evento_auditoria.py`, `tests/unitarios/test_procesar_eventos_validos.py`, and `tests/integracion/test_evento_recibido_persistencia.py` for alignment with `specs/received-event-audit/spec.md` and `docs/backend-standards.md` AAA naming conventions
- [x] 2.2 Verify no duplicate or redundant test helpers were introduced and all assertions remain deterministic

## 3. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 3.1 Capture pre-test SQLite baseline (`PRAGMA user_version`, table counts for `evento_recibido`, `paciente`, `cambio_estado`, `alerta`, `asignacion_box`) on a temporary/dev DB
- [x] 3.2 Run targeted pytest suite (`pytest tests/unitarios/test_procesar_evento_auditoria.py tests/integracion/test_api_eventos_auditoria.py tests/integracion/test_evento_recibido_persistencia.py`)
- [x] 3.3 Run full pytest suite (`pytest`) and linter/formatter checks (`ruff check .` and `ruff format --check .`), recording total counts, failures, and runtime
- [x] 3.4 Verify post-test SQLite state and ensure no temporary DB artifacts remain in the workspace
- [x] 3.5 Create verification report at `openspec/changes/hu-06-duplicate-and-inconsistent-events/specs/received-event-audit/reports/2026-12-17-step-3-unit-test-and-db-verification.md`
- [x] 3.6 Mark this section complete only after all tests pass, `ruff check .` succeeds, and the report file exists

## 4. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 4.1 Start `urgencia` (`uvicorn urgencia.api.app:create_app --factory --port 8000`) against a temporary test SQLite database
- [x] 4.2 Execute `curl` requests against `POST /eventos` and `POST /eventos/lote` for: (a) initial valid event (`201`), (b) identical duplicate with reordered JSON keys (`200`, `resultado: "duplicado"`), (c) conflicting payload with same `event_id` (`422`, `motivo_codigo: "duplicado_inconsistente"`), and (d) batch containing mixed accepted, duplicate, and inconsistent duplicate events (`200`)
- [x] 4.3 Record all executed `curl` commands, HTTP status codes, JSON responses, and post-check SQLite row counts in the verification notes, then stop the server and remove the temporary SQLite database

## 5. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 5.1 Run `pytest tests/extremo_a_extremo/` (backend + simulator E2E suite; Playwright MCP is not applicable because GUI is out of scope)
- [x] 5.2 Document E2E test outcomes and confirm `CA3` passes without regressions

## 6. Update Technical Documentation (MANDATORY)

- [x] 6.1 Verify `docs/api-spec.yml`, `docs/data-model.md`, and `docs/backend-standards.md` accurately reflect `duplicado`, `duplicado_inconsistente`, `uq_evento_recibido_event_id_no_dup`, and canonical hashing, updating any discrepancies found
