# Tasks: Transactional Valid Event Processing and Episode Updates (`HU-01-01`)

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create feature branch `feature/hu-01-01-valid-event-processing-backend` from `main` (or current base branch) and verify with `git branch --show-current`
- [x] 0.2 Verify clean working tree and Python 3.12 test environment (`pytest --version`, `ruff --version`)

## 1. Domain & Application TDD (`dominio/` & `aplicacion/`)

- [x] 1.1 Add unit tests in `tests/unitarios/` verifying full episode lifecycle transitions (`llegada` -> `triage` -> `inicio_atencion` -> `alta`/`hospitalizacion`, and `EN_COLA` -> `alta`/`hospitalizacion`) and run `pytest tests/unitarios/` to confirm pass
- [x] 1.2 Add unit tests in `tests/unitarios/` verifying patient re-entry (`CERRADO` + `llegada`) increments `episodio` and resets `categoria`, `triage_en`, `triage_event_id`, `atencion_en`, `box_evento`, `cierre_en`, `tipo_cierre`, `escalada_a`, `box` to `None`, and `estado_box` to `SIN_ASIGNAR`; fix any gap in `src/urgencia/dominio/estados.py` if failing
- [x] 1.3 Add unit tests in `tests/unitarios/` verifying boundary timestamp semantics (`fecha_hora == ultimo_evento_en` accepted; `fecha_hora < global reloj_de_dominio` accepted when `>= paciente.ultimo_evento_en`; `recibido_en` uses `Reloj.ahora()` independently of `fecha_hora`) and confirm pass
- [x] 1.4 Add unit/application tests in `tests/unitarios/` verifying `_ejecutar_transaccion_evento` commits `paciente`, `cambio_estado`, `reloj_de_dominio`, and `evento_recibido` (`aceptado`) in one transaction and leaves no partial domain mutation on failure

## 2. Persistence & API Integration Tests (`infraestructura/` & `api/`)

- [x] 2.1 Add SQLite integration tests in `tests/integracion/` verifying full lifecycle persistence in `paciente`, `cambio_estado`, `sistema.reloj_de_dominio`, and `evento_recibido`, plus re-entry `ON CONFLICT(paciente_id) DO UPDATE` clearing all prior episode columns
- [x] 2.2 Add SQLite rollback integration test in `tests/integracion/` forcing a failure mid-transaction (after `guardar_episodio` / before commit) and verifying `paciente`, `cambio_estado`, and `sistema.reloj_de_dominio` remain unchanged while `error_procesamiento` is audited outside the rolled-back transaction
- [x] 2.3 Add HTTP integration tests in `tests/integracion/` for `POST /eventos` (`201 Created` `EventoAceptadoResponse` with `episodio`, `estado`, `alertas_generadas=[]`) and `POST /eventos/lote` (`200 OK` `LoteResponse`) including boundary timestamps and re-entry

## 3. Review and Update Existing Unit Tests (MANDATORY)

- [x] 3.1 Review `tests/unitarios/test_estados_dominio.py`, `tests/unitarios/test_procesar_evento_auditoria.py`, and `tests/integracion/test_repositorio_sqlite.py` for overlap or gaps with `HU-01-01` acceptance criteria and keep test helpers DRY and deterministic

## 4. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 4.1 Capture pre-test SQLite baseline for impacted tables (`paciente`, `cambio_estado`, `sistema`, `evento_recibido`) on a temporary test database
- [x] 4.2 Run targeted `pytest` suite (`pytest tests/unitarios/ tests/integracion/`) for changed modules and confirm all pass
- [x] 4.3 Run full `pytest` suite and `ruff check .` and confirm zero errors or lint violations
- [x] 4.4 Verify post-test SQLite state and clean up any temporary test database files
- [x] 4.5 Create verification report at `openspec/changes/hu-01-01-valid-event-processing/specs/hu-01-01-valid-event-processing/reports/YYYY-MM-DD-step-4-unit-test-and-db-verification.md`
- [x] 4.6 Mark Section 4 complete only after all tests pass and the report file exists

## 5. Manual Endpoint Testing with `curl` (MANDATORY - AGENT MUST EXECUTE)

- [x] 5.1 Start `urgencia` (`uvicorn urgencia.api.app:create_app --factory --port 8000`) against a temporary SQLite database
- [x] 5.2 Execute `curl` requests against `POST /eventos` and `POST /eventos/lote` covering `llegada`, `triage` (with `fecha_hora == llegada.fecha_hora`), `inicio_atencion`, `alta`, and patient re-entry (`llegada` after `CERRADO`), verifying HTTP `201`/`200` payloads against `docs/api-spec.yml`
- [x] 5.3 Document executed `curl` commands and observed responses in the verification report
- [x] 5.4 Stop the test server and remove the temporary SQLite database

## 6. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Run `pytest tests/extremo_a_extremo/` (Playwright MCP is not applicable as GUI is out of scope) and confirm all E2E tests pass
- [x] 6.2 Document E2E test outcomes in the verification report

## 7. Update Technical Documentation (MANDATORY)

- [x] 7.1 Verify and update `docs/data-model.md`, `docs/api-spec.yml`, `docs/backend-standards.md`, or `docs/development_guide.md` if any contract, schema, or behavior detail changed during implementation

## 8. Post-Review DIP & DRY Refinements

- [x] 8.1 Define `ConflictoIntegridadError` in `src/urgencia/dominio/puertos.py` and translate `sqlite3.IntegrityError` in `RepositorioSQLite`
- [x] 8.2 Remove `sqlite3` import from `src/urgencia/aplicacion/procesar_evento.py` and deduplicate `ConflictoIntegridadError` race handling
- [x] 8.3 Add unit test covering `ConflictoIntegridadError` race on `PAYLOAD_INVALIDO`, remove temporary `code-audit-report.md`, and re-verify `ruff check .` and `pytest -q`
