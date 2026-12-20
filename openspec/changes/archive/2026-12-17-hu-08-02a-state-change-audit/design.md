# Design

## Context

See `proposal.md` for motivation and scope. Currently in the codebase:
- `001_inicial.sql` already defines `cambio_estado` with `idx_cambio_estado_paciente_episodio` and `FOREIGN KEY (paciente_id) REFERENCES paciente(paciente_id)`.
- `src/urgencia/dominio/modelos.py` already defines `CambioEstadoDominio`.
- `src/urgencia/dominio/estados.py` (`aplicar_evento`) already returns `CambioEstadoDominio` for accepted events (`causa_tipo="evento"`).
- `src/urgencia/infraestructura/persistencia/repositorio.py` (`_write_evaluacion_temporal`) already inserts `CambioEstadoDominio` records for temporal escalations (`causa_tipo="tiempo"`).

What is missing is a unified, DRY repository contract and SQLite adapter method(s) so that event-driven episode updates and box-state updates (`causa_tipo="comando"`) persist `cambio_estado` atomically in the same `BEGIN IMMEDIATE` transaction as `paciente` updates.

## Goals / Non-Goals

**Goals:**
- Keep `dominio/` 100% pure (zero imports from `sqlite3`, `FastAPI`, `httpx`, or wall-clock `datetime.now()`).
- Provide a clean `Repositorio` port contract in `src/urgencia/dominio/puertos.py` for recording `CambioEstadoDominio` alongside episode/box state persistence inside `ejecutar_en_transaccion`.
- Centralize `cambio_estado` SQLite insertion in a single helper `_insert_cambio_estado` in `RepositorioSQLite` (eliminating duplicate SQL across event, temporal, and box flows).
- Guarantee atomic commit/rollback and append-only behavior, verified by unit and integration tests.

**Non-Goals:**
- Implementing `GET /registro` (`HU-08-02B`), `POST /eventos` (`HU-01-01`), or the bed connector orchestration (`HU-05-02`).
- Modifying the `001_inicial.sql` table schema (the existing `cambio_estado` DDL already satisfies `HU-08-02A`).

## Decisions

1. **Single `_insert_cambio_estado` helper in `RepositorioSQLite`**
   - *Choice:* Extract `_insert_cambio_estado(conn: sqlite3.Connection, cambio: CambioEstadoDominio) -> None` in `RepositorioSQLite` and call it from `_write_evaluacion_temporal`, episode persistence, and box-state audit persistence.
   - *Rationale:* Prevents SQL duplication (DRY) and ensures uniform timestamp formatting (`%Y-%m-%dT%H:%M`) and `detalle_json` serialization across all three `causa_tipo` values.
   - *Alternative considered:* Separate insert methods per `tipo` (`transicion`, `escalamiento`, `box`). Rejected because the table schema and `CambioEstadoDominio` structure are identical.

2. **Port-level audit persistence within `Repositorio`**
   - *Choice:* Add `registrar_cambio_estado(self, cambio: CambioEstadoDominio) -> None` (and/or `guardar_episodio(self, episodio: EpisodioPaciente, cambio: CambioEstadoDominio | None = None) -> None`) to `Repositorio` in `src/urgencia/dominio/puertos.py`, executed inside `ejecutar_en_transaccion`.
   - *Rationale:* Allows use cases (`aplicacion/`) to persist episode state and its audit record atomically without leaking SQLite details into `dominio/` or `aplicacion/`. Note that `paciente` row must exist before inserting `cambio_estado` due to `FOREIGN KEY (paciente_id) REFERENCES paciente(paciente_id)`.
   - *Alternative considered:* Persisting `cambio_estado` in a separate transaction after `paciente` update. Rejected because it violates the same-transaction atomicity requirement.

3. **Structured `detalle_json` serialization**
   - *Choice:* When `CambioEstadoDominio.detalle` is a non-empty string, serialize as `{"motivo": cambio.detalle}` (consistent with existing `_write_evaluacion_temporal`); if `None`, store `NULL`.
   - *Rationale:* Preserves backward compatibility with existing temporal escalation tests and `docs/data-model.md`.

## Risks / Trade-offs

- **[Foreign key ordering]** `cambio_estado.paciente_id` references `paciente(paciente_id)`. If a caller inserts `cambio_estado` before `paciente` on `llegada`, SQLite with `PRAGMA foreign_keys=ON` will raise `IntegrityError`. → **Mitigation:** `guardar_episodio` upserts `paciente` first, then calls `_insert_cambio_estado` in the same transaction.
- **[In-memory test double drift]** `tests/dobles.py` implements `Repositorio` in memory for unit tests. → **Mitigation:** Update `RepositorioEnMemoria` in `tests/dobles.py` in lockstep with `Repositorio` protocol changes.
