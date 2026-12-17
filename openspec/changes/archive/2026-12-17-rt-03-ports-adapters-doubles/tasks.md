# Tasks

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create and switch to feature branch `feature/rt-03-ports-adapters-doubles-backend` from `main`, and verify with `git branch --show-current`.
- [x] 0.2 Verify baseline test suite and linter pass (`pytest` and `ruff check .`).

## 1. Pure Domain Ports & Boundary Isolation (TDD)

- [x] 1.1 Write failing unit tests in `tests/unitarios/test_puertos_y_dobles.py` verifying that `urgencia.dominio` has zero imports of `fastapi`, `sqlite3`, `httpx`, or `datetime.now()`, and asserting protocol conformance for `Repositorio`, `ConectorCamas`, and `Reloj`.
- [x] 1.2 Implement `src/urgencia/dominio/puertos.py` defining `EstadoIntentoCamas`, `ResultadoAsignacionCamas`, `AsignacionExterna`, `Repositorio`, `ConectorCamas`, and `Reloj` protocols with full type annotations and English docstrings, then verify targeted tests pass.

## 2. Bed System HTTP Adapter & Failure-Mode Doubles (TDD)

- [x] 2.1 Write failing connector tests in `tests/conector/test_conector_camas.py` using `httpx.MockTransport` covering `POST /asignar` success, latency measurement (`latencia_ms`), timeout (`CAMAS_TIMEOUT_SEG`), connection error, HTTP `503`/`5xx`/`4xx`, invalid JSON/missing `box` (`respuesta_invalida`), `GET /estado`, and late post-timeout idempotency by `clave`.
- [x] 2.2 Implement `src/urgencia/infraestructura/camas/conector_http.py` (`ConectorCamasHTTP`) with synchronous `httpx.Client`, injectable `httpx.BaseTransport`, per-attempt timeout, and structured outcome classification; verify `pytest tests/conector/test_conector_camas.py` passes.

## 3. Clock, SQLite Repository Adapter & In-Memory Doubles (TDD)

- [x] 3.1 Write failing tests in `tests/unitarios/test_puertos_y_dobles.py` and `tests/integracion/test_repositorio_sqlite.py` exercising `RelojFijo`, `RepositorioEnMemoria` (including atomic rollback), `ConectorCamasFalso`, and `RepositorioSQLite` over `bd.py`, plus a sample use case running solely with substitute adapters.
- [x] 3.2 Implement `src/urgencia/infraestructura/reloj.py` (`RelojSistema`), `src/urgencia/infraestructura/persistencia/repositorio.py` (`RepositorioSQLite`), and reusable test doubles in `tests/dobles.py` (or `tests/conftest.py`); verify unit and integration tests pass.

## 4. Review and Update Existing Unit Tests (MANDATORY)

- [x] 4.1 Review existing tests in `tests/unitarios/` and `tests/integracion/` for compatibility with new port/adapter modules and ensure >= 90% coverage on new code (`pytest --cov=src/urgencia`).

## 5. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 5.1 Capture pre-test SQLite baseline (`PRAGMA user_version`, table list/counts on test DB if present).
- [x] 5.2 Run targeted test suites (`pytest tests/unitarios/ tests/conector/ tests/integracion/test_repositorio_sqlite.py`).
- [x] 5.3 Run full `pytest` suite and `ruff check .`, recording total tests, failures, runtime, and coverage.
- [x] 5.4 Verify post-test SQLite state and clean up any temporary DB artifacts.
- [x] 5.5 Create verification report `openspec/changes/rt-03-ports-adapters-doubles/specs/ports-and-adapters/reports/YYYY-MM-DD-step-5-unit-test-and-db-verification.md` using the mandatory template in `docs/openspec-tasks-mandatory-steps.md`.
- [x] 5.6 Mark Step 5 complete only after all tests pass, `ruff check .` is clean, and the report file exists.

## 6. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Start `urgencia` (`uvicorn urgencia.api.app:create_app --factory --port 8000`) against a temporary SQLite DB and verify `GET /salud` with `curl` (confirming `RT-03` introduces no regressions or new API endpoints).
- [x] 6.2 Document executed `curl` command and response, then stop the temporary server and remove the temporary SQLite DB.

## 7. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 7.1 Run `pytest tests/extremo_a_extremo/` (backend/simulator E2E suite; Playwright MCP is N/A as GUI is out of scope) and record outcomes.

## 8. Update Technical Documentation (MANDATORY)

- [x] 8.1 Review and update `docs/backend-standards.md` and `docs/development_guide.md` if any port/adapter module paths or test commands changed, ensuring full alignment with implemented files.
