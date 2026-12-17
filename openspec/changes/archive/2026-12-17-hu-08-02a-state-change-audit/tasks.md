# Tasks

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create feature branch `feature/hu-08-02a-state-change-audit-backend` from `main` (or current base branch) and verify with `git branch --show-current`.
- [x] 0.2 Verify clean working tree with `git status` before starting implementation.

## 1. Domain Port & Test Double Alignment (TDD)

- [x] 1.1 Write failing unit tests in `tests/unitarios/test_puertos_y_dobles.py` verifying `Repositorio` supports atomic `guardar_episodio` (persisting `EpisodioPaciente` + optional `CambioEstadoDominio`) and `registrar_cambio_estado`, and verify tests fail before implementation.
- [x] 1.2 Update `Repositorio` protocol in `src/urgencia/dominio/puertos.py` and `RepositorioEnMemoria` in `tests/dobles.py` so `guardar_episodio` and `registrar_cambio_estado` preserve append-only ordering and verify `pytest tests/unitarios/test_puertos_y_dobles.py` passes.

## 2. SQLite Atomic Audit Persistence

- [x] 2.1 Write failing integration tests in `tests/integracion/test_repositorio_sqlite.py` covering:
  - Accepted event transitions (`llegada`, `triage`, `inicio_atencion`, `alta`/`hospitalizacion`) persisting `paciente` + `cambio_estado` (`causa_tipo="evento"`, `causa_id=event_id`) in one transaction.
  - Re-entry after `CERRADO` incrementing `episodio` and appending a new `cambio_estado` row without mutating prior rows.
  - Transactional rollback when an exception occurs after `guardar_episodio` / `registrar_cambio_estado` inside `ejecutar_en_transaccion` (zero orphan rows in `paciente` or `cambio_estado`).
  - Box state change persisting `tipo="box"`, `causa_tipo="comando"`, `causa_id=clave` atomically.
  - Temporal evaluation (`ejecutar_evaluacion_temporal`) persisting `tipo="escalamiento"`, `causa_tipo="tiempo"`.
- [x] 2.2 Refactor `RepositorioSQLite` in `src/urgencia/infraestructura/persistencia/repositorio.py` to extract `_insert_cambio_estado(conn, cambio)` and implement `guardar_episodio` and `registrar_cambio_estado` (reusing `_insert_cambio_estado` in `_write_evaluacion_temporal` as well), ensuring `paciente` is upserted before `cambio_estado` insert.
- [x] 2.3 Verify `pytest tests/integracion/test_repositorio_sqlite.py` passes with all new and existing tests green.

## 3. Review and Update Existing Unit Tests (MANDATORY)

- [x] 3.1 Review `tests/unitarios/test_estados_dominio.py` and `tests/unitarios/test_evaluacion_temporal_app.py` to ensure `CambioEstadoDominio` assertions cover `episodio`, `desde`, `hasta`, `ocurrido_en`, `registrado_en`, `causa_tipo`, and `causa_id`, and verify `pytest tests/unitarios/` passes.

## 4. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 4.1 Capture pre-test SQLite baseline (e.g., `PRAGMA user_version`, table row counts on a temporary/test DB).
- [x] 4.2 Run targeted tests (`pytest tests/unitarios/ tests/integracion/test_repositorio_sqlite.py`) and verify zero failures.
- [x] 4.3 Run full suite and linter (`pytest` and `ruff check .`) and record counts, runtime, and zero lint errors.
- [x] 4.4 Verify post-test SQLite state and clean up any temporary test artifacts.
- [x] 4.5 Create verification report at `openspec/changes/hu-08-02a-state-change-audit/specs/state-change-audit/reports/YYYY-MM-DD-step-4-unit-test-and-db-verification.md` following the template in `docs/openspec-tasks-mandatory-steps.md`.
- [x] 4.6 Mark this section complete only after all tests pass and the report file exists.

## 5. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 5.1 Start `urgencia` (`uvicorn urgencia.api.app:create_app --factory --port 8000`) against a temporary SQLite database and verify `GET /salud` responds `200 OK` via `curl` (noting that `HU-08-02A` adds no new HTTP endpoints; `GET /registro` is scoped to `HU-08-02B`).
- [x] 5.2 Document executed `curl` command(s), response(s), and temporary DB cleanup in the verification report or change notes.

## 6. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Run `pytest tests/extremo_a_extremo/` (GUI is out of scope; Playwright MCP not applicable) and verify zero failures or regressions.
- [x] 6.2 Document E2E test outcome.

## 7. Update Technical Documentation (MANDATORY)

- [x] 7.1 Review `docs/data-model.md` (`cambio_estado` section) and `docs/backend-standards.md` to ensure `causa_tipo`, `causa_id`, and `detalle_json` conventions match the implemented `RepositorioSQLite` behavior; update if any discrepancy exists.
