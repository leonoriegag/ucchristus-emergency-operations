# Proposal

## Why

Business rule `R7` (`HU-04` in `user-stories.md`) requires the Emergency Triage Service to detect when five or more waiting (`EN_COLA`) patients have an effective triage category of `C3` and emit at most one `saturacion` alert per rolling 60-minute window using the injectable operational clock (`ahora_operativo`). While `RT-06` and `HU-03` introduced the underlying `contar_c3_efectivos`, `evaluar_estado_temporal`, and `alerta` persistence primitives, `HU-04` has not yet been formally specified, wired to `UrgenciaConfig` (`SATURACION_UMBRAL_C3`, `SATURACION_VENTANA_MIN`), or verified end-to-end across threshold boundaries, category entry/exit (`C4 -> C3`, `C3 -> C2`, `inicio_atencion`/`alta`), 60-minute cooldown, restart idempotency, and `GET /alertas?tipo=saturacion`.

## What Changes

- Wire `UrgenciaConfig.SATURACION_UMBRAL_C3` (default `5`) and `UrgenciaConfig.SATURACION_VENTANA_MIN` (default `60`) cleanly into temporal evaluation invocation so saturation thresholds are configuration-driven rather than relying only on function defaults.
- Formalize and verify all `R7` / `HU-04` behavioral requirements:
  - Effective `C3` counting (`EN_COLA` only, including `C4 -> C3` escalations and excluding `C3 -> C2` escalations or non-`EN_COLA` episodes).
  - Exact threshold (`>= 5` emits, `< 5` does not).
  - Rolling 60-minute cooldown (`< 60` min suppressed, `>= 60` min re-emitted) evaluated on `ahora_operativo` (`Reloj.ahora()`) without requiring incoming events.
  - Restart-safe SQLite persistence and deduplication (`alerta.clave_dedup = "saturacion:{YYYY-MM-DDTHH:MM}"`, `paciente_id = NULL`, `episodio = NULL`, `datos_json = {"cantidad_c3": ..., "umbral": ...}`).
  - Read-only inspection via `GET /alertas?tipo=saturacion` without side effects.
- Add targeted unit, application, SQLite integration, and HTTP API tests covering every `HU-04` acceptance criterion.

### Out of Scope

- Graphical User Interface (GUI), real hospital bed system integration, and user authentication (per `05_urgencia/` and `docs/backend-standards.md`).
- Autonomous background scheduler loop (`HU-09`), batch JSONL loader (`HU-01-04`), and full-day `05_urgencia/ejemplos_aceptacion.json` saturation dataset verification (`HU-08-03`).

### Architectural Alignment Resolution

- **Temporal Evaluation & Read-Only `GET` (`docs/backend-standards.md`)**: Already resolved via `RT-06` and `HU-03`. `GET /alertas` and `GET /cola` remain strictly read-only; `saturacion` alerts are persisted only by `ejecutar_evaluacion_temporal` using `Reloj.ahora()`.

## Capabilities

### New Capabilities

- `c3-saturation-alerts`: Deterministic detection, rolling 60-minute cooldown, configuration wiring, and restart-safe persistence of `saturacion` alerts when effective `C3` episodes in `EN_COLA` reach the configured threshold.

### Modified Capabilities

<!-- None: `clock-and-temporal-evaluation` and `alerts-query` already cover clock separation and read-only `GET /alertas` filtering; `c3-saturation-alerts` owns the R7 saturation rules and boundaries. -->

## Impact

- **Configuration & Application**: `src/urgencia/config.py` (`SATURACION_UMBRAL_C3`, `SATURACION_VENTANA_MIN`), `src/urgencia/aplicacion/evaluacion_temporal.py` (`ejecutar_evaluacion_temporal`).
- **Domain & Persistence**: `src/urgencia/dominio/reglas.py` (`contar_c3_efectivos`), `src/urgencia/dominio/evaluacion.py` (`evaluar_estado_temporal`), `src/urgencia/infraestructura/persistencia/repositorio.py` (`obtener_ultima_saturacion_en`, `registrar_evaluacion_temporal`).
- **API**: `src/urgencia/api/rutas/alertas.py` (`GET /alertas?tipo=saturacion`).
- **Tests**: `tests/unitarios/test_reglas_y_evaluacion.py`, `tests/unitarios/test_evaluacion_temporal_app.py`, `tests/integracion/test_evaluacion_temporal_sqlite.py`, `tests/integracion/test_api_alertas.py`.
