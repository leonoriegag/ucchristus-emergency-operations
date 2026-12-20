# Design

## Context

See `proposal.md` for why. Close already lives in `src/urgencia/aplicacion/asignar_box.py`: reserve, `ejecutar_llamadas_asignacion_resiliente` outside a write transaction, then `_cerrar` inside `BEGIN IMMEDIATE`. `_cerrar` confirms a first box in `_cerrar_exito`, keeps a stored box in `_cerrar_inconsistencia`, or marks `PENDIENTE_DE_BOX` when the bed call returns no box.

`asignacion_box` is unique on `clave` and on `(paciente_id, episodio)` (`001_inicial.sql`). There is no uniqueness on `box`. `RepositorioSQLite.ejecutar_en_transaccion` rolls the whole transaction back when a write raises `sqlite3.IntegrityError` and re-raises `ConflictoIntegridadError`. Reads inside that transaction use the same connection (`_ejecutar_lectura`).

Migrations stop at `002_evento_recibido_inconsistente.sql`. The in-memory double in `tests/dobles.py` mirrors assignment conflicts for unit tests.

## Goals / Non-Goals

**Goals:**

- Decide occupancy inside the existing close transaction, before a confirming update.
- Make a second active label fail in SQLite even if a caller skips that check.
- Keep `clave_asignacion_box` and the same-`clave` stored-box path unchanged.
- Teach the in-memory double the same occupancy rule the use case depends on.

**Non-Goals:**

- A new assignment state, a new HTTP status, or a release endpoint.
- Calling `GET /estado` or changing `ejecutar_llamadas_asignacion_resiliente`.
- Clearing `asignacion_box` from `alta` / `hospitalizacion`.

## Decisions

### 1. Occupancy is `BOX_ASIGNADO` plus a non-null `box`

A label is occupied when some row has `estado = 'BOX_ASIGNADO'` and that `box`. `EN_CURSO`, `PENDIENTE_DE_BOX`, and `ANULADA` do not occupy it. The claimant's own row is not an occupant of a label it does not yet store.

Alternative: treat any non-null `box` as occupied, including `PENDIENTE_DE_BOX`. Rejected. The pending close keeps a previously stored box for the same-`clave` path, and the specs limit occupancy to the active state.

### 2. Check, then update, inside the close transaction

Add `buscar_box_activo(box) -> AsignacionBoxRegistro | None` on `Repositorio`. The SQLite adapter runs it through `_ejecutar_lectura`, so the close transaction sees its own connection. The in-memory double scans its assignment map.

In `_cerrar`, after the episode is still `EN_COLA` and the call succeeded with a box:

1. Stored `box` differs from the returned label: existing `_cerrar_inconsistencia` (confirm the stored box).
2. Stored `box` equals the returned label: existing `_cerrar_exito`.
3. Stored `box` is null and `buscar_box_activo` returns a different `clave`: new `_cerrar_box_ocupado`.
4. Otherwise: existing `_cerrar_exito`.

`_cerrar_box_ocupado` reuses the pending patient update with `ultimo_error = box_ocupado`, leaves `asignacion_box.box` and `paciente.box` null, and inserts the alert. It does not store the colliding label. Storing it would make a later success take branch 1 or 2 and confirm the occupied label.

Alert: `tipo = inconsistencia_camas`, `clave_dedup = inconsistencia_camas:{clave}:box_ocupado:{box}`, `datos` keys `clave`, `box`, `paciente_id_ocupante`, `episodio_ocupante`. `registrar_alerta` already ignores a duplicate `clave_dedup`. `cambio_estado` stays append-only and is skipped when `estado_box` does not change, which the current `_aplicar_paciente` already does.

Alternative: catch `IntegrityError` inside the confirming update and keep writing in that same transaction. Rejected. `_ejecutar_escritura` turns that error into `ConflictoIntegridadError` and `ejecutar_en_transaccion` rolls the transaction back, so the alert would disappear with the update.

### 3. Partial unique index as the backstop

New migration `src/urgencia/infraestructura/persistencia/migraciones/003_asignacion_box_box_activo.sql`:

```sql
CREATE UNIQUE INDEX IF NOT EXISTS uq_asignacion_box_box_activo
ON asignacion_box(box)
WHERE estado = 'BOX_ASIGNADO' AND box IS NOT NULL;
```

