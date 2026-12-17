# Proposal

## Why

The Emergency Triage & Bed Assignment Service (`urgencia`) needs a complete, append-only audit trail in `cambio_estado` for every accepted episode state transition, temporal escalation, and box-assignment state change so operators and downstream queries (`HU-08-02B`) can reconstruct the full lifecycle and causality of any episode (`HU-08-02A`). Currently, temporal escalations (`causa_tipo="tiempo"`) are persisted in `cambio_estado`, and the pure domain state machine emits `CambioEstadoDominio` for events (`causa_tipo="evento"`), but repository persistence for event transitions and box-state changes (`causa_tipo="comando"`) is not yet wired atomically.

## What Changes

- Extend the `Repositorio` port (`src/urgencia/dominio/puertos.py`) and `RepositorioSQLite` (`src/urgencia/infraestructura/persistencia/repositorio.py`) to persist `CambioEstadoDominio` records atomically inside the same `BEGIN IMMEDIATE` write transaction as `paciente` (and `asignacion_box`) state updates.
- Extract a shared, append-only `_insert_cambio_estado` persistence helper in `RepositorioSQLite` used uniformly across:
  - Event transitions (`tipo="transicion"`, `causa_tipo="evento"`, `causa_id=event_id`)
  - Temporal escalations (`tipo="escalamiento"`, `causa_tipo="tiempo"`, `causa_id=evaluation_ref`)
  - Box/administrative commands (`tipo="box"`, `causa_tipo="comando"`, `causa_id=assignment_clave_or_command_id`)
- Guarantee that rejected and duplicate events produce zero `cambio_estado` rows, and that any failure inside a write transaction rolls back both the state mutation and the audit record.
- Add unit and integration tests covering accepted transitions, re-entry episodes, transactional rollback, temporal escalations, and box state changes.

### Out of Scope
- Graphical User Interface (GUI), real hospital bed system integration, and user authentication (per `05_urgencia/` and `user-stories.md`).
- Read-only audit query endpoint `GET /registro` (covered by `HU-08-02B`).
- Full event-ingestion HTTP/CLI pipeline (`HU-01-01`, `HU-01-03`) and full box-assignment orchestration (`HU-05-02`); this change provides the atomic audit persistence contract and repository methods they invoke.

### Architectural Alignment
- **Temporal Evaluation (`RT-06`, resolved in `docs/backend-standards.md`)**: Temporal escalations recorded in `cambio_estado` are emitted exclusively by `ejecutar_evaluacion_temporal` using `Reloj.ahora()` (never during `GET` requests).
- **Box State Auditing (`docs/backend-standards.md` #2)**: Regardless of whether box assignment is triggered manually (`POST /asignaciones-box`) or automatically, every `paciente.estado_box` change records a `cambio_estado` row with `tipo="box"` and `causa_tipo="comando"` in the closing transaction.

## Capabilities

### New Capabilities
- `state-change-audit`: Append-only, same-transaction persistence of episode lifecycle transitions, temporal priority escalations, and box state changes with explicit causality (`evento`, `tiempo`, `comando`).

### Modified Capabilities
<!-- No existing capability requirements are modified. -->

## Impact

- **Domain (`src/urgencia/dominio/`)**: `puertos.py` (`Repositorio` protocol), `modelos.py` (`CambioEstadoDominio` documentation/detail consistency).
- **Infrastructure (`src/urgencia/infraestructura/persistencia/`)**: `repositorio.py` (`RepositorioSQLite` shared `_insert_cambio_estado` helper and atomic state+audit persistence methods).
- **Tests (`tests/`)**: `tests/unitarios/`, `tests/integracion/`, and `tests/dobles.py` (in-memory repository double alignment).
- **Documentation (`docs/`)**: `docs/data-model.md` (clarify `detalle_json` and `causa_id` conventions if needed).
