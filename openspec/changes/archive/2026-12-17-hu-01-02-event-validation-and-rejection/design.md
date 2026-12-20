# Design

## Context

See [proposal.md](proposal.md) for motivation and scope. Currently, `dominio/estados.py` (`RT-04`) and `aplicacion/procesar_evento.py` + `api/rutas/eventos.py` (`HU-01-03`) already implement core parsing, `aplicar_evento`, and append-only auditing in `evento_recibido`. However, `POST /eventos` currently returns `200 OK` instead of `201 Created` on accepted events (diverging from `docs/api-spec.yml`), and `HU-01-02` requires explicit verification and hardening of all syntactic/semantic validation paths, rejection precedence, and batch error reporting.

## Goals / Non-Goals

**Goals:**
- Align `POST /eventos` accepted status code with `docs/api-spec.yml` (`201 Created`), keeping `200 OK` for identical duplicates, `400 Bad Request` for unparseable/unidentifiable payloads, and `422 Unprocessable Content` for semantic/event-level rejections.
- Ensure pure domain rules remain isolated in `dominio/estados.py` (`aplicar_evento`, `_validar_payload`) with zero infrastructure imports.
- Verify deterministic rejection precedence: format/identifier check (`400`) -> `event_id` deduplication (`200` / `422 duplicado_inconsistente`) -> `tipo`/`fecha_hora` parsing (`422 payload_invalido`) -> domain validation (`payload_invalido` -> `paciente_desconocido` -> `llegada_repetida` -> `tiempo_no_monotonico` -> `transicion_invalida`).
- Provide comprehensive TDD unit and integration tests covering all rejection codes, `CERRADO` re-entry, batch mixed payloads, and DB non-mutation (`paciente`, `cambio_estado`).

**Non-Goals:**
- Changing SQLite schema or adding new migrations (existing `001_inicial.sql` and `002_evento_recibido.sql` already support all required columns and constraints).
- Implementing `HU-01-01` advanced re-entry/temporal-clock refinements or `HU-05` bed-assignment orchestration.

## Decisions

1. **Keep Domain Validation Pure in `dominio/estados.py`**:
   - **Decision**: All state-machine and type-specific event rules (`categoria` 1..5 for `triage`, non-empty `box` for `inicio_atencion`, monotonicity, and valid transitions) stay in `dominio/estados.py`. Application layer (`procesar_evento.py`) only handles JSON/UTF-8 decoding, identifier extraction (`event_id`, `paciente_id`), `tipo`/`fecha_hora` parsing, deduplication, and transaction boundaries.
   - **Rationale**: Avoids duplicating domain rules in `api/` or `aplicacion/` (per `RT-04` and `docs/backend-standards.md`).
   - **Alternative considered**: Moving `categoria` and `box` checks into Pydantic request models on `POST /eventos`. Rejected because Pydantic validation errors on FastAPI routes bypass `evento_recibido` append-only auditing (`HU-01-03`).

2. **Return `201 Created` for Accepted `POST /eventos`**:
   - **Decision**: Update `_map_resultado_http` in `src/urgencia/api/rutas/eventos.py` to return `status.HTTP_201_CREATED` when `res.resultado is ResultadoRecepcion.ACEPTADO`.
   - **Rationale**: Matches `docs/api-spec.yml` (`POST /eventos` -> `'201': Event accepted and applied`). Any existing integration test expecting `200` on `POST /eventos` acceptance will be reviewed and updated in the mandatory test-review step.

3. **Keep `POST /eventos/lote` Sequential Per-Item Transactions**:
   - **Decision**: Each item in `LoteRequest.eventos` is passed to `procesar_evento_dict`, which audits and processes it in its own transaction, appending any rejected item (including `payload_invalido` for missing `paciente_id` or `event_id`) to `LoteResponse.rechazados`.
   - **Rationale**: Matches `docs/api-spec.yml` and preserves isolation between valid and invalid batch items.

## Risks / Trade-offs

- **[Risk]** Changing `POST /eventos` accepted status from `200` to `201` may break existing `HU-01-03` integration tests that asserted `== 200` -> **Mitigation**: Explicitly review and update `tests/integracion/test_api_eventos_auditoria.py` as part of the mandatory unit/integration test review step, and verify against `docs/api-spec.yml`.
- **[Risk]** `POST /eventos/lote` receives a non-dict item in `eventos` -> **Mitigation**: FastAPI/Pydantic validates `eventos: list[dict[str, Any]]` at the batch envelope level, while per-item missing fields are caught by `procesar_evento_dict` and reported in `rechazados`.
