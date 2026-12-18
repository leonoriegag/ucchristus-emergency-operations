# Proposal

## Why

The Emergency Triage Service (`urgencia`) needs an append-only audit trail of every event received—whether accepted, duplicated, rejected by domain rules, unparseable, or failed during processing—so traceability is never lost to domain transaction rollbacks (`HU-01-03`, `R1`, `CA4`). Currently, `evento_recibido` exists in the SQLite schema, but there is no application/repository/API flow to record receptions with explicit transaction boundaries, and an open architectural tension exists regarding whether unparseable payloads are persisted before returning HTTP `400`.

## What Changes

- **Append-only received-event audit capability (`HU-01-03`):** Persist every received event in `evento_recibido` with `event_id`, `recibido_en` (operational timestamp from `Reloj`), `payload_json`, canonical `payload_hash` (SHA-256), `resultado` (`aceptado`, `duplicado`, `rechazado`), and `motivo_codigo` when applicable.
- **Explicit transaction boundaries:** Separate reception auditing from domain state mutation so a domain rejection or unexpected failure rolls back `paciente`, `cambio_estado`, `alerta`, and `sistema` while preserving the `evento_recibido` audit row.
- **Duplicate & inconsistent duplicate auditing:** Detect repeated `event_id` values via `obtener_evento_original` and `uq_evento_recibido_event_id_no_dup` (handling concurrent `sqlite3.IntegrityError` races), recording `duplicado` (identical hash) or `rechazado` with `duplicado_inconsistente` (different hash) as new append-only rows without overwriting the original record.
- **Resolution of Architectural Alignment Point #3 (`docs/backend-standards.md`):** `HU-01-03` takes precedence over `architecture.md §6.3`: malformed JSON or payloads missing `event_id`/`paciente_id` are persisted in `evento_recibido` (using a synthetic `INVALID:<uuid4>` `event_id` when missing/unparseable and `motivo_codigo = 'payload_invalido'`) before returning HTTP `400`.
- **Schema migration (`002_evento_recibido_inconsistente.sql`):** Update the partial unique index on `evento_recibido(event_id)` so `duplicado_inconsistente` rejections can also be appended without violating uniqueness.
- **API & CLI wiring:** Expose `POST /eventos` and `POST /eventos/lote` (per `docs/api-spec.yml`) and wire raw-body capture for `400` auditing; keep CLI `cargar` aligned through the same application use case.
- **Out of Scope (per `user-stories.md` and `05_urgencia/`):** Graphical User Interface (GUI), real hospital bed system integration, user authentication, and full domain transition processing beyond what is needed to isolate and persist reception/rejection/failure audit records (`HU-01-01`/`HU-01-02` own full transition rules, though the reception boundary integrates with `evaluar_transicion`).

## Capabilities

### New Capabilities
- `received-event-audit`: Append-only persistence and deduplication auditing for every received event (accepted, duplicate, inconsistent duplicate, domain-rejected, unparseable, and processing-failed) across explicit transaction boundaries.

### Modified Capabilities
- `sqlite-persistence`: Refine the partial unique index on `evento_recibido(event_id)` so repeated `duplicado_inconsistente` rejections can be appended alongside `duplicado` entries without overwriting the original reception.

## Impact

- **Database:** New SQL migration `src/urgencia/infraestructura/persistencia/migraciones/002_evento_recibido_inconsistente.sql`.
- **Domain & Ports:** `src/urgencia/dominio/modelos.py`, `src/urgencia/dominio/puertos.py`.
- **Application & Infrastructure:** New/updated use case in `src/urgencia/aplicacion/`, `src/urgencia/infraestructura/persistencia/repositorio.py`, `src/urgencia/api/rutas/eventos.py`, `src/urgencia/api/app.py`.
- **Documentation & Tests:** `docs/data-model.md`, `docs/api-spec.yml`, `docs/backend-standards.md`, unit/integration/E2E tests.
