# Design

## Context

See `proposal.md` for motivation and `specs/box-assignment-orchestration/spec.md` for normative behavior.

Observed baseline:

- `ejecutar_llamadas_asignacion_resiliente` retries outside a write transaction, upserts a parent `asignacion_box` in `EN_CURSO` with a null `box`, and refuses to run when `Repositorio.en_transaccion` is true (`transaccion_abierta`). `asegurar_asignacion_box` is `INSERT ... ON CONFLICT(clave) DO NOTHING`, so it does not refresh `en_curso_desde` and does not close `estado_box`.
- `POST /asignaciones-box` is specified in `docs/api-spec.yml` and is not mounted. `tests/integracion/test_smoke_arranque.py` asserts HTTP 404 for that path.
- Queue order already lives in `ordenar_cola` and `clave_asignacion_box` (`dominio/reglas.py`). `listar_episodios_en_cola`, `obtener_episodio`, `obtener_reloj_dominio`, and `guardar_episodio` exist on `Repositorio`. Nested `_ejecutar_escritura` calls join the connection opened by `ejecutar_en_transaccion` (`BEGIN IMMEDIATE`).
- Alerts are inserted with `INSERT OR IGNORE` only from temporal evaluation. There is no public alert write for `pendiente_de_box` or `inconsistencia_camas`.
- The simulator does not expose free capacity or release. `GET /cola` must stay read-only.

## Goals / Non-Goals

**Goals:**

- One application use case owns selection, the 30-second claim, the existing resilient call, and close.
- Selection and the `EN_CURSO` claim share one write transaction. The bed call runs only after that transaction commits.
- Close re-reads the episode inside a second write transaction and changes `estado_box` only there.
- Keep `dominio/` free of FastAPI, `sqlite3`, `httpx`, and wall-clock reads. Pass `Reloj` and `ttl_seg` in.

**Non-Goals:**

- A scheduler, `GET /estado` reconciliation, or a new migration.
- Changing the retry set or moving retries back into `ConectorCamasHTTP`.
- A unique index on `box`.

## Decisions

1. **New use case `asignar_box` in `src/urgencia/aplicacion/asignar_box.py`.** The route loads `TiemposObjetivo` and `ASIGNACION_EN_CURSO_TTL_SEG` and calls the use case. The use case calls `ejecutar_llamadas_asignacion_resiliente` and does not reimplement retries.
   - Alternative: fold close into `asignacion_camas.py`. Rejected. That module is specified to leave `estado_box` untouched, and calling it from inside a transaction raises `transaccion_abierta`.

2. **Reserve and the idempotent short-circuit share one `BEGIN IMMEDIATE` callback.** Inside it, load `EN_COLA` episodes (or `obtener_episodio` for an explicit id), order with `ordenar_cola` at `max(Reloj.ahora()` truncated to the minute, `obtener_reloj_dominio()`), and skip anyone who is not eligible. If the chosen row is already `BOX_ASIGNADO` with a non-null `box`, return that row and do not update it. If `EN_CURSO` and `en_curso_desde` is less than `ttl_seg` before `Reloj.ahora()`, fail with `asignacion_en_curso`. Otherwise set `EN_CURSO` and `en_curso_desde` to `Reloj.ahora()` at second precision, preserving `box`, `total_intentos`, and `ultimo_error`.
   - Alternative: select outside the transaction, then claim. Rejected. Two overlapping automatic commands could both read the same winner before either commits.
   - Alternative: ask `GET /estado` how many boxes are free. Rejected. The simulator has no exhaustion signal (D10).

3. **New port methods, implemented on `RepositorioSQLite` and `RepositorioEnMemoria`.**
   - `reclamar_asignacion_box(clave, paciente_id, episodio, en_curso_desde)` inserts or updates the parent to `EN_CURSO` and refreshes `en_curso_desde` without clearing `box`, `total_intentos`, or `ultimo_error`.
   - `actualizar_cierre_asignacion(clave, estado, box, ultimo_error)` updates those three fields only.
   - `registrar_alerta(alerta)` uses the existing `INSERT OR IGNORE` on `clave_dedup`.
   - `guardar_episodio` remains the patient and `cambio_estado` write. The close callback re-reads the episode and copies it, changing only `estado_box` and `box`, and passes a `CambioEstadoDominio` only when `desde != hasta`.
   - Alternative: one SQL statement for the whole close. Rejected. It would bypass `guardar_episodio` and duplicate the patient upsert.

