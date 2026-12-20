# Tasks

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create feature branch `feature/hu-02-prioritized-queue-backend` from main branch (`git checkout -b feature/hu-02-prioritized-queue-backend`) and verify clean working tree
- [x] 0.2 Verify branch creation and current branch status (`git branch --show-current`)

## 1. Application Use Case (`consultar_cola`) — TDD

- [x] 1.1 Write failing unit tests in `tests/unitarios/test_consultar_cola.py` covering empty queue, `EN_COLA` filtering (excluding `REGISTRADO`/`EN_ATENCION`/`CERRADO`, keeping `PENDIENTE_DE_BOX`/`BOX_ASIGNADO`), CA1/CA2 ordering at `2026-12-16T11:05`, `paciente_id` tie-breaking, SLA `>` boundary (`excedido`/`exceso_min`), default `max(reloj.ahora(), reloj_de_dominio)`, `ErrorReferenciaPasada`, `ErrorReferenciaInvalida`, and zero-mutation read-only behavior; verify tests fail before implementation (`pytest tests/unitarios/test_consultar_cola.py`)
- [x] 1.2 Implement `src/urgencia/aplicacion/consultar_cola.py` (`ErrorReferenciaInvalida`, `ErrorReferenciaPasada`, `ItemColaDetalle`, `ResultadoCola`, `consultar_cola`, and `tiempos_objetivo_desde_config`) and verify `pytest tests/unitarios/test_consultar_cola.py` passes

## 2. API Schemas & `GET /cola` Endpoint — TDD

- [x] 2.1 Write failing integration tests in `tests/integracion/test_api_cola.py` using `TestClient` and temporary SQLite DB verifying HTTP `200` `ColaResponse` / `ColaItem` schema, CA1/CA2 via `POST /eventos` + `GET /cola?referencia=2026-12-16T11:05`, omitted `referencia` default, HTTP `422` `referencia_pasada` and malformed `referencia` `ErrorResponse`, and repeated `GET /cola` calls leaving `alerta`, `cambio_estado`, `paciente`, and `sistema` unchanged; verify tests fail before implementation (`pytest tests/integracion/test_api_cola.py`)
- [x] 2.2 Add `ColaItem` and `ColaResponse` Pydantic v2 models in `src/urgencia/api/esquemas.py` aligned with `docs/api-spec.yml`
- [x] 2.3 Implement `GET /cola` route in `src/urgencia/api/rutas/cola.py` and register `cola_router` in `src/urgencia/api/app.py`; verify `pytest tests/integracion/test_api_cola.py` passes

## 3. Review and Update Existing Unit Tests (MANDATORY)

- [x] 3.1 Review existing tests in `tests/unitarios/` and `tests/integracion/` for any queue/schema assertions affected by `GET /cola` and confirm no regressions

## 4. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 4.1 Capture pre-test SQLite baseline (`PRAGMA user_version`, table row counts for `paciente`, `alerta`, `cambio_estado`, `sistema`) on a temporary verification DB
- [x] 4.2 Run targeted pytest suite (`pytest tests/unitarios/test_consultar_cola.py tests/integracion/test_api_cola.py`) and verify all cases pass
- [x] 4.3 Run full pytest suite (`pytest`) and linter (`ruff check .`) and confirm zero failures or lint errors
- [x] 4.4 Verify post-test SQLite state shows no unintended mutations and clean up temporary DB files
- [x] 4.5 Create verification report `openspec/changes/hu-02-prioritized-queue/specs/hu-02-prioritized-queue/reports/2026-12-18-step-4-unit-test-and-db-verification.md` with executed commands, test results, and DB pre/post comparison
- [x] 4.6 Mark Step 4 complete only after all tests pass and the verification report exists

## 5. Manual Endpoint Testing with `curl` (MANDATORY - AGENT MUST EXECUTE)

- [x] 5.1 Start `urgencia` (`uvicorn` on port `8000`) against a temporary SQLite database
- [x] 5.2 Execute `curl` requests to ingest CA1/CA2 events via `POST /eventos` and query `GET /cola?referencia=2026-12-16T11:05`, `GET /cola` (omitted `referencia`), `GET /cola?referencia=2026-12-16T06:00` (`422` `referencia_pasada`), and `GET /cola?referencia=bad` (`422`), verifying HTTP status codes and JSON payloads against `docs/api-spec.yml`
- [x] 5.3 Record executed `curl` commands and observed responses in the Step 4/5 report and stop/clean up the temporary server and SQLite database

## 6. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Run `pytest tests/extremo_a_extremo/` (if present) or verify CA1/CA2 end-to-end flow via `pytest` and document outcomes

## 7. Update Technical Documentation (MANDATORY)

- [x] 7.1 Verify `docs/api-spec.yml`, `docs/data-model.md`, `docs/backend-standards.md`, and `docs/development_guide.md` are synchronized with the implemented `GET /cola` endpoint and update if any discrepancy is found

## Workflow follow-up

- Run adversarial review (`adversarial-review` / `code-auditing` skill) after all tasks pass.
- Archive the change with `/openspec-archive-change` and commit via `/commit`.