Startup applies it through the existing versioned migrator (`PRAGMA user_version` becomes 3). No backfill. If a database already has two active rows for one label, migration fails and the file is left unchanged.

The in-memory `actualizar_cierre_asignacion` raises `ConflictoIntegridadError` when the update would create a second active holder. That keeps unit tests honest. The SQLite `IntegrityError` itself is proven with a direct insert in an integration test.

If the confirming close still raises `ConflictoIntegridadError` whose message names `asignacion_box.box` (and not the `(paciente_id, episodio)` constraint), and the claimant's stored `box` is null, `asignar_box` opens a second short close transaction and writes the `box_ocupado` outcome. That second transaction runs only after the failed one has rolled back. When the stored `box` is already non-null, the second transaction does not clear it and the command raises `conflicto_integridad`. Other integrity codes stay `conflicto_episodio`, `conflicto_clave`, or `conflicto_integridad`.

Alternative: application check only. Rejected. The requirement is a schema rejection, not only a pre-check.

### 4. HTTP 200 `pendiente_de_box` for `box_ocupado`

The existing response schema already allows `estado = pendiente_de_box` and a string `ultimo_error`. The route stays `POST /asignaciones-box`. The body omits the occupant. `GET /alertas?tipo=inconsistencia_camas` is the read path for `paciente_id_ocupante` and `episodio_ocupante`.

Alternative: HTTP 409 `box_ocupado`. Rejected. The episode is still an eligible waiting patient, as with `timeout`.

### 5. Re-entry and discharge do not delete the old row

`llegada` after `CERRADO` already resets the `paciente` snapshot, including `estado_box` and `box`, and increments `episodio`. The old `asignacion_box` row is a different `(paciente_id, episodio)` and stays `BOX_ASIGNADO`. No change to `procesar_evento.py` or `dominio/estados.py`. Tests drive `alta` or `hospitalizacion`, then a new `llegada` and `triage`, then `POST /asignaciones-box`.

The next episode's `clave` remains `box:{paciente_id}:{triage_event_id}` from `clave_asignacion_box`. A collision does not mint another key. A free label is the first bed response for that new `clave`. A `clave` the simulator already stored keeps that label; this change does not turn a later response into a different box.

### 6. Concurrency stays on the current locks

Two commands for one episode still serialize on `BEGIN IMMEDIATE` plus the fresh `EN_CURSO` lock and `UNIQUE (paciente_id, episodio)`. Two commands for two episodes that both receive the same label serialize on the close transaction: the first confirms, the second sees the active row and takes `box_ocupado`. `busy_timeout` stays 5000 ms. The bed call stays outside the write transaction.

### 7. Simulator behavior is asserted, not changed

`ServicioCamas.asignar` already returns the stored box for a known `clave` and advances `BOX-1`..`BOX-{CANTIDAD_BOXES}` for a new `clave`. Add or extend a simulator test that the next new `clave` after the pool wraps receives `BOX-1` while the first `clave` still returns `BOX-1`. Do not add a release path to `src/simulador_camas/`.

## Risks / Trade-offs

- [Risk] A `clave` that received an occupied label stays `PENDIENTE_DE_BOX` and every later command calls the bed system again with that same `clave`. → Mitigation: one alert via `clave_dedup`, no second local box, and no new key. Reconciling that external binding remains HU-05-04B.
- [Risk] An `ANULADA` `clave` can still hold the label inside the simulator, while another episode confirms it locally. → Mitigation: accepted. Local occupancy is `BOX_ASIGNADO` only. This change does not call `GET /estado`.
- [Risk] A developer database that already confirmed the same label twice fails at migration. → Mitigation: the index creation fails fast. Tests use empty temporary databases.
- [Risk] Classifying every `asignacion_box` unique failure as `box_ocupado` would hide `conflicto_episodio`. → Mitigation: match `asignacion_box.box` only, and keep the existing `(paciente_id, episodio)` classification.

## Migration Plan

1. Add `003_asignacion_box_box_activo.sql`. Existing startup migration applies it inside one transaction and sets `user_version` to 3.
2. Deploy is a process restart. No data copy.
3. Rollback is a later migration that drops `uq_asignacion_box_box_activo`. Do not edit `003` after it has been applied.
