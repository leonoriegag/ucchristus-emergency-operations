# Proposal

## Why

Challenge rules R5, R6, CA5, and CA6 already have an assignment command, retries, a durable `PENDIENTE_DE_BOX` close, and a bed simulator, but the close path is not proven when the bed system is unreachable and when the last attempt of a command times out after the simulator has already bound the `clave`. HU-05-04A, reduced HU-05-04B, and HU-07 evidence are the remaining Group 1 gaps; Groups 2 and 3 (dataset CLI, CA suite, README) stay out of this change.

## What Changes

- Prove that `POST /eventos` and `GET /cola` keep working when the bed system does not answer, that a failed assignment does not roll back accepted events, and that the affected episode stays `PENDIENTE_DE_BOX` with one `pendiente_de_box` alert (HU-05-04A, R6).
- Prove that a later `POST /asignaciones-box` recovers a pending episode with the same `clave`, including the last-attempt late-success window: the simulator stores the box before sleeping, the client times out on the last retry, local state stays pending, then the next command confirms that same box without a second external assignment or a second pending alert (HU-05-04B reduced). Recovery is that later command, not a worker, scheduler, or `GET /estado` inside `urgencia`.
- Characterize the existing simulator with current tests and docs (`POST /asignar`, `GET /estado`, latency, HTTP 503, same `clave` same box, `SEMILLA`, `MODO_RAPIDO`, `POST /control`). Do not add release, a second simulator, or a new contract. Do **not** close HU-07 task 7.1 (dataset / CA1–CA4 / out-of-order remain Group 2); do not archive `hu-07-bed-simulator` in this change.
- Resolve backend-standards open point 2 for **recovery**: no background recovery; a later assignment command with the stored `clave` is sufficient.

Traceability: `user-stories.md` HU-05-04A, HU-05-04B, HU-07; original R5, R6, CA5, CA6; `05_urgencia/sistema_camas_simulado.md`.

## Capabilities

### New Capabilities

None. Continuity and later-command recovery belong on the existing assignment, ingestion, and queue capabilities. Simulator contract requirements already live in the unarchived `hu-07-bed-simulator` change (`bed-simulator`); this change must not duplicate that capability.

### Modified Capabilities

- `box-assignment-orchestration`: Continuity of assignment close when the bed system is down; later-command recovery of `PENDIENTE_DE_BOX` with the same `clave`; last-attempt timeout after external bind; no worker and no application-side `GET /estado` reconciliation.
- `valid-event-processing`: Event ingestion remains available and transactional while the bed system is unreachable; accepted events are not reversed by a later failed assignment.
- `prioritized-queue-query`: `GET /cola` remains a successful read-only query while the bed system is unreachable and still lists pending episodes.

## Impact

- **Code (expected, Apply later):** Tests first. Production code only if a test proves ingest, queue, pending close, or later-command recovery does not already match these requirements. Likely files if a gap appears: `src/urgencia/aplicacion/asignar_box.py`, `src/urgencia/aplicacion/procesar_evento.py`, `src/urgencia/api/rutas/eventos.py`, `src/urgencia/api/rutas/cola.py`. No schema change expected.
- **Tests:** New integration/E2E cases for bed outage continuity and pending → success after last-attempt timeout. Reuse `tests/extremo_a_extremo/test_ca5_ca6_asignacion_box.py` (CA5, CA6), `tests/integracion/test_asignar_box_sqlite.py`, `tests/integracion/test_asignaciones_box_http.py`, `tests/simulador/`, `tests/conector/test_conector_camas.py`. Do not duplicate CA5/CA6 or rewrite simulator tests.
- **Docs:** `docs/development_guide.md` and `docs/backend-standards.md` (point 2 recovery). `docs/api-spec.yml` and `docs/data-model.md` only if a contract actually changes (not expected). Do not edit `code-audit-report.md`.
- **Out of scope:** GUI, real bed system, authentication (`05_urgencia/`, `user-stories.md`). Worker, bed-assignment scheduler, circuit breaker, `GET /estado` reconciliation in `urgencia`, box release, second simulator, `GET /registro`, `GET /pacientes/{id}`, `GET /metricas`, JSONL CLI, dataset oracle, CA1–CA4 consolidation, README root (Groups 2–3). Groups 2 and 3 OpenSpec changes are not created here.
- **Git:** Planning and later Apply stay on a branch from close HEAD `a2463e339b95536c3af455c213f720edcf6d112e`; do not merge `main`. Preserve the local `code-audit-report.md` working-tree change.
