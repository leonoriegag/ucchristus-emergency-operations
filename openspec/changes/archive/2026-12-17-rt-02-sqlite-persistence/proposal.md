# Proposal

## Why

`RT-01` established the project skeleton and configuration, but `urgencia` still has no database schema, migration runner, or transactional SQLite layer. `RT-02` introduces the initial SQLite persistence infrastructure and versioned SQL migrations so subsequent P0 stories (`RT-03`, `HU-01-*`) can persist events, episodes, state changes, alerts, and box assignments atomically and deterministically.

## What Changes

- Add versioned SQL migration support (`PRAGMA user_version`) under `src/urgencia/infraestructura/persistencia/migraciones/` starting with `001_inicial.sql`.
- Implement SQLite connection management and `BEGIN IMMEDIATE` transaction helpers in `src/urgencia/infraestructura/persistencia/bd.py` with `PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON`, and `PRAGMA busy_timeout=5000`.
- Initialize the database and apply pending migrations on `urgencia` startup (`create_app`).
- Update `GET /salud` (`src/urgencia/api/rutas/salud.py`) to report the live `version_esquema` from SQLite `PRAGMA user_version` instead of the `0` bootstrap placeholder.
- **Architectural Alignment Resolution (from `docs/backend-standards.md` §3 / `HU-01-03`)**: `evento_recibido.paciente_id` is kept nullable and without a strict DB-level `FOREIGN KEY` constraint to `paciente(paciente_id)` so append-only auditing can persist rejected `paciente_desconocido` and unparseable payloads even when no `paciente` row exists.
- **Out of Scope**: Graphical User Interface (GUI), real hospital bed system integration, user authentication, and repository CRUD methods for domain use cases (covered in `RT-03` and `HU-01-*`), tracing to `user-stories.md` and `05_urgencia/` requirements.

## Capabilities

### New Capabilities
- `sqlite-persistence`: SQLite WAL connection management, `BEGIN IMMEDIATE` transactional commit/rollback, versioned SQL migration runner (`PRAGMA user_version`), and initial 7-table schema (`paciente`, `evento_recibido`, `cambio_estado`, `alerta`, `asignacion_box`, `intento_asignacion`, `sistema`) with database-enforced uniqueness and referential integrity.

### Modified Capabilities
- `project-bootstrap`: Update `GET /salud` startup health check expectation so `version_esquema` reflects the applied SQLite schema version (`>= 1`) rather than the `0` bootstrap placeholder.

## Impact

- **Code**: `src/urgencia/infraestructura/persistencia/` (`bd.py`, `__init__.py`, `migraciones/001_inicial.sql`), `src/urgencia/api/app.py`, `src/urgencia/api/rutas/salud.py`.
- **Tests**: `tests/integracion/test_smoke_arranque.py` (update `version_esquema` assertion if needed) and new `tests/integracion/test_persistencia_migraciones.py`.
- **Docs**: `docs/data-model.md` (clarify `evento_recibido.paciente_id` nullable/unconstrained audit behavior).
