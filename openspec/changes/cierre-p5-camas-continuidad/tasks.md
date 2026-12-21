# Tasks

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create feature branch `feature/cierre-p5-camas-continuidad-backend` from close HEAD `a2463e339b95536c3af455c213f720edcf6d112e` (do not merge `main`) and verify `git branch --show-current` prints `feature/cierre-p5-camas-continuidad-backend` and `git rev-parse HEAD` is `a2463e339b95536c3af455c213f720edcf6d112e` or a descendant that only adds this change.
- [x] 0.2 Confirm `code-audit-report.md` remains a local working-tree file, unstaged unless the user later asks otherwise, and is not overwritten, discarded, or added to this change's commits.

## 1. HU-05-04A — Continuity during bed unavailability (TDD)

- [x] 1.1 Add a failing integration or E2E test (prefer `tests/integracion/` or `tests/extremo_a_extremo/`, do not copy CA6) that points `URL_CAMAS` at a closed port, ingests `llegada` + `triage` via `POST /eventos` (HTTP 201), then `GET /cola` (HTTP 200) while beds are down; verify `pytest` on that file fails only if ingest/queue currently call camas, otherwise record that the test is the required proof and keep it.
- [x] 1.2 Extend that test so `POST /asignaciones-box` for the same patient returns HTTP 200 `pendiente_de_box`, `box` null, three attempts, `evento_recibido` rows stay `aceptado`, the episode stays `EN_COLA` with `estado_box` `PENDIENTE_DE_BOX`, one `pendiente_de_box` alert exists, and a second waiting patient is unchanged; verify with `pytest` on the new file.
- [x] 1.3 If 1.1 or 1.2 fail against production code, apply the smallest fix that restores D7 (no bed calls from ingest/queue) and pending close without a worker; verify the new tests pass. If they already pass, do not change production assignment/ingest code.

## 2. HU-05-04B reduced — Later-command recovery after last-attempt timeout (TDD)

- [x] 2.1 Add a failing-then-passing E2E test (new test in `tests/extremo_a_extremo/`, do not modify CA5/CA6 assertions) that starts the fast-mode simulator, sets `fallos_consecutivos` 2 and `retardo_seg` so the /10 wait exceeds `CAMAS_TIMEOUT_SEG`, runs `POST /asignaciones-box` once, and asserts HTTP 200 `pendiente_de_box`, simulator `GET /estado` lists the `clave` once, local `box` is null, and exactly one `pendiente_de_box` alert; verify with `pytest` on that test (HU-05-04B is not done until 2.2 also passes).
- [x] 2.2 In the same test, send a second `POST /asignaciones-box` for that `paciente_id` and assert `estado` `asignado`, the same `box` as `GET /estado`, still one simulator row, still one pending alert, and that `urgencia` did not need `GET /estado` to recover; verify `pytest` passes. Do not add a worker, scheduler, or `consultar_estado` call in `asignar_box`.
- [x] 2.3 If 2.1 or 2.2 fail, change only the assignment close/retry path so the next command with the same `clave` confirms the stored box; verify both new tests pass. If they already pass, leave production recovery code unchanged.

## 3. Review and Update Existing Unit Tests (MANDATORY)

- [x] 3.1 Review `tests/extremo_a_extremo/test_ca5_ca6_asignacion_box.py`, `tests/integracion/test_asignar_box_sqlite.py`, `tests/integracion/test_asignaciones_box_http.py`, `tests/unitarios/test_asignar_box.py`, `tests/conector/test_conector_camas.py`, and `tests/simulador/` for compatibility; verify `pytest tests/unitarios/test_asignar_box.py tests/integracion/test_asignar_box_sqlite.py tests/integracion/test_asignaciones_box_http.py tests/extremo_a_extremo/test_ca5_ca6_asignacion_box.py` still passes and CA5/CA6 are not duplicated.

## 4. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 4.1 Capture a pre-test SQLite baseline when `data/urgencia.db` exists (`PRAGMA user_version` and row counts for `paciente`, `evento_recibido`, `asignacion_box`, `intento_asignacion`, `alerta`, `cambio_estado`).
- [x] 4.2 Run targeted pytest for the new continuity and recovery tests plus `tests/unitarios/test_asignar_box.py tests/integracion/test_asignar_box_sqlite.py tests/simulador/` and verify they pass.
- [x] 4.3 Run `pytest` and `ruff check .` and verify zero failures and zero lint errors.
- [x] 4.4 Re-check the SQLite baseline from 4.1 and restore it if any value changed.
- [x] 4.5 Create `openspec/changes/cierre-p5-camas-continuidad/specs/cierre-p5-camas-continuidad/reports/YYYY-MM-DD-step-4-unit-test-and-db-verification.md` with commands, results, and database comparison.
- [x] 4.6 Mark this step complete only after the tests pass, the database matches the baseline, and the report file exists.

