# Design: Transactional Valid Event Processing (`HU-01-01`)

## Context

See [proposal.md](file:///c:/Users/leono/Proyectos/uc_christus_challenge/openspec/changes/hu-01-01-valid-event-processing/proposal.md) for motivation. The pure domain state machine (`src/urgencia/dominio/estados.py`), SQLite transaction wrapper (`src/urgencia/infraestructura/persistencia/repositorio.py`), reception audit (`src/urgencia/aplicacion/procesar_evento.py`), and HTTP routes (`src/urgencia/api/rutas/eventos.py`) already exist from `RT-02`, `RT-04`, `HU-01-02`, `HU-01-03`, and `HU-08-02A`. This design confirms how `HU-01-01` closes all verification, boundary, and rollback gaps without violating Clean Architecture boundaries.

## Goals / Non-Goals

**Goals:**
- Ensure single-transaction atomicity (`BEGIN IMMEDIATE`) across `paciente`, `cambio_estado`, `sistema.reloj_de_dominio`, and `evento_recibido` (`aceptado`).
- Verify full field reset on patient re-entry (`CERRADO` + `llegada`) in both domain construction and SQLite `ON CONFLICT(paciente_id) DO UPDATE`.
- Verify event-time vs. operational-time isolation (`fecha_hora` vs. `Reloj.ahora()`), including boundary timestamps (`fecha_hora == ultimo_evento_en` and `fecha_hora < global reloj_de_dominio`).
- Add targeted TDD unit and integration tests for valid processing, mid-transaction rollback, re-entry, and boundary timestamps.

**Non-Goals:**
- Modifying rejection codes or HTTP `400`/`422` behavior (owned by `event-validation-and-rejection`).
- Implementing queue projection (`GET /cola`), SLA/saturation alerts, or box assignment orchestration (owned by `HU-02`, `HU-03`, `HU-04`, `HU-05-*`).

## Decisions

1. **Single SQLite `BEGIN IMMEDIATE` transaction per event (`_ejecutar_transaccion_evento`)**:
   - *Choice*: Keep all reads (`obtener_episodio`) and writes (`guardar_episodio`, `actualizar_reloj_dominio`, `registrar_evento_recibido`) inside `repo.ejecutar_en_transaccion(_tx)`.
   - *Alternative*: Separate transactions for `paciente` and `reloj_de_dominio`. Rejected because a mid-flight failure could leave `reloj_de_dominio` advanced without the corresponding episode state.
   - *Rollback handling*: Any exception raised inside `_tx` triggers SQLite `ROLLBACK` in `ejecutar_en_transaccion`, and `_registrar_fallo_procesamiento` records `error_procesamiento` in a separate compensating write outside the rolled-back transaction.

2. **Full episode field overwrite on `ON CONFLICT(paciente_id) DO UPDATE`**:
   - *Choice*: `RepositorioSQLite._write_episodio` explicitly overwrites all 15 `paciente` columns on conflict, and `_construir_episodio_nuevo` constructs a fresh `EpisodioPaciente` on `llegada` with all optional fields defaulted to `None` and `estado_box = EstadoBox.SIN_ASIGNAR`.
   - *Rationale*: Prevents stale `categoria`, `escalada_a`, `box`, or `cierre_en` values from leaking across episodes on re-entry.

3. **Two-clock separation (`fecha_hora` vs. `Reloj.ahora()`)**:
   - *Choice*: `dominio/estados.py` inspects only `evento.fecha_hora`; `procesar_evento.py` passes `reloj.ahora()` only to `EventoRecibidoRegistro.recibido_en`. `actualizar_reloj_dominio` uses `MAX(reloj_de_dominio, fecha_hora)` semantics.
   - *Rationale*: Guarantees deterministic replay regardless of wall-clock time.

4. **Storage-agnostic integrity conflict exception (`ConflictoIntegridadError`)**:
   - *Choice*: Define `ConflictoIntegridadError` in `src/urgencia/dominio/puertos.py`, translate `sqlite3.IntegrityError` inside `RepositorioSQLite`, and handle `ConflictoIntegridadError` in `procesar_evento.py` via a single shared helper.
   - *Rationale*: Eliminates direct `sqlite3` coupling in `aplicacion/` and removes duplicate race-handling code.

## Risks / Trade-offs

- [Concurrent `POST /eventos` writers on SQLite] -> Mitigated by `BEGIN IMMEDIATE` serialization and `PRAGMA busy_timeout=5000` in WAL mode.
- [Batch `POST /eventos/lote` partial failure] -> Mitigated by running each event in its own independent transaction so one failure does not roll back earlier valid events.
