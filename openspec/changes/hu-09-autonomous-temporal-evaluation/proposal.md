# Proposal

## Why

The service already implements event-independent temporal evaluation (`ejecutar_evaluacion_temporal` in `src/urgencia/aplicacion/evaluacion_temporal.py`), but nothing invokes it automatically. Without autonomous periodic execution, SLA breaches (`tiempo_excedido`), priority escalations (`escalamiento`), and C3 saturation alerts (`saturacion`) are not persisted when no new events arrive, leaving HU-09 (and the autonomous aspect of R2, R4, R7, HU-03, and HU-04) incomplete.

## What Changes

- Add autonomous periodic temporal evaluation via a FastAPI `lifespan` background task in `src/urgencia/api/app.py` that runs `ejecutar_evaluacion_temporal` on a configurable interval using `app.state.reloj`.
- Add a single-cycle application runner (`ejecutar_ciclo_temporal` in `src/urgencia/aplicacion/planificador_temporal.py`) that isolates and logs recoverable errors so a failed tick never stops subsequent evaluations, and supports deterministic on-demand execution in tests without sleeping.
- Add configuration settings in `UrgenciaConfig` (`EVALUACION_INTERVALO_SEG`, `EVALUACION_AUTONOMA_HABILITADA`) and `.env.example`.
- Add an on-demand `evaluar` CLI subcommand in `src/urgencia/cli.py` (`python -m urgencia evaluar`) to trigger a single evaluation cycle from the command line.
- Keep all `GET` endpoints strictly read-only with zero side effects.

**Out of Scope:** Graphical User Interface (GUI), real hospital bed system integration, user authentication, and adding unrequested HTTP endpoints to `docs/api-spec.yml`.

**Architectural Alignment (`docs/backend-standards.md`):**
- **Point 1 (Temporal Evaluation & Read-Only `GET`):** Already resolved via `RT-06`; this change completes the `HU-09` periodic scheduling piece while keeping `GET` routes strictly read-only.

## Capabilities

### New Capabilities
- `autonomous-temporal-evaluation`: Periodic background scheduling, recoverable error isolation, restart re-evaluation, and on-demand CLI/test execution of temporal evaluations (`tiempo_excedido`, `escalamiento`, `saturacion`) using the injected operational clock (`Reloj`).

### Modified Capabilities
<!-- None: clock-and-temporal-evaluation requirements remain unchanged; autonomous scheduling builds on top of it. -->

## Impact

- **Code:** `src/urgencia/config.py`, `src/urgencia/aplicacion/planificador_temporal.py` (new), `src/urgencia/api/app.py`, `src/urgencia/cli.py`, `.env.example`.
- **Tests:** New unit tests in `tests/unitarios/` and integration tests in `tests/integracion/` covering periodic execution, absence of incoming events, restart re-evaluation, recoverable error handling, idempotency, and read-only `GET` endpoints.
- **Documentation:** `docs/development_guide.md` (new `evaluar` CLI subcommand and configuration variables).
