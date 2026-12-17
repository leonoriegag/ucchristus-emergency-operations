# Proposal

## Why

The Emergency Triage & Bed Assignment Service (`urgencia`) currently has project bootstrap (`RT-01`), SQLite persistence (`RT-02`), and port/adapter contracts (`RT-03`), but lacks the pure domain core (`RT-04`). Implementing the deterministic state machine, clinical prioritization, wait-time escalation, and C3 saturation rules in a framework-free domain layer prevents rule duplication across event ingestion, batch loading, queue queries, and temporal evaluation use cases.

## What Changes

- Introduce pure domain models, enums, and immutable value objects in `src/urgencia/dominio/modelos.py` (`EstadoEpisodio`, `EstadoBox`, `TipoEvento`, `MotivoRechazo`, `EpisodioPaciente`, `EventoDominio`, `ResultadoTransicion`, `EntradaCola`, `ResultadoEvaluacionTemporal`).
- Implement the deterministic episode lifecycle state machine (`llegada` → `triage` → `inicio_atencion` → `alta` / `hospitalizacion`, plus re-entry after `CERRADO`), payload validation, timestamp monotonicity check, and stable rejection codes in `src/urgencia/dominio/estados.py`.
- Implement pure clinical rules (`R2` wait targets, `R3` queue ordering with deterministic tie-breaking, `R4` single-step escalation and exact contract reason template, `R7` effective-C3 saturation count, and `R5` box idempotency key formatting) in `src/urgencia/dominio/reglas.py`.
- Implement pure reference-time evaluation (`evaluar_estado_temporal`) in `src/urgencia/dominio/evaluacion.py` that computes SLA breaches, escalations, and saturation alerts from an explicit `referencia: datetime` without side effects or wall-clock calls.
- Export public domain symbols in `src/urgencia/dominio/__init__.py` and add comprehensive unit tests in `tests/unitarios/`.

### Out of Scope
- GUI, real hospital bed system integration, and authentication (explicitly out of scope per `Problema · Back-end e integracion.md` and `docs/backend-standards.md`).
- HTTP endpoints (`POST /eventos`, `GET /cola`, etc.), SQLite repository implementations for episodes/alerts, and autonomous background scheduling (`RT-06`, `HU-01`–`HU-05`, `HU-09`), which will consume this domain core in subsequent changes.

### Traceability & Architectural Alignment
- **Backlog & Challenge Traceability:** Implements `RT-04` (`user-stories.md`) and encodes deterministic rules `R1`, `R2`, `R3`, `R4`, `R5` (key format), `R6` (box state orthogonality), `R7`, and acceptance scenarios `CA1`–`CA4` (`05_urgencia/`).
- **Alignment Point #1 (Temporal Evaluation & Read-Only `GET`):** Resolved for the domain layer by keeping `evaluar_estado_temporal` and `ordenar_cola` strictly pure functions of `(episodios, referencia, ...)` with zero wall-clock or persistence calls, allowing both read-only `GET /cola` (`HU-02`) and autonomous evaluation (`RT-06` / `HU-09`) to share the exact same domain rules.
- **Alignment Point #3 (Unparseable Event Auditing):** Domain validation handles structured `EventoDominio` objects and returns `payload_invalido` for invalid field values/types, while raw unparseable JSON auditing remains at the ingestion boundary (`HU-01-03`).

## Capabilities

### New Capabilities
- `pure-domain-state-machine`: Pure, deterministic emergency episode state machine, clinical prioritization, wait-time SLA/escalation rules, C3 saturation detection, and reference-time evaluation isolated from HTTP, SQLite, and wall-clock infrastructure.

### Modified Capabilities
<!-- None. Existing ports-and-adapters, project-bootstrap, and sqlite-persistence requirements remain unchanged. -->

## Impact

- **Code:** `src/urgencia/dominio/` (`modelos.py`, `estados.py`, `reglas.py`, `evaluacion.py`, `__init__.py`). Existing `src/urgencia/dominio/puertos.py` is unchanged.
- **Tests:** New unit test modules under `tests/unitarios/`.
- **Dependencies:** Zero new runtime dependencies; `src/urgencia/dominio/` has zero imports from `fastapi`, `sqlite3`, `httpx`, or `datetime.now()`.
