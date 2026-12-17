# sqlite-persistence Specification

## Purpose

Provides SQLite WAL connection management, `BEGIN IMMEDIATE` transactional boundaries, versioned SQL migrations (`PRAGMA user_version`), and the core 7-table schema with database-enforced uniqueness and referential integrity for `urgencia`.

## Requirements

### Requirement: SQLite Connection and WAL Configuration
Every SQLite connection opened by `urgencia` SHALL ensure the database parent directory exists and configure `PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON`, and `PRAGMA busy_timeout=5000`.

#### Scenario: File-backed connection enables WAL and foreign keys
- **WHEN** a connection is opened to a file-backed SQLite database path
- **THEN** `PRAGMA journal_mode` returns `wal`, `PRAGMA foreign_keys` returns `1`, and `PRAGMA busy_timeout` returns `5000`

### Requirement: Atomic Versioned SQL Migrations
The system SHALL discover numbered `.sql` migration files in ascending version order, apply each pending migration inside an atomic transaction, and update `PRAGMA user_version` to the applied version.

#### Scenario: Fresh database creation on startup
- **WHEN** migrations run against a non-existent or empty SQLite database
- **THEN** all 7 schema tables (`paciente`, `evento_recibido`, `cambio_estado`, `alerta`, `asignacion_box`, `intento_asignacion`, `sistema`), constraints, and the `sistema` row (`id = 1`) are created, and `PRAGMA user_version` equals the highest migration number

#### Scenario: Idempotent re-execution on up-to-date database
- **WHEN** migrations run against a database whose `PRAGMA user_version` already matches the latest migration
- **THEN** no migration SQL is re-executed and existing data and `PRAGMA user_version` remain unchanged

#### Scenario: Corrupt or non-SQLite database file fails fast
- **WHEN** migrations run against a file containing invalid non-SQLite bytes
- **THEN** SQLite raises a database error at startup without silently recreating or overwriting the file

### Requirement: Database-Enforced Uniqueness and Referential Integrity
The schema SHALL enforce uniqueness and foreign-key integrity at the SQLite layer, while allowing `evento_recibido` to record rejected or unparseable events without a pre-existing `paciente` row.

#### Scenario: Partial unique index on evento_recibido allows duplicates only when marked duplicado
- **WHEN** two rows are inserted into `evento_recibido` with the same `event_id` and `resultado != 'duplicado'`
- **THEN** SQLite raises an `IntegrityError`, whereas a second row with `resultado = 'duplicado'` succeeds

#### Scenario: Rejected event for unknown patient persists without paciente row
- **WHEN** a rejected row with `paciente_id` not present in `paciente` (or `NULL`) is inserted into `evento_recibido`
- **THEN** the insert succeeds so append-only auditing preserves `paciente_desconocido` and unparseable payloads

#### Scenario: Foreign key and unique constraints on domain tables
- **WHEN** a `cambio_estado` or `asignacion_box` references a non-existent `paciente_id`, or duplicate `alerta.clave_dedup` or `asignacion_box(paciente_id, episodio)` rows are inserted
- **THEN** SQLite raises an `IntegrityError`

### Requirement: Transactional Commit and Rollback Boundaries
Write transactions SHALL execute inside `BEGIN IMMEDIATE` boundaries, committing all changes on success and rolling back all changes on any exception.

#### Scenario: Successful transaction commits atomically
- **WHEN** a write transaction completes without raising an exception
- **THEN** all inserts and updates performed inside the transaction are visible to subsequent connections

#### Scenario: Failed transaction rolls back all changes
- **WHEN** an exception (including `IntegrityError`) is raised mid-transaction after an initial insert
- **THEN** the transaction rolls back completely and none of the writes persist