## 5. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 5.1 Start `python -m simulador_camas` on `127.0.0.1:8001` with `MODO_RAPIDO=true` and start `urgencia` against a temporary SQLite file; the agent must execute this. Do not touch `code-audit-report.md`.
- [x] 5.2 With `curl`, ingest `llegada` and `triage`, query `GET /cola`, then stop or block the simulator and repeat ingest + `GET /cola` + `POST /asignaciones-box`, verifying HTTP 201/200, `pendiente_de_box`, and that accepted events remain. Restart the simulator, send a second `POST /asignaciones-box` if a `clave` was bound, and record responses.
- [x] 5.3 Append the `curl` commands and responses to the step 4 report, stop both processes, and delete the temporary `urgencia` database.

## 6. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Run `pytest tests/extremo_a_extremo/` (covers current CA2, CA5, CA6 plus the new Group 1 tests). GUI/Playwright does not apply. Record pass/fail in the step 4 report. This does **not** close HU-07 task 7.1 (dataset, CA1–CA4, and out-of-order remain Group 2).
- [x] 6.2 Run `pytest tests/simulador/ tests/conector/test_conector_camas.py` and verify the official contract (assign, estado, 503, same `clave`, seed, fast mode, control) still holds without adding simulator features.

## 7. Update Technical Documentation (MANDATORY)

- [x] 7.1 Update `docs/backend-standards.md` point 2 so recovery is **resolved** as a later `POST /asignaciones-box` with the stored `clave`, with no worker, scheduler, or `GET /estado` reconciliation in `urgencia`; verify the paragraph names HU-05-04A / reduced HU-05-04B.
- [x] 7.2 Update `docs/development_guide.md` with the last-attempt late-success window, how to run the new tests, and HU-07 characterization (official `POST /asignar` / `GET /estado` vs extensions `POST /control`, `SEMILLA`, `MODO_RAPIDO`, `CANTIDAD_BOXES`, wrap ≠ release, 503 does not bind). Leave `docs/data-model.md` and `docs/api-spec.yml` unchanged unless a contract actually changed. Do not create README root (Group 3). Do not document `cargar` (Group 2).
- [x] 7.3 Confirm `docs/api-spec.yml` still matches `pendiente_de_box` / `asignado` responses used in the new tests; change it only if a status or field differed in implementation.

## 8. Adversarial follow-up (spec + tests + docs)

- [x] 8.1 Keep the delta specs aligned: `inicio_atencion` after pending (non-empty `box` → `EN_ATENCION`, no bed call); Group 1 does not release an external `clave` after eligibility loss. Do not archive `hu-07-bed-simulator`.
- [x] 8.2 Extend `tests/integracion/test_continuidad_camas_caidas.py` so ingest/`GET /cola` assert zero `ConectorCamasHTTP.asignar_box` / `consultar_estado` calls, pending close still records three attempts, and a later `inicio_atencion` with `box` is HTTP 201 `EN_ATENCION`, prior rows stay `aceptado`, the episode leaves the queue, a later assignment is ineligible, and bed methods are not called for that event; verify `pytest` on that file.
- [x] 8.3 Assert `intentos == 3` on the first command in `tests/extremo_a_extremo/test_recuperacion_pendiente_respuesta_tardia.py`; verify `pytest` on that file.
- [x] 8.4 Update `docs/development_guide.md` and `docs/backend-standards.md` so HU-07 7.1 stays open, the pending-window orphan `clave` is documented as Group 1 non-goal, `cargar` is marked not implemented, and `tests/extremo_a_extremo/` is not described as the full dataset/CA suite. Do not edit `code-audit-report.md`.
- [x] 8.5 Run `pytest tests/integracion/test_continuidad_camas_caidas.py tests/extremo_a_extremo/test_recuperacion_pendiente_respuesta_tardia.py` then `pytest` and `ruff check .`; append results to the step-4 report. Confirm `data/urgencia.db` is still absent.

## 9. Adversarial gaps (proposal + CLI docs)

- [x] 9.1 Reword `proposal.md` so this change characterizes the existing simulator and does **not** claim to close HU-07 task 7.1 or archive `hu-07-bed-simulator`.
- [x] 9.2 Align the eligibility-loss requirement with the outage scenario (no stored external `clave`; bound-then-abandoned claves stay out of Group 1).
- [x] 9.3 Mark `python -m urgencia cola` as not implemented in `docs/development_guide.md` (use `GET /cola`). Do not edit `code-audit-report.md`. Do not commit that file with this change.

## Workflow follow-up

- Do not Apply Groups 2 or 3 in this change.
- Do not run Verify, Code Auditing, Adversarial Review, Archive, or Commit until the user asks.
- Do not archive `hu-07-bed-simulator` in this change; task 7.1 stays open until Group 2 dataset/CA evidence.
- Groups 2 (`cierre-p5-reproduccion-aceptacion`) and 3 (`cierre-p5-entrega-readme`) remain uncreated until authorized.
