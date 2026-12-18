# Proposal: HU-06 Duplicate and Inconsistent Event Detection

## Why

Emergency event retransmissions or concurrent deliveries sharing an `event_id` must never cause duplicate clinical state transitions, duplicate alerts, or duplicate box assignments, while conflicting payloads reusing an `event_id` must be rejected and audited as `duplicado_inconsistente`. Although initial deduplication scaffolding was introduced in `HU-01-03` (`received-event-audit`), `HU-06` (`CA3`) requires explicit behavioral guarantees and end-to-end/concurrency verification for canonical equivalence, strict side-effect isolation (`cambio_estado`, `alerta`, `asignacion_box`, `reloj_de_dominio`), and real SQLite concurrent race resolution.

## What Changes

- **Strengthen `received-event-audit` specification** to explicitly mandate:
  - Canonical payload equivalence (key-order-insensitive JSON hashing) for classifying `duplicado` vs `duplicado_inconsistente`.
  - Strict zero-side-effect isolation on `duplicado` and `duplicado_inconsistente` (no extra rows in `cambio_estado`, `alerta`, `asignacion_box`, and no mutation of `paciente` or `sistema.reloj_de_dominio`).
  - Real SQLite concurrent `event_id` race resolution via `uq_evento_recibido_event_id_no_dup` and `ConflictoIntegridadError` re-querying without returning HTTP `500`.
- **Add missing verification coverage** for real multi-threaded SQLite concurrency, key-reordered equivalent payloads, and explicit side-effect isolation across `POST /eventos` and `POST /eventos/lote`.
- **Out of Scope**: Graphical User Interface (GUI), real hospital bed system integration, and user authentication (per `05_urgencia/` and `user-stories.md`).
- **Architectural Alignment (`docs/backend-standards.md`)**: Alignment point #3 (unparseable event auditing) is already resolved; `HU-06` introduces no new tensions and adheres to single-transaction event processing and `BEGIN IMMEDIATE` SQLite serialization.

## Capabilities

### New Capabilities

*(None — `received-event-audit` already owns `event_id` deduplication and `evento_recibido` auditing.)*

### Modified Capabilities

- `received-event-audit`: Clarify and strengthen requirements for canonical payload equivalence, strict side-effect isolation (`cambio_estado`, `alerta`, `asignacion_box`, `reloj_de_dominio`), and real SQLite concurrent race resolution for `HU-06` (`CA3`).

## Impact

- **Application**: `src/urgencia/aplicacion/procesar_evento.py` (verify canonical hashing, `_resolver_repetido`, and `_resolver_conflicto_si_existe` edge cases).
- **Persistence**: `src/urgencia/infraestructura/persistencia/repositorio.py` and `migraciones/002_evento_recibido_inconsistente.sql` (verify `uq_evento_recibido_event_id_no_dup` and `ConflictoIntegridadError` handling under concurrent threads).
- **API**: `src/urgencia/api/rutas/eventos.py` and `src/urgencia/api/esquemas.py` (`200` `EventoDuplicadoResponse`, `422` `EventoRechazadoResponse`, `POST /eventos/lote` summary).
- **Tests**: `tests/unitarios/test_procesar_evento_auditoria.py`, `tests/integracion/test_api_eventos_auditoria.py`, and `tests/extremo_a_extremo/`.
- **Docs**: `docs/api-spec.yml`, `docs/data-model.md`, `docs/backend-standards.md` (verified/updated if any discrepancy is found).