4. **Call, then close.** After the reserve transaction returns a claim, call `ejecutar_llamadas_asignacion_resiliente` with `reintentos_max` from config. Its `asegurar_asignacion_box` then no-ops on `clave`. The close transaction re-reads the patient:
   - Not `EN_COLA`: `ANULADA`, patient unchanged, no alert.
   - Success and stored `box` is null: `BOX_ASIGNADO`, copy the label onto the patient, `ultimo_error` null, one `tipo=box` audit row, patient `estado` stays `EN_COLA`.
   - Success and stored `box` differs: keep the stored label, `registrar_alerta` with `clave_dedup` `inconsistencia_camas:{clave}:{box_devuelto}`.
   - No box: `PENDIENTE_DE_BOX` on the assignment and the patient, one `pendiente_de_box:{paciente_id}:{episodio}` alert.
   - Audit and alert timestamps use `Reloj.ahora()` truncated to the minute. Do not call `actualizar_reloj_dominio`.
   - Alternative: write `estado_box` inside the resilient use case. Rejected by the HU-05-01 spec.

5. **Errors stay application exceptions with stable `codigo` values** (`sin_elegible`, `paciente_desconocido`, `paciente_no_en_cola`, `asignacion_en_curso`, `episodio_ya_no_en_cola`, `payload_invalido`, plus `conflicto_episodio` and `conflicto_clave` from HU-05-01). `src/urgencia/api/rutas/asignaciones.py` maps them through `respuesta_error`. A missing or null `paciente_id` is automatic selection. A blank string is 422. A non-object body is 400.
   - Alternative: 404 for an unknown patient. Rejected. `docs/api-spec.yml` already uses 409 when the target is not an eligible queued patient.

6. **`ASIGNACION_EN_CURSO_TTL_SEG` defaults to 30 on `UrgenciaConfig`.** Tests pass a smaller TTL or move `RelojFijo`. No sleep of 3–6 seconds. Log one line per command with `operacion=asignar_box`, `paciente_id`, `clave`, `resultado`, `intentos`, and `duracion_ms`, using the same `logging` style as `consultar_cola.py`.

## Risks / Trade-offs

- [Risk] A crash after reserve leaves `EN_CURSO`, and HU-05-01 also leaves successful calls in `EN_CURSO` until this close exists. → Mitigation: locks at least 30 seconds old are claimable with the same `clave`, and `numero_intento` continues from the stored maximum.
- [Risk] `POST /asignaciones-box` waits on the bed system for up to about 9 seconds. → Mitigation: accepted by D9. The write lock is not held across that wait. The route reads the body on the event loop, then runs `asignar_box` with `asyncio.to_thread` so `GET /salud` and event ingestion stay responsive. One command still closes one episode.
- [Risk] An unexpected exception after reserve leaves `EN_CURSO` instead of `PENDIENTE_DE_BOX`. → Mitigation: TTL reclaim uses the same `clave`. Background recovery of abandoned locks stays HU-05-04B.
- [Risk] `guardar_episodio` upserts the full patient row. → Mitigation: close copies the episode read inside that same transaction and changes only `estado_box` and `box`.
- [Risk] `tests/integracion/test_smoke_arranque.py` expects 404. → Mitigation: replace that assertion with the new contract in the route task, not by deleting the smoke file.
- [Risk] A late success after `ANULADA` could still have stored a `clave` in the simulator. → Mitigation: this change does not call the bed system again for an annulled episode in the same command. Reconcile that external `clave` in HU-05-04B. The local patient row is left as the clinical event wrote it.

## Migration Plan

No schema migration and no change to `PRAGMA user_version`. Deploy the route with the existing `urgencia` process. Rollback is reverting the route and use case. Rows left in `EN_CURSO` become eligible after the TTL; `clave` values stay stable, so a later command does not ask the simulator for a second box.

## Open Questions

None. Background recovery of `PENDIENTE_DE_BOX` stays open as HU-05-04B and is outside this task breakdown.
