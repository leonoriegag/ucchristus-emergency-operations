# Tasks: RT-02 — SQLite Persistence and Versioned Migrations

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create and checkout feature branch `feature/rt-02-sqlite-persistence-backend` from current branch
- [x] 0.2 Verify branch creation and clean working tree status

## 1. Persistence & Migration Tests (TDD)

- [x] 1.1 Create `tests/integracion/test_persistencia_migraciones.py` with failing tests for:
  - Creating SQLite database and parent directory from scratch via migrations
  - Enabling `PRAGMA journal_mode=wal`, `PRAGMA foreign_keys=1`, and `PRAGMA busy_timeout=5000`
  - Idempotent re-execution when `PRAGMA user_version` is already up to date
  - Fast-fail error on corrupt/non-SQLite database file
  - Enforcing partial unique index on `evento_recibido(event_id) WHERE resultado != 'duplicado'`, allowing `resultado = 'duplicado'`
  - Allowing `evento_recibido` inserts with unknown or `NULL` `paciente_id`
  - Enforcing foreign keys on `cambio_estado` / `asignacion_box` and unique constraints on `alerta.clave_dedup` and `asignacion_box(paciente_id, episodio)`
  - Verifying `BEGIN IMMEDIATE` transaction commit on success and full rollback on exception
  - Verifying `GET /salud` returns `version_esquema >= 1` matching `PRAGMA user_version`

## 2. Schema & Migration Runner Implementation

- [x] 2.1 Create `src/urgencia/infraestructura/persistencia/migraciones/001_inicial.sql` with all 7 tables (`paciente`, `evento_recibido`, `cambio_estado`, `alerta`, `asignacion_box`, `intento_asignacion`, `sistema`), indexes, partial unique index, unique constraints, foreign keys, and initial `sistema` (`id = 1`) row
- [x] 2.2 Implement `src/urgencia/infraestructura/persistencia/bd.py` with connection factory (`WAL`, `foreign_keys=ON`, `busy_timeout=5000`), `transaccion_escritura` (`BEGIN IMMEDIATE` / `COMMIT` / `ROLLBACK`), `aplicar_migraciones`, and `obtener_version_esquema`
- [x] 2.3 Export persistence helpers cleanly in `src/urgencia/infraestructura/persistencia/__init__.py`

## 3. Application Startup & Health Endpoint Wiring

- [x] 3.1 Update `src/urgencia/api/app.py` (`create_app`) to apply pending SQLite migrations on startup using `config.URGENCIA_BD`
- [x] 3.2 Update `src/urgencia/api/rutas/salud.py` to read live `version_esquema` from SQLite via `obtener_version_esquema`

## 4. Review and Update Existing Unit & Integration Tests (MANDATORY)

- [x] 4.1 Update `tests/integracion/test_smoke_arranque.py` (`test_should_return_ok_when_calling_salud_endpoint`) to use a `tmp_path` SQLite DB and assert `version_esquema == 1`
- [x] 4.2 Review `tests/unitarios/test_cli.py` and verify no regressions from `create_app()` migration initialization

## 5. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 5.1 Capture pre-test SQLite baseline (confirm no unintended persistent `data/urgencia.db` mutations)
- [x] 5.2 Run targeted integration tests: `.venv\Scripts\python.exe -m pytest tests/integracion/test_persistencia_migraciones.py tests/integracion/test_smoke_arranque.py`
- [x] 5.3 Run full `pytest --cov=src --cov-report=term-missing`, `ruff check .`, and `ruff format --check .`
- [x] 5.4 Verify post-test SQLite state and clean up any temporary test artifacts
- [x] 5.5 Create verification report `openspec/changes/rt-02-sqlite-persistence/specs/rt-02-sqlite-persistence/reports/2026-12-17-step-5-unit-test-and-db-verification.md`
- [x] 5.6 Mark step complete only after tests pass and report exists

## 6. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Start `urgencia` (`uvicorn`) on a temporary port against a temporary SQLite DB (`URGENCIA_BD`)
- [x] 6.2 Execute `curl` (or `Invoke-RestMethod` / `curl.exe`) against `GET /salud` and verify HTTP `200` and `version_esquema == 1`
- [x] 6.3 Inspect the temporary SQLite DB (`PRAGMA user_version`, `PRAGMA journal_mode`, table list) and clean up the temporary DB and stop the server

## 7. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 7.1 Run `pytest tests/extremo_a_extremo/` (current baseline E2E suite; no GUI exists) and document outcome

## 8. Update Technical Documentation (MANDATORY)

- [x] 8.1 Update `docs/data-model.md` to document that `evento_recibido.paciente_id` is nullable and omits a strict DB-level `FOREIGN KEY` so rejected/unparseable events can be audited append-only
