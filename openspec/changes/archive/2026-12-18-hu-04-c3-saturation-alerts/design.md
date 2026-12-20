# Design

## Context

See `proposal.md` for motivation and `specs/c3-saturation-alerts/spec.md` for normative behavior.

The project already provides:
- Pure domain saturation helpers in `src/urgencia/dominio/reglas.py` (`contar_c3_efectivos`) and `src/urgencia/dominio/evaluacion.py` (`evaluar_estado_temporal`).
- Application use case `ejecutar_evaluacion_temporal` in `src/urgencia/aplicacion/evaluacion_temporal.py`.
- SQLite persistence in `src/urgencia/infraestructura/persistencia/repositorio.py` (`obtener_ultima_saturacion_en`, `registrar_evaluacion_temporal`, `alerta.clave_dedup` unique constraint).
- Configuration settings `SATURACION_UMBRAL_C3` and `SATURACION_VENTANA_MIN` in `src/urgencia/config.py`.
- Read-only `GET /alertas` route in `src/urgencia/api/rutas/alertas.py`.

## Goals / Non-Goals

**Goals:**
- Ensure `UrgenciaConfig` saturation settings (`SATURACION_UMBRAL_C3`, `SATURACION_VENTANA_MIN`) are cleanly usable by `ejecutar_evaluacion_temporal` without leaking infrastructure/config dependencies into `dominio/`.
- Verify all `HU-04` / `R7` edge cases through TDD unit, application, SQLite integration, and API tests: exact threshold, `C4 -> C3` entry, `C3 -> C2` and `inicio_atencion`/`alta` exit, 59 vs. 60 min rolling cooldown, clock advance without incoming events, restart idempotency, and `GET /alertas?tipo=saturacion`.

**Non-Goals:**
- Changing the `alerta` SQLite schema (already supports `tipo = 'saturacion'`, nullable `paciente_id`/`episodio`, `clave_dedup`, and `datos_json`).
- Implementing the periodic background scheduler (`HU-09`) or batch JSONL dataset runner (`HU-01-04` / `HU-08-03`).

## Decisions

1. **Keep `dominio/` pure and pass saturation parameters explicitly**
   - `evaluar_estado_temporal` and `ejecutar_evaluacion_temporal` already accept `umbral_saturacion_c3: int = 5` and `ventana_saturacion_min: int = 60` as explicit parameters, keeping `dominio/` and `aplicacion/` decoupled from `pydantic-settings`.
   - *Alternative considered*: Importing `UrgenciaConfig` inside `aplicacion/evaluacion_temporal.py`. Rejected to keep use cases easily testable with plain primitives; callers with `UrgenciaConfig` pass `umbral_saturacion_c3=config.SATURACION_UMBRAL_C3, ventana_saturacion_min=config.SATURACION_VENTANA_MIN`.
   - *Small improvement*: Verify whether a lightweight helper or test coverage for non-default `SATURACION_UMBRAL_C3` / `SATURACION_VENTANA_MIN` values is needed in `ejecutar_evaluacion_temporal` and `UrgenciaConfig`.

2. **Evaluate saturation after escalations within the same `evaluar_estado_temporal` pass**
   - Because `evaluar_estado_temporal` applies `C4 -> C3` and `C3 -> C2` escalations first and then calls `contar_c3_efectivos(episodios_actualizados, referencia, tiempos_objetivo)`, a `C4` episode crossing `2 * 120` min at `ahora_operativo` is immediately counted as `C3` in the same cycle without needing a second pass or a new event.
   - *Alternative considered*: Running saturation counting before escalations. Rejected because it would delay saturation detection by one evaluation cycle when an escalation pushes `C3` to `5`.

3. **Rolling cooldown via `ultima_saturacion_en` + DB `clave_dedup`**
   - `RepositorioSQLite.obtener_ultima_saturacion_en()` queries `MAX`/`ORDER BY emitida_en DESC, id DESC LIMIT 1` for `tipo = 'saturacion'`, enforcing `(referencia - ultima_saturacion_en) >= timedelta(minutes=ventana_saturacion_min)`.
   - `alerta.clave_dedup = f"saturacion:{ref_iso}"` with `INSERT OR IGNORE` / unique index provides an additional DB-level idempotency guard if the same minute is evaluated twice.

## Risks / Trade-offs

- **[Risk] Saturation depends on periodic invocation of `ejecutar_evaluacion_temporal` when no events arrive** → Mitigated in `HU-04` via injectable `Reloj` tests proving event-independent evaluation; autonomous periodic scheduling in the live FastAPI process will be completed in `HU-09`.
- **[Risk] Custom `SATURACION_UMBRAL_C3` or `SATURACION_VENTANA_MIN` ignored if caller omits kwargs** → Mitigated by adding explicit tests passing `UrgenciaConfig` values into `ejecutar_evaluacion_temporal` and documenting the wiring in `docs/backend-standards.md`.
