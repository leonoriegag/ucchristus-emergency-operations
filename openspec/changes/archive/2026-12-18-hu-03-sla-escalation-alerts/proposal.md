# Proposal

## Why

While `RT-04` and `RT-06` introduced the pure domain rules (`evaluar_estado_temporal`) and use case (`ejecutar_evaluacion_temporal`), `HU-03` requires end-to-end completion and verification of SLA breach detection (`tiempo_excedido`), single-step priority escalation (`escalamiento`), restart-safe idempotency, CA2 acceptance compliance, and read-only alert visibility via `GET /alertas`. Without `GET /alertas` and explicit boundary/restart/CA2 verification, operators and automated acceptance tests cannot inspect persisted `tiempo_excedido` alerts or confirm R2/R4/CA2 invariants end-to-end.

## What Changes

- **SLA Breach & Escalation Completeness (`clock-and-temporal-evaluation`):**
  - Verify and lock down exact strict-inequality boundaries (`espera > objetivo_min` for `tiempo_excedido`, `espera > 2 * objetivo_min` for `escalamiento`), `C1`/`C2` non-escalation, and single-escalation-per-episode (`C3->C2`, `C4->C3`, `C5->C4`) across repeated evaluation cycles and service restarts.
  - Ensure `ejecutar_evaluacion_temporal` emits structured JSON logs when persisting `tiempo_excedido` alerts or `escalamiento` transitions.
- **Read-Only Alerts Query (`alerts-query`):**
  - Add `GET /alertas` endpoint supporting optional query filters (`tipo`, `paciente_id`, `desde`, `hasta`, `limit`) and returning `{"total": int, "alertas": [AlertaItem, ...]}` per `docs/api-spec.yml`.
  - Add `Repositorio.listar_alertas` port/adapter method and `consultar_alertas` application use case.
- **Acceptance & Restart Verification:**
  - Add unit, integration (with `RelojFijo` and SQLite restart persistence), and E2E CA2 acceptance tests matching `PAC-104` in `05_urgencia/ejemplos_aceptacion.json`.
- **Out of Scope:**
  - Autonomous background periodic scheduler (`HU-09`), `C3` saturation operational alerting (`HU-04`), graphical user interface (GUI), real hospital bed system integration, and user authentication.

## Capabilities

### New Capabilities
- `alerts-query`: Strictly read-only query capability (`GET /alertas`) to list and filter persisted operational/clinical alerts (`tiempo_excedido`, `saturacion`, `pendiente_de_box`, `inconsistencia_camas`).

### Modified Capabilities
- `clock-and-temporal-evaluation`: Tighten requirements for strict-inequality SLA/escalation boundaries, `C1`/`C2` non-escalation, single-escalation persistence across restarts, structured logging, and CA2 acceptance compliance.

## Impact

- **Domain & Ports:** `src/urgencia/dominio/puertos.py` (add `AlertaFiltro` / `listar_alertas` on `Repositorio` protocol), `src/urgencia/dominio/modelos.py` (if read model for persisted alert with `id` is needed).
- **Application:** `src/urgencia/aplicacion/evaluacion_temporal.py` (structured logging), `src/urgencia/aplicacion/consultar_alertas.py` (new read-only query use case).
- **Infrastructure:** `src/urgencia/infraestructura/persistencia/repositorio.py` (implement `listar_alertas` and verify `registrar_evaluacion_temporal` restart idempotency).
- **API:** `src/urgencia/api/rutas/alertas.py` (new), `src/urgencia/api/esquemas.py`, `src/urgencia/api/app.py`.
- **Tests & Docs:** `tests/unitarios/`, `tests/integracion/`, `tests/extremo_a_extremo/`, `docs/api-spec.yml`, `docs/data-model.md`.
- **Architectural Alignment (`docs/backend-standards.md`):** Follows resolved Point #1 (`RT-06`): `GET /alertas` and `GET /cola` are strictly read-only, while `ejecutar_evaluacion_temporal` persists alerts and escalations using `ahora_operativo` (`Reloj.ahora()`).
