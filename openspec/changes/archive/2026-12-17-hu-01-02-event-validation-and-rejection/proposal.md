# Proposal

## Why

`HU-01-02` ("Validar eventos y rechazar transiciones inválidas") requires the Emergency Triage Service (`urgencia`) to validate incoming event formats, required fields, timestamp monotonicity, and state-machine transitions before mutating any episode state, returning stable `motivo_codigo` values and distinguishing malformed payloads (`400`) from structurally valid but semantically rejected events (`422`). While `RT-04` and `HU-01-03` established the pure domain state machine and append-only reception auditing, we need a dedicated verification and hardening pass to close contract alignment gaps (such as `201` vs `200` on accepted `POST /eventos`, batch item format validation in `POST /eventos/lote`, and edge-case payload checks) and provide complete test coverage for every rejection code.

## What Changes

- **Event Validation & Rejection Hardening (`HU-01-02`)**:
  - Align `POST /eventos` HTTP status codes with `docs/api-spec.yml` (`201 Created` on accepted events, `200 OK` on identical duplicates, `400 Bad Request` on malformed JSON or missing `event_id`/`paciente_id`, `422 Unprocessable Content` on semantic or type-specific payload rejections).
  - Verify and harden payload validation in `aplicacion/procesar_evento.py` and `dominio/estados.py` for all `motivo_codigo` cases: `payload_invalido`, `paciente_desconocido`, `llegada_repetida`, `tiempo_no_monotonico`, and `transicion_invalida` (in addition to `duplicado_inconsistente`).
  - Ensure `POST /eventos/lote` handles batch items missing `event_id` or `paciente_id` cleanly by auditing them and reporting them in `LoteResponse.rechazados` with `motivo_codigo = "payload_invalido"` without halting the batch.
  - Guarantee that no rejection ever mutates `paciente` or `cambio_estado`, while always persisting the `evento_recibido` audit record.
  - Add comprehensive unit and integration tests covering every rejection code, precedence rule, `CERRADO` re-entry vs non-`llegada` rejection, and HTTP response mapping.
- **Out of Scope**:
  - Graphical User Interface (GUI), real hospital bed system integration, and user authentication remain out of scope per `docs/backend-standards.md` and `05_urgencia/`.
  - Episode processing enhancements beyond validation/rejection (e.g., `HU-01-01` re-entry edge cases or `HU-05` bed assignment orchestration) remain in their respective stories.
- **Architectural Alignment**:
  - Confirms alignment point #3 in `docs/backend-standards.md` (resolved in `HU-01-03`): unparseable payloads and payloads missing `event_id`/`paciente_id` are audited in `evento_recibido` before returning `400`.
  - Resolves `docs/api-spec.yml` vs `src/urgencia/api/rutas/eventos.py` status code alignment (`201` on `POST /eventos` accepted events).

## Capabilities

### New Capabilities
- `event-validation-and-rejection`: End-to-end syntactic and semantic event validation, deterministic rejection precedence, HTTP `400`/`422` response mapping, and episode non-mutation guarantees for `POST /eventos` and `POST /eventos/lote`.

### Modified Capabilities
<!-- No existing spec requirements are modified; pure-domain-state-machine and received-event-audit remain intact. -->

## Impact

- **API Layer**: `src/urgencia/api/rutas/eventos.py` (status code `201` for accepted `POST /eventos`, batch error handling).
- **Application Layer**: `src/urgencia/aplicacion/procesar_evento.py` (validation & rejection flow).
- **Domain Layer**: `src/urgencia/dominio/estados.py` (verify `_validar_payload` and `aplicar_evento` edge cases without adding infrastructure dependencies).
- **Tests**: `tests/unitarios/` and `tests/integracion/` (comprehensive TDD tests for all rejection codes and HTTP contracts).
- **Docs**: `docs/api-spec.yml` / `docs/data-model.md` verified in sync.
