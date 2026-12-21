# Design

## Context

See `proposal.md` for motivation. Spec deltas: `specs/box-assignment-orchestration/spec.md`, `specs/valid-event-processing/spec.md`, `specs/prioritized-queue-query/spec.md`.

Observed baseline (close HEAD `a2463e3`):

- `POST /eventos` and `POST /eventos/lote` call `procesar_evento_*` only. They never hold `ConectorCamas`.
- `GET /cola` is read-only and does not call the bed system.
- `POST /asignaciones-box` uses three phases: reserve transaction, `ejecutar_llamadas_asignacion_resiliente` outside the write lock, close transaction. Eligible states include `PENDIENTE_DE_BOX`. The `clave` is `box:{paciente_id}:{triage_event_id}`.
- `pendiente_de_box` alerts use `INSERT OR IGNORE` on `clave_dedup` `pendiente_de_box:{paciente_id}:{episodio}`.
- `ConectorCamasHTTP.consultar_estado` exists; `asignar_box` does not call it.
- Simulator (`ServicioCamas`) stores a successful `clave` **before** sleep; HTTP 503 does not bind. `POST /control` can force consecutive 503s and a delay. Stored claves ignore control and return with zero wait.
- Existing proof: CA5/CA6 in `tests/extremo_a_extremo/test_ca5_ca6_asignacion_box.py` (CA6 forces **three failures**, so the simulator never binds). Simulator contract tests live in `tests/simulador/` and `tests/conector/test_conector_camas.py`. OpenSpec change `hu-07-bed-simulator` remains unarchived; task 7.1 is the only open HU-07 task.
- `docs/backend-standards.md` point 2 still lists background recovery of `PENDIENTE_DE_BOX` as open.

This change is primarily **tests, evidence, and documentation**. Production code changes only if a new test fails against the baseline.

## Goals / Non-Goals

**Goals:**

- Demonstrate ingest + queue + durable pending close while the bed process is down (HU-05-04A).
- Demonstrate pending → success after a last-attempt timeout that still bound the `clave` (HU-05-04B reduced). Treat that test as the close gate for recovery; do not mark HU-05-04B done without it.
- Characterize the existing simulator (HU-07) with existing tests plus `pytest tests/extremo_a_extremo/` (HU-07 task 7.1), and document extensions/limits.
- Keep bed HTTP outside SQLite write transactions. Keep `dominio/` pure. Use injectable clocks only for operational metadata already owned by assignment (not R7 replay — Group 2).

**Non-Goals:**

- Worker, scheduler, circuit breaker, or `GET /estado` inside `urgencia`.
- JSONL CLI, dataset oracle, CA1–CA4 relocation, README root (Groups 2–3).
- New simulator operations, box release, second simulator.
- Merging `main`, editing `code-audit-report.md`, or archiving `hu-07-bed-simulator` / `hu-09-autonomous-temporal-evaluation` in this change (archive of HU-07 may follow after 7.1 evidence, as a separate process step, without new code).
- Duplicating the `bed-simulator` capability spec that still lives under `openspec/changes/hu-07-bed-simulator/`.

## Decisions

1. **Tests first; code only on failure.** New tests target HTTP and SQLite outcomes. If they pass on the current tree, Apply updates docs and records evidence only.
   - Alternative: rewrite assignment to add a recovery service. Rejected — D7 and the existing later command already reuse the `clave`.

2. **Bed outage test uses a refused connection, not `POST /control`.** Point `URL_CAMAS` at `127.0.0.1` with no listener (or stop the simulator after ingest). Expected: `POST /eventos` 201, `GET /cola` 200 with the patient still queued, `POST /asignaciones-box` HTTP 200 `pendiente_de_box` after three `error_conexion`/`timeout` attempts. Reuse CA6 for delay-with-process-up; do not copy it.
   - Alternative: mock `ConectorCamas` only. Rejected for the continuity E2E — R6 is about the live HTTP path. Unit/integration doubles remain valid for retry classification (already in HU-05-01).

3. **Last-attempt late success uses the real simulator controls.** `fallos_consecutivos=2`, `retardo_seg` such that fast-mode wait exceeds `CAMAS_TIMEOUT_SEG`, `CAMAS_REINTENTOS_MAX=2`. Attempts 1–2 fail without binding (503 planned, client times out during sleep). Attempt 3 binds then times out. Command 1: `pendiente_de_box`, one alert. Probe **simulator** `GET /estado` from the test (not from `urgencia`). Command 2: same `paciente_id`, `asignado`, same `box`, still one `GET /estado` row and one pending alert. Count `POST /asignar` only.
   - Alternative: call `consultar_estado` from `asignar_box` after exhaustion. Rejected — extra round-trip, not required by R5/R6, user-approved omission.
   - Alternative: recover inside the same command after the last timeout. Rejected — the client already exhausted retries; R5 caps attempts at 1+2. The next command is the recovery.

4. **HU-07 close is evidence, not a new contract.** Run `pytest tests/simulador/ tests/conector/test_conector_camas.py tests/extremo_a_extremo/` and document in `docs/development_guide.md`: official operations vs extensions (`POST /control`, `SEMILLA`, `MODO_RAPIDO`, `CANTIDAD_BOXES`, wrap ≠ release, 503 does not bind, store-before-sleep). Do not add a second `bed-simulator` spec delta.
   - Alternative: copy HU-07 requirements into this change. Rejected — duplicate source of truth while `hu-07-bed-simulator` is still open.

5. **Git.** Apply creates `feature/cierre-p5-camas-continuidad-backend` from `a2463e339b95536c3af455c213f720edcf6d112e`. Do not merge `main`. Leave `code-audit-report.md` unstaged and untouched.

6. **Architectural alignment.** Point 2 recovery: **resolved** as later `POST /asignaciones-box` with the stored `clave`. Point 2 trigger remains HU-05-02. Occupied-label recovery without a later command stays out of scope (HU-05-03 already closes `box_ocupado` as pending).

## Risks / Trade-offs

- [Risk] Between command 1 timeout and command 2, local state is pending while the simulator already holds a box. → Mitigation: accepted R6 window. Document in development_guide. Next command confirms the same `clave`. If the episode leaves `EN_COLA` in that window, Group 1 does not release the external row.
- [Risk] Fast-mode delay vs timeout is timing-sensitive. → Mitigation: set `retardo_seg` well above `CAMAS_TIMEOUT_SEG` after the /10 split (same pattern as current CA6: delay 3, fast mode 0.3 s, timeout 0.2 s). Do not sleep a real 6 s.
- [Risk] `ASIGNACION_EN_CURSO_TTL_SEG` blocks command 2 if command 1 crashed mid-call. → Mitigation: tests complete close to `PENDIENTE_DE_BOX` (not `EN_CURSO`). Abandoned `EN_CURSO` remains the existing 30 s reclaim rule; this change does not add a worker.
- [Risk] New tests fail and expose a real close bug (for example last timeout with `exito=False` discarding a box the simulator stored). → Mitigation: smallest close-path fix that still uses the next command; still no `GET /estado` in `urgencia`.
- [Risk] Running HU-07 7.1 executes current E2E (CA2, CA5, CA6 only; no dataset yet). → Mitigation: that is enough for Group 1. Dataset/CA suite is Group 2; do not add those tests here.

## Migration Plan

No schema migration. Rollback is reverting tests/docs (and any emergency close-path fix). No data backfill.

## Open Questions

None that affect this change. R7 replay semantics and `python -m urgencia cargar` belong to Group 2.
