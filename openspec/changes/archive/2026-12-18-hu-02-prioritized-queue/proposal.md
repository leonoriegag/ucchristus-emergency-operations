# Proposal

## Why

Supervisors currently have no application query or HTTP endpoint to inspect the prioritized emergency waiting queue (`GET /cola`) after events are ingested. Implementing `HU-02` exposes deterministic queue prioritization, effective category escalation projection, and wait-time SLA visibility (`R2`, `R3`, `R4`, `CA1`, `CA2`) in a strictly read-only query.

## What Changes

- Add the `consultar_cola` application use case in `src/urgencia/aplicacion/consultar_cola.py` that loads `EN_COLA` episodes and `reloj_de_dominio`, resolves the effective `referencia` timestamp, projects priority ordering via `ordenar_cola`, and enriches items with `triage_en` and `tiempo_objetivo_min` without mutating state.
- Add `GET /cola` endpoint in `src/urgencia/api/rutas/cola.py` and register it in `src/urgencia/api/app.py`, returning `ColaResponse` (`ColaItem` list) on HTTP `200` and `ErrorResponse` (`referencia_pasada` / `payload_invalido`) on HTTP `422`.
- Add `ColaItem` and `ColaResponse` Pydantic v2 schemas in `src/urgencia/api/esquemas.py` aligned with `docs/api-spec.yml`.
- Resolve architectural alignment point #1 from `docs/backend-standards.md` (`D6` vs `RT-06`/`HU-02`): `GET /cola` is strictly read-only, computes escalation and SLA projections in memory at `referencia` (`max(Reloj.ahora(), reloj_de_dominio)` when omitted), and never writes alerts, escalations, or clock updates.
- **Out of scope** (per `05_urgencia/` and `user-stories.md`): Graphical User Interface (GUI), real hospital bed system integration, user authentication, and background periodic temporal evaluation (`HU-09`, which persists alerts/escalations separately).

## Capabilities

### New Capabilities
- `prioritized-queue-query`: Read-only prioritized waiting queue query (`consultar_cola` and `GET /cola`) with deterministic reference-time resolution, `referencia_pasada` validation, SLA/escalation projection, and `ColaResponse` contract compliance.

### Modified Capabilities
<!-- None: pure-domain-state-machine and clock-and-temporal-evaluation requirements remain unchanged. -->

## Impact

- **Application layer**: New `src/urgencia/aplicacion/consultar_cola.py`.
- **API layer**: New `src/urgencia/api/rutas/cola.py`; updates to `src/urgencia/api/esquemas.py` and `src/urgencia/api/app.py`.
- **Domain & Persistence layers**: Reuses existing `urgencia.dominio.reglas.ordenar_cola`, `TiemposObjetivo`, `Repositorio.listar_episodios_en_cola`, `Repositorio.obtener_reloj_dominio`, and `Reloj.ahora()` with no schema or domain changes.
- **Tests**: New unit tests (`tests/unitarios/test_consultar_cola.py`) and integration tests (`tests/integracion/test_api_cola.py`), plus E2E verification (`tests/extremo_a_extremo/`).
