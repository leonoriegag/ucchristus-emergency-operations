# Tasks

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create and switch to feature branch `feature/hu-01-03-received-event-audit-backend` from main branch
- [x] 0.2 Verify branch creation and clean working tree with `git status`

## 1. Domain Models, Ports & SQLite Migration (TDD)

- [x] 1.1 Write failing unit/integration tests for `002_evento_recibido_inconsistente.sql` verifying `duplicado` and `duplicado_inconsistente` append-only inserts while blocking duplicate `aceptado` rows, and verifying `RepositorioSQLite` `obtener_evento_original` and `registrar_evento_recibido`
- [x] 1.2 Add `ResultadoRecepcion`, `EventoRecibidoRegistro`, and `MotivoRechazo.ERROR_PROCESAMIENTO` to `src/urgencia/dominio/modelos.py`, and extend `Repositorio` in `src/urgencia/dominio/puertos.py` (keeping `dominio/` pure with zero infra imports)
- [x] 1.3 Create `src/urgencia/infraestructura/persistencia/migraciones/002_evento_recibido_inconsistente.sql` and implement `obtener_evento_original` and `registrar_evento_recibido` in `src/urgencia/infraestructura/persistencia/repositorio.py`; verify tests in 1.1 pass

## 2. Application Use Case & Transaction Boundaries (TDD)

- [x] 2.1 Write failing unit and integration tests covering: accepted event audit, domain-rejected event audit (no episode mutation), identical `duplicado`, conflicting `duplicado_inconsistente` (without overwriting original row), unparseable/missing-ID payload (`INVALID:<uuid4>`), mid-transaction domain exception rollback preserving `evento_recibido`, and concurrent `IntegrityError` race handling
- [x] 2.2 Implement canonical payload hashing, deduplication check, explicit transaction boundaries, and structured logging in `src/urgencia/aplicacion/procesar_evento.py` (plus `Repositorio` fake updates in tests); verify tests in 2.1 pass

## 3. API Endpoints & Raw-Body 400 Auditing (TDD)

- [x] 3.1 Write failing FastAPI `TestClient` integration tests for `POST /eventos` (200 `aceptado`, 200 `duplicado`, 400 malformed JSON persisted to `evento_recibido`, 400 missing `event_id`/`paciente_id` persisted to `evento_recibido`, 422 domain rejection & `duplicado_inconsistente`) and `POST /eventos/lote` (mixed batch independent transactions)
- [x] 3.2 Implement `src/urgencia/api/esquemas.py`, `src/urgencia/api/errores.py` (if needed), and `src/urgencia/api/rutas/eventos.py` with raw-body capture and wire router into `src/urgencia/api/app.py`; verify tests in 3.1 pass

## 4. Review and Update Existing Unit Tests (MANDATORY)

- [x] 4.1 Review existing tests under `tests/unitarios/` and `tests/integracion/` (including `sqlite-persistence` index tests if affected by migration `002`) and update any expectations for the refined partial unique index

## 5. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 5.1 Capture pre-test SQLite baseline (`PRAGMA user_version`, table counts) for any persistent test DB
- [x] 5.2 Run targeted `pytest` tests for `evento_recibido`, `procesar_evento`, and `eventos` API routes
- [x] 5.3 Run full `pytest` suite and `ruff check .`
- [x] 5.4 Verify post-test SQLite state and clean/restore temporary test database files
- [x] 5.5 Create verification report `specs/hu-01-03-received-event-audit/reports/YYYY-MM-DD-step-5-unit-test-and-db-verification.md`
- [x] 5.6 Confirm all tests pass, `ruff check .` is clean, and report file exists before marking complete

## 6. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Start `urgencia` (`uvicorn urgencia.api.app:create_app --factory --port 8000`) against a temporary SQLite database
- [x] 6.2 Execute `curl` requests against `POST /eventos` (valid `llegada`, duplicate `event_id`, inconsistent duplicate, domain rejection `paciente_desconocido`, malformed JSON `400`, missing `event_id` `400`) and `POST /eventos/lote` (mixed batch), verifying HTTP status codes, JSON responses, and `evento_recibido` SQLite rows
- [x] 6.3 Document executed `curl` commands, responses, and SQLite audit rows in the change report
- [x] 6.4 Stop server and remove/restore temporary test SQLite database

## 7. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 7.1 Run `pytest tests/extremo_a_extremo/` (Playwright MCP not applicable since GUI is out of scope)
- [x] 7.2 Document E2E test outcomes

## 8. Update Technical Documentation (MANDATORY)

- [x] 8.1 Update `docs/data-model.md` (updated `evento_recibido` partial unique index and `INVALID:<uuid4>` convention), `docs/api-spec.yml` (`POST /eventos` `400` auditing note), and `docs/backend-standards.md` (mark Alignment Point #3 resolved)
