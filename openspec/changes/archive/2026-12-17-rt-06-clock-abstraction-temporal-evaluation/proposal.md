# Proposal

## Why

The Emergency Triage & Bed Assignment Service (`urgencia`) already has a pure domain temporal evaluator (`evaluar_estado_temporal`), a `Reloj` port, and a `sistema.reloj_de_dominio` column, but lacks application-layer orchestration and dependency wiring to separate event-driven domain time (`reloj_de_dominio`) from operational wall-clock time (`ahora_operativo`). Without this separation and an injectable clock use case (`RT-06`), expirations, escalations, and saturation alerts cannot advance independently of incoming events, and Alignment Point #1 in `docs/backend-standards.md` remains unresolved.

## What Changes

- Define and wire explicit clock separation across the application and API layers:
  - `reloj_de_dominio`: monotonic high-water mark derived strictly from accepted events' `fecha_hora` (persisted in `sistema.reloj_de_dominio`).
  - `ahora_operativo`: injectable `Reloj` port (`RelojSistema` in production, `RelojFijo` in tests) used for operational temporal evaluation, default query `referencia`, and operational timestamps.
- Introduce the application use case `ejecutar_evaluacion_temporal` in `src/urgencia/aplicacion/evaluacion_temporal.py` that evaluates `EN_COLA` episodes against `ahora_operativo` (or an explicit test reference) inside an atomic transaction and persists `escalamiento` transitions, `tiempo_excedido` alerts, and `saturacion` alerts idempotently without requiring new incoming events.
- Extend `Repositorio` (`src/urgencia/dominio/puertos.py`), `RepositorioSQLite` (`src/urgencia/infraestructura/persistencia/repositorio.py`), and `RepositorioEnMemoria` (`tests/dobles.py`) with atomic read/write methods for temporal evaluation.
- Wire `Reloj` injection into `create_app()` (`app.state.reloj`) so HTTP adapters and tests share the same injectable clock abstraction.
- Resolve **Alignment Point #1** (`docs/backend-standards.md`): `GET` endpoints remain strictly read-only, while temporal side effects are persisted by `ejecutar_evaluacion_temporal` (invoked on-demand in tests now, and periodically by `HU-09` later).
- Document the explicit **Time-Source Matrix** (which rules use event time vs. operational time) in `docs/backend-standards.md`.

### Out of Scope
- Graphical User Interface (GUI), real hospital bed system integration, and user authentication (per `docs/backend-standards.md` and `05_urgencia/`).
- Periodic background scheduler / worker loop (`HU-09`) and event ingestion / queue HTTP endpoints (`HU-01`, `HU-02`, `HU-03`, `HU-04`).

## Capabilities

### New Capabilities
- `clock-and-temporal-evaluation`: Explicit separation of `reloj_de_dominio`, `ahora_operativo`, and deterministic test clocks (`RelojFijo`), injectable `Reloj` wiring, and atomic on-demand temporal evaluation (`ejecutar_evaluacion_temporal`) independent of incoming events and read-only `GET` requests.

### Modified Capabilities
<!-- No existing capability requirements are changing. -->

## Impact

- **Application**: New `src/urgencia/aplicacion/evaluacion_temporal.py` use case and `ResultadoEvaluacionOperativa` DTO.
- **Domain Ports & Persistence**: `Repositorio` protocol in `src/urgencia/dominio/puertos.py`, `RepositorioSQLite` in `src/urgencia/infraestructura/persistencia/repositorio.py`, and `RepositorioEnMemoria` in `tests/dobles.py`.
- **API & Clock Adapter**: `create_app()` in `src/urgencia/api/app.py` and `RelojSistema` in `src/urgencia/infraestructura/reloj.py`.
- **Documentation & Tests**: `docs/backend-standards.md` (Alignment Point #1 resolution + Time-Source Matrix), new unit/integration tests, and `specs/rt-06-clock-abstraction-temporal-evaluation/reports/` verification report.
