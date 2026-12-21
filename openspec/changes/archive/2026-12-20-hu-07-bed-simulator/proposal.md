# Proposal

## Why

`05_urgencia/LEEME.txt` requires the team to simulate the fictional bed API in `05_urgencia/sistema_camas_simulado.md`, and the challenge delivery includes that simulator. The repository only boots an empty `simulador_camas` app: configuration exists, but `POST /asignar`, `GET /estado`, and `POST /control` do not. Without them, assignment, latency, failure, and idempotency cannot be tested against the real contract (HU-07, R5, R6, CA5, CA6).

## What Changes

- Implement the official bed contract in the existing `simulador_camas` process: `POST /asignar` returns `{"paciente_id", "box"}`, waits 0–6 seconds, fails with HTTP 503 about one time in five, and returns the same box for a repeated `clave`.
- Implement `GET /estado` as the list of successful assignments.
- Keep the already justified test controls: `SEMILLA`, `MODO_RAPIDO` (waits divided by 10), and `POST /control` for forced 503s and forced delay. These do not change the official success contract and `05_urgencia/sistema_camas_simulado.md` stays untouched.
- Resolve box capacity the way architecture decision D10 already does: a rotating pool of `CANTIDAD_BOXES` labels (default 8), no release operation, no exclusive occupancy, and no "no boxes available" error. A repeated box id is label reuse, not proof that a box was freed.
- Bind a `clave` before the success response sleeps, so a client timeout can still leave one observable assignment (late response). HTTP 503 does not bind a clave.
- Prove the contract through `simulador_camas` tests and one `ConectorCamasHTTP` call against the in-process simulator, not only mocks.

**Out of Scope:** Graphical user interface, a real hospital bed system, user authentication, retries, the 3-second connector timeout policy, `PENDIENTE_DE_BOX`, automatic box selection, late-response reconciliation inside `urgencia` (HU-05-01 through HU-05-04B), and any SQLite schema change.

**Architectural Alignment (`docs/backend-standards.md`):**
- **Point 2 (Box Assignment Trigger & Recovery, D7/D9 vs HU-05-02/HU-05-04B):** Remains open. This change only supplies the external bed contract. It does not choose manual versus automatic assignment, and it does not add background retry.
- **D10 (no simulator release):** Adopted. The simulator does not offer exclusive occupancy or a release endpoint.

## Capabilities

### New Capabilities
- `bed-simulator`: In-memory simulated bed system that assigns box labels, enforces `clave` idempotency, exposes `GET /estado`, and provides deterministic latency and failure controls without tracking patient clinical state.

### Modified Capabilities
<!-- None. `ports-and-adapters` already limits the bed port to POST /asignar and GET /estado and forbids a release operation. `project-bootstrap` already covers simulator startup, configuration, and `/docs`. Neither requirement changes. -->

## Impact

- **Code:** `src/simulador_camas/app.py`, new `src/simulador_camas/servicio.py`. Existing `SimuladorConfig` fields are reused. `src/urgencia/` and the `ConectorCamas` port stay unchanged.
- **Tests:** New `tests/simulador/` suite, plus one `tests/conector/` case that drives `ConectorCamasHTTP` against the simulator app.
- **API docs:** `docs/api-spec.yml` (422 for an invalid assign body, control-field semantics, pool wrap, no exhaustion error) and `docs/development_guide.md`. `docs/data-model.md` is unchanged because the simulator stores nothing in SQLite.
- **Dependencies:** None. RT-03 (`ConectorCamas`, `ConectorCamasHTTP`) is already present.
