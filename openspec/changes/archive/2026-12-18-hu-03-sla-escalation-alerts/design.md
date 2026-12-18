# Design

## Context

`RT-04` and `RT-06` already established the pure evaluation function `evaluar_estado_temporal` (`src/urgencia/dominio/evaluacion.py`), queue rules (`src/urgencia/dominio/reglas.py`), and the transactional use case `ejecutar_evaluacion_temporal` (`src/urgencia/aplicacion/evaluacion_temporal.py`). However, there is no `GET /alertas` endpoint yet, `ejecutar_evaluacion_temporal` lacks structured JSON logging for persisted SLA/escalation actions, and HU-03 acceptance/restart/boundary coverage (including CA2) is not yet consolidated. See `proposal.md` for motivation and scope.

## Goals / Non-Goals

**Goals:**
- Expose `GET /alertas` strictly read-only, matching `docs/api-spec.yml` (`tipo`, `paciente_id`, `desde`, `hasta`, `limit` -> `{"total": int, "alertas": [...]}`).
- Keep `dominio/` 100% pure (zero FastAPI, `sqlite3`, `httpx`, or wall-clock imports) behind `Repositorio` and `Reloj` ports in `src/urgencia/dominio/puertos.py`.
- Guarantee idempotent, restart-safe persistence of `tiempo_excedido` alerts and `escalamiento` transitions in a single SQLite transaction.
- Emit structured JSON logs when temporal evaluation persists alerts or escalations.

**Non-Goals:**
- Autonomous periodic background timer (`HU-09` will invoke `ejecutar_evaluacion_temporal`).
- `C3` saturation operational alerting rules (`HU-04`).
- External bed assignment, GUI, or authentication.

## Decisions

1. **Read-Only `GET /alertas` via Dedicated Query Use Case & Port Method**
   - **Decision:** Add `AlertaPersistida` (or reuse/extend domain read model with `id: int`) and `Repositorio.listar_alertas(tipo, paciente_id, desde, hasta, limit)` in `puertos.py`, orchestrated by `src/urgencia/aplicacion/consultar_alertas.py`, and exposed in `src/urgencia/api/rutas/alertas.py`.
   - **Rationale:** Preserves Clean/Hexagonal dependency rules (`api/` -> `aplicacion/` -> `dominio/puertos.py` <- `infraestructura/`) and keeps SQL filtering out of FastAPI routes.
   - **Alternative considered:** Querying `sqlite3` directly from the FastAPI route. Rejected because it violates `docs/backend-standards.md` layer boundaries and makes unit/API testing with repository doubles harder.

2. **Double-Layer Idempotency for `tiempo_excedido` and `escalamiento`**
   - **Decision:** Keep both pre-evaluation filtering (`listar_claves_alerta_excedido`, `ep.escalada_a is None`) in `ejecutar_evaluacion_temporal` and DB-level guards (`UNIQUE` constraint on `alerta.clave_dedup` + `UPDATE paciente SET escalada_a = ? WHERE paciente_id = ? AND episodio = ? AND escalada_a IS NULL` in `repositorio.py`).
   - **Rationale:** Guarantees that repeated cycles or service restarts against the same SQLite file never duplicate alerts or double-escalate, even under concurrent invocations.

3. **Structured Logging in `aplicacion/evaluacion_temporal.py`**
   - **Decision:** Log persisted `tiempo_excedido` alerts and `escalamiento` transitions at the application boundary using `infraestructura/registro.py` (or standard structured JSON logger) without polluting `dominio/evaluacion.py`.
   - **Rationale:** Keeps `dominio/` side-effect-free while satisfying `docs/backend-standards.md` observability requirements (`componente`, `operacion`, `paciente_id`, `resultado`).

4. **Timestamp Filter Validation on `GET /alertas`**
   - **Decision:** Validate `desde` and `hasta` query parameters in `YYYY-MM-DDTHH:MM` format (returning HTTP `422` via central error mapping on malformed values) and `limit` (`1..500`, default `100`) via FastAPI/Pydantic query constraints.
   - **Rationale:** Consistent with `GET /cola?referencia=...` validation and `docs/api-spec.yml`.

## Risks / Trade-offs

- **Risk:** `total` in `GET /alertas` vs `limit` pagination semantics -> **Mitigation:** Return `total` as the total matching count (or document clearly if `len(alertas)` when unpaginated; per `api-spec.yml`, `COUNT(*)` for matching filters + `LIMIT ?` for `alertas` is unambiguous and inexpensive in SQLite).
- **Risk:** Existing `repositorio.registrar_evaluacion_temporal` might not guard `escalada_a IS NULL` in SQL `WHERE` -> **Mitigation:** Inspect and verify `repositorio.py` during implementation and add integration tests simulating restart + re-evaluation.
