# Tasks

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create feature branch `feature/hu-03-sla-escalation-alerts-backend` from current base branch and verify with `git branch --show-current`.

## 1. Domain & Temporal Evaluation Boundary Verification (TDD)

- [x] 1.1 Write failing unit tests in `tests/unitarios/test_reglas_y_evaluacion.py` for strict-inequality boundaries (`espera == objetivo_min` vs `objetivo_min + 1`, `espera == 2 * objetivo_min` vs `2 * objetivo_min + 1`), `C1`/`C2` non-escalation, and single-step escalation (`C5 -> C4` does not re-escalate to `C3`), and verify they fail or pass as expected under `pytest tests/unitarios/test_reglas_y_evaluacion.py`.
- [x] 1.2 Fix any boundary or single-escalation edge cases found in `src/urgencia/dominio/reglas.py` and `src/urgencia/dominio/evaluacion.py` without introducing any I/O or wall-clock imports, and verify `pytest tests/unitarios/test_reglas_y_evaluacion.py` passes.

## 2. Persistence & Application Layer (TDD)

- [x] 2.1 Add failing unit/integration tests in `tests/integracion/test_evaluacion_temporal_sqlite.py` (or existing temporal/repo test) verifying restart-safe idempotency (`ejecutar_evaluacion_temporal` run before and after closing/reopening SQLite connection with `RelojFijo` produces zero duplicate `tiempo_excedido` alerts and zero duplicate `escalamiento` transitions, and leaves `sistema.reloj_de_dominio` unchanged).
- [x] 2.2 Verify and harden `registrar_evaluacion_temporal` in `src/urgencia/infraestructura/persistencia/repositorio.py` (ensuring `escalada_a IS NULL` guard and `clave_dedup` conflict safety) and add structured JSON logging in `src/urgencia/aplicacion/evaluacion_temporal.py`; verify `pytest tests/integracion/` and `pytest tests/unitarios/test_evaluacion_temporal_app.py` pass.
- [x] 2.3 Define `AlertaPersistida` (or read model with `id`) in `src/urgencia/dominio/modelos.py`, add `listar_alertas(tipo, paciente_id, desde, hasta, limit)` to `Repositorio` in `src/urgencia/dominio/puertos.py`, implement it in `src/urgencia/infraestructura/persistencia/repositorio.py` (and `tests/dobles.py`), and create `src/urgencia/aplicacion/consultar_alertas.py`; verify with unit tests in `tests/unitarios/test_consultar_alertas.py`.

## 3. Read-Only `GET /alertas` API Endpoint (TDD)

- [x] 3.1 Write failing API integration tests in `tests/integracion/test_api_alertas.py` covering `GET /alertas` (empty, all alerts, filtering by `tipo`, `paciente_id`, `desde`, `hasta`, `limit`, HTTP `422` on invalid `limit` or timestamp, and zero DB mutations).
- [x] 3.2 Add `AlertaItemResponse` and `AlertasResponse` in `src/urgencia/api/esquemas.py`, implement `GET /alertas` in `src/urgencia/api/rutas/alertas.py`, and register `alertas_router` in `src/urgencia/api/app.py`; verify `pytest tests/integracion/test_api_alertas.py` passes.
- [x] 3.3 Extract shared `src/urgencia/api/errores.py` error-envelope helper for `cola.py` and `alertas.py`, add `limit=501` assertion in `tests/integracion/test_api_alertas.py`, and verify `pytest` and `ruff check .` pass.

## 4. CA2 Acceptance Verification

- [x] 4.1 Add E2E acceptance test for CA2 (`PAC-104` escalation and `tiempo_excedido` alert using `05_urgencia/ejemplos_aceptacion.json` and `RelojFijo`) in `tests/extremo_a_extremo/test_ca1_ca2.py` (or `test_ca2_escalamiento.py`) and verify `pytest tests/extremo_a_extremo/` passes.

## 5. Review and Update Existing Unit Tests (MANDATORY)

- [x] 5.1 Review existing tests in `tests/unitarios/` and `tests/dobles.py` for any `Repositorio` protocol changes (`listar_alertas`) and ensure all unit tests pass without skipped or relaxed assertions.

## 6. Run Unit Tests and Verify Database State (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Capture pre-test SQLite baseline for impacted tables (`paciente`, `alerta`, `cambio_estado`, `sistema`) if testing against a persistent DB file.
- [x] 6.2 Run targeted `pytest` suites (`tests/unitarios/test_reglas_y_evaluacion.py`, `tests/unitarios/test_evaluacion_temporal_app.py`, `tests/unitarios/test_consultar_alertas.py`, `tests/integracion/test_api_alertas.py`) and confirm 0 failures.
- [x] 6.3 Run full `pytest` suite and `ruff check .` (`ruff format --check .`) and record counts and runtime.
- [x] 6.4 Verify post-test SQLite state and clean up any temporary test artifacts.
- [x] 6.5 Create verification report `openspec/changes/hu-03-sla-escalation-alerts/specs/hu-03-sla-escalation-alerts/reports/YYYY-MM-DD-step-6-unit-test-and-db-verification.md` and mark complete only after tests pass and report exists.

## 7. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 7.1 Start `urgencia` (`uvicorn`) against a temporary test SQLite database.
- [x] 7.2 Execute `curl` commands against `POST /eventos`, `GET /cola`, and `GET /alertas` (including `tipo`, `paciente_id`, `desde`, `hasta`, `limit`, and `422` invalid filter cases) and verify responses match `docs/api-spec.yml`.
- [x] 7.3 Document executed `curl` commands and responses in the verification report and remove the temporary test SQLite database.

## 8. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 8.1 Run `pytest tests/extremo_a_extremo/` (Playwright MCP not applicable since GUI is out of scope) and confirm all E2E tests including CA2 pass.
- [x] 8.2 Document E2E test outcomes.

## 9. Update Technical Documentation (MANDATORY)

- [x] 9.1 Verify and update `docs/api-spec.yml`, `docs/data-model.md`, and `docs/backend-standards.md` if any contract, schema, or `datos_json` detail changed during implementation.

## Workflow follow-up

- Run `openspec validate hu-03-sla-escalation-alerts` and archive the change via `/openspec-archive-change` once all mandatory tasks and verification reports are complete.
