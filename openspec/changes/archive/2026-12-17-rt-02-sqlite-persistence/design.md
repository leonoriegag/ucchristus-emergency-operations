# Design

## Context

`RT-01` established the `urgencia` FastAPI skeleton and `UrgenciaConfig` (`URGENCIA_BD` defaulting to `data/urgencia.db`). `src/urgencia/infraestructura/persistencia/` currently contains only `__init__.py`, and `GET /salud` returns a hardcoded `version_esquema=0`. See `proposal.md` for motivation and scope.

## Goals / Non-Goals

**Goals:**
- Provide a synchronous `sqlite3` persistence module (`src/urgencia/infraestructura/persistencia/bd.py`) with `PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON`, `PRAGMA busy_timeout=5000`, and `BEGIN IMMEDIATE` transaction management.
- Implement a versioned `.sql` migration runner tracked via `PRAGMA user_version` with `001_inicial.sql` creating all 7 tables and constraints from `docs/data-model.md`.
- Initialize migrations on `create_app()` startup and expose live `version_esquema` in `GET /salud`.
- Keep `src/urgencia/dominio/` 100% free of `sqlite3` imports.

**Non-Goals:**
- Repository CRUD methods for domain entities (`RT-03` / `HU-01-*`).
- Async database drivers (`aiosqlite`) or ORM frameworks (`SQLAlchemy`).

## Decisions

1. **Synchronous `sqlite3` with `isolation_level=None` + explicit `BEGIN IMMEDIATE`**
   - *Rationale*: Per `docs/backend-standards.md`, the service is synchronous (`D13`) and uses short write transactions (`BEGIN IMMEDIATE`) so concurrent readers (`GET /cola`, `GET /salud`) never block while writers serialize cleanly. Setting `isolation_level=None` (autocommit disabled for manual `BEGIN` / `COMMIT` / `ROLLBACK`) prevents Python's `sqlite3` implicit `BEGIN` behavior from interfering with `BEGIN IMMEDIATE` and `PRAGMA` statements.
   - *Alternative considered*: Default `sqlite3` implicit transactions (`isolation_level=""`) — rejected because implicit `DEFERRED` transactions can upgrade to write locks mid-transaction and raise `SQLITE_BUSY` without respecting `busy_timeout` cleanly.

2. **`executescript` avoided inside migration transaction; parse/execute statements or manage explicit `BEGIN IMMEDIATE` carefully**
   - *Rationale*: Python's `sqlite3.Connection.executescript()` issues an implicit `COMMIT` before running, breaking atomicity if a migration fails partway through. Instead, split/execute statements or wrap `PRAGMA user_version = <n>` inside the explicit `BEGIN IMMEDIATE` ... `COMMIT` transaction (or execute statements sequentially within the transaction) so any SQL error triggers a full `ROLLBACK`.
   - *Note*: `PRAGMA journal_mode=WAL` cannot run inside a transaction; configure connection pragmas (`WAL`, `foreign_keys`, `busy_timeout`) before starting any `BEGIN IMMEDIATE` migration transaction.

3. **`evento_recibido.paciente_id` nullable without DB-level `FOREIGN KEY`**
   - *Rationale*: `HU-01-03` requires append-only persistence of rejected events (`paciente_desconocido`) and unparseable payloads where no `paciente` row exists. With `PRAGMA foreign_keys=ON`, an FK on `evento_recibido.paciente_id` would block auditing those events. `paciente_id` remains an indexed correlation column (`idx_evento_recibido_paciente_id`), while `cambio_estado`, `alerta`, `asignacion_box`, and `intento_asignacion` keep strict `FOREIGN KEY` constraints.

4. **Startup migration in `create_app()`**
   - *Rationale*: Running `aplicar_migraciones(config.URGENCIA_BD)` during `create_app()` guarantees that both `uvicorn` runtime and `TestClient(create_app(cfg))` tests always initialize the schema before serving `/salud` or domain routes.

## Risks / Trade-offs

- **WAL mode on `:memory:`**: SQLite `:memory:` databases ignore `journal_mode=WAL` and report `memory` → *Mitigation*: Tests verifying WAL mode use `tmp_path / "test.db"` file-backed databases, and `test_smoke_arranque.py` passes a `tmp_path` `URGENCIA_BD` instead of writing to `data/urgencia.db`.
- **SQL statement splitting in migrations**: Splitting `.sql` files naively on `;` can break if semicolons appear inside string literals or comments → *Mitigation*: Keep `001_inicial.sql` clean DDL statements and use `sqlite3.complete_statement()` when iterating statements inside a single `BEGIN IMMEDIATE` transaction.

## Migration Plan

- `001_inicial.sql` runs automatically on startup when `PRAGMA user_version < 1`.
- Rollback on a failed migration happens automatically via `ROLLBACK` inside the migration runner; for a fresh DB, deleting the temp/dev `.db` file resets state cleanly.
