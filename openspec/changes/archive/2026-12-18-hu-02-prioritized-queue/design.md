# Design

## Context

See `proposal.md` for motivation and scope. The domain core (`src/urgencia/dominio/reglas.py`) already implements `ordenar_cola`, `calcular_categoria_efectiva`, and `TiemposObjetivo`, and `RepositorioSQLite` already provides `listar_episodios_en_cola()` and `obtener_reloj_dominio()`. What is missing is the application use case (`consultar_cola`) and the `GET /cola` HTTP adapter aligned with `docs/api-spec.yml`.

## Goals / Non-Goals

**Goals:**
- Expose `GET /cola` with optional `referencia` query parameter (`YYYY-MM-DDTHH:MM`).
- Keep `dominio/` completely untouched and pure (no FastAPI, SQLite, or wall-clock imports).
- Guarantee `GET /cola` is strictly read-only (no write transactions, no alert/escalation persistence).
- Return the exact `ColaResponse` / `ColaItem` schema defined in `docs/api-spec.yml`.

**Non-Goals:**
- Persisting `tiempo_excedido` or `escalamiento` during `GET /cola` (handled by `ejecutar_evaluacion_temporal` / `HU-09`).
- Adding CLI `cola` subcommand unless explicitly scoped (can be added cleanly in `HU-01-04` or as a thin wrapper).
- Pagination or filtering parameters on `GET /cola` (not in `docs/api-spec.yml`).

## Decisions

1. **Enrich `ColaItem` in the application layer without altering `EntradaCola` in `dominio/`:**
   - `ordenar_cola` returns `EntradaCola` without `triage_en` and `tiempo_objetivo_min`, whereas `docs/api-spec.yml` (`ColaItem`) requires both fields.
   - *Choice:* In `src/urgencia/aplicacion/consultar_cola.py`, build a lookup `(ep.paciente_id, ep.episodio) -> ep` from `listar_episodios_en_cola()` and construct `ItemColaDetalle` combining `EntradaCola` with `ep.triage_en.strftime("%Y-%m-%dT%H:%M")` and `tiempos_objetivo.para_categoria(entrada.categoria_base)`.
   - *Alternative rejected:* Modifying `EntradaCola` in `dominio/modelos.py` would require updating existing domain unit tests unnecessarily.

2. **Reference time parsing & `referencia_pasada` validation in `consultar_cola`:**
   - *Choice:* Parse `referencia` in `consultar_cola` using strict `YYYY-MM-DDTHH:MM` (16-char naive local format, matching `procesar_evento.py` timestamp rules), raising typed application exceptions `ErrorReferenciaInvalida` (HTTP `422`) and `ErrorReferenciaPasada` (HTTP `422`, `codigo="referencia_pasada"`). When `referencia` is `None`, compute `max(ahora_operativo, reloj_de_dominio)` truncated to minute precision (`second=0, microsecond=0`) if `reloj_de_dominio` is set, else `ahora_operativo`.
   - *Alternative rejected:* Validating only in FastAPI query schema would prevent CLI or direct application callers from getting consistent validation.

3. **Target wait-times mapping from `UrgenciaConfig`:**
   - *Choice:* Convert `config.tiempos_objetivo` (`dict[str, int]`, e.g. `{"1": 0, "2": 10, ...}` or `{"C1": 0, ...}`) into `TiemposObjetivo` via a small helper in `consultar_cola.py` (stripping optional `"C"` prefix and parsing `int`).
   - *Alternative rejected:* Hardcoding `{1: 0, 2: 10, ...}` in the route would ignore `RUTA_TIEMPOS_OBJETIVO`.

## Risks / Trade-offs

- **Risk:** `UrgenciaConfig.tiempos_objetivo` keys might be `"1".."5"` or `"C1".."C5"` depending on `tiempos_objetivo.json` format. → **Mitigation:** Support both `"1"` and `"C1"` key formats when building `TiemposObjetivo`.
- **Risk:** `Reloj.ahora()` may include seconds/microseconds whereas `referencia` contract uses `YYYY-MM-DDTHH:MM`. → **Mitigation:** Format `referencia` output as `%Y-%m-%dT%H:%M` and compare `referencia < reloj_de_dominio` consistently.
