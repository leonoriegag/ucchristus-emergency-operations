# Tasks

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create feature branch `feature/hu-05-01-resilient-bed-connector-backend` from the current default branch and verify `git branch --show-current` prints `feature/hu-05-01-resilient-bed-connector-backend`.
- [x] 0.2 Verify `git status` is clean of unrelated edits before any code or test changes.

## 1. Application retry policy (TDD)

- [x] 1.1 Add failing unit tests in `tests/unitarios/test_asignacion_resiliente.py` using `ConectorCamasFalso`, `RepositorioEnMemoria`, and `RelojFijo` for: immediate `ok` (one call); `timeout` then `ok`; `error_conexion` then `ok`; two `http_503` then `ok` with the same `clave`; three `timeout` exhausting `reintentos_max=2`; three `http_5xx`; `http_4xx` with no second call; `respuesta_invalida` with no retry; `timeout` then `http_4xx` (two calls); `reintentos_max=0` with a 503; HTTP not invoked inside `ejecutar_en_transaccion`; episode row unchanged and `asignacion_box.box` null on success. Verify `pytest tests/unitarios/test_asignacion_resiliente.py` fails before the use case exists. Do not `time.sleep` for 3–6 s.
- [x] 1.2 Extend `Repositorio` / `RepositorioEnMemoria` with `asegurar_asignacion_box`, `registrar_intento_asignacion`, and `listar_intentos_asignacion`, including an in-transaction flag for the 1.1 spy. Verify the new tests still fail on missing use-case behavior, not on `AttributeError` for missing port methods.
- [x] 1.3 Implement `ejecutar_llamadas_asignacion_resiliente` in `src/urgencia/aplicacion/asignacion_camas.py` (retryable: `timeout`, `error_conexion`, `http_503`, `http_5xx`; stop on `ok`, `http_4xx`, `respuesta_invalida`; no backoff; `reintentos_max` argument). Verify `pytest tests/unitarios/test_asignacion_resiliente.py tests/unitarios/test_puertos_y_dobles.py` passes.

## 2. SQLite attempt persistence (TDD)

- [x] 2.1 Add failing integration tests in `tests/integracion/test_asignacion_resiliente_sqlite.py` that insert a `paciente` fixture, run the use case against `RepositorioSQLite` + `ConectorCamasFalso`, and assert contiguous `intento_asignacion.numero_intento`, FK to `asignacion_box`, `total_intentos`, `ultimo_error`, parent `EN_CURSO` with null `box`, and a missing-`paciente` error that does not leak `sqlite3`. Verify the tests fail before adapter methods exist.
- [x] 2.2 Implement the new methods on `RepositorioSQLite` with short `BEGIN IMMEDIATE` writes only around DB I/O (never around `asignar_box`). Verify `pytest tests/integracion/test_asignacion_resiliente_sqlite.py` passes and no migration file is added.

## 3. HTTP transport retries without adapter loop (TDD)

- [x] 3.1 Add failing tests (new file `tests/conector/test_asignacion_resiliente_http.py` or extend `tests/conector/`) that drive the use case through `ConectorCamasHTTP` + `httpx.MockTransport` for scripted 503-then-200, `ReadTimeout`, `ConnectError`, and 4xx-no-retry, asserting POST count and identical `clave` JSON. Verify they fail if retries are missing. Keep `ConectorCamasHTTP.asignar_box` as one POST.
- [x] 3.2 Make the 3.1 tests pass without adding a retry loop to `conector_http.py`. Verify `pytest tests/conector/test_conector_camas.py tests/conector/test_asignacion_resiliente_http.py` (or the chosen path) passes and existing single-attempt adapter tests still pass.

## 4. Review and Update Existing Unit Tests (MANDATORY)

- [x] 4.1 Review `tests/conector/test_conector_camas.py`, `tests/unitarios/test_puertos_y_dobles.py`, and `tests/dobles.py` for stale assumptions (adapter retries, missing port methods) and update doubles/snapshots as needed. Verify `pytest tests/conector/test_conector_camas.py tests/unitarios/test_puertos_y_dobles.py tests/unitarios/test_asignacion_resiliente.py` passes.

## 5. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 5.1 Capture a pre-test SQLite baseline when `data/urgencia.db` exists (`PRAGMA user_version`; row counts for `asignacion_box`, `intento_asignacion`, `paciente`).
- [x] 5.2 Run targeted `pytest tests/unitarios/test_asignacion_resiliente.py tests/integracion/test_asignacion_resiliente_sqlite.py tests/conector/`.
- [x] 5.3 Run full `pytest` and `ruff check .` and confirm zero failures and zero lint errors.
- [x] 5.4 Re-check the SQLite baseline from 5.1 and restore it if any value changed.
- [x] 5.5 Create `openspec/changes/hu-05-01-resilient-bed-connector/specs/hu-05-01-resilient-bed-connector/reports/YYYY-MM-DD-step-5-unit-test-and-db-verification.md` with commands, results, and database comparison (use the execution date).
- [x] 5.6 Mark this step complete only after tests pass, the database matches the baseline, and the report file exists.

## 6. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Start `python -m simulador_camas` on `127.0.0.1:8001` (`MODO_RAPIDO=true`) and `urgencia` on a temporary SQLite file. The agent must execute this; do not hand it to the user.
- [x] 6.2 With `curl`, verify `POST http://127.0.0.1:8001/asignar` success and same-`clave` replay; `GET /salud` on `urgencia` returns 200; `POST /asignaciones-box` remains unimplemented (HTTP 404). Do not add the assignment route. Do not sleep a real 6 s wait.
- [x] 6.3 Record curl commands and responses in the step 5 report (or an addendum in the same reports folder), stop both processes, and delete the temporary SQLite database.

## 7. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 7.1 Run `pytest tests/extremo_a_extremo/` and confirm no regressions. Do not add full CA5/CA6 E2E (that waits on `HU-05-02`).
- [x] 7.2 Document E2E outcomes in the verification report.

## 8. Update Technical Documentation (MANDATORY)

- [x] 8.1 Update `docs/development_guide.md` so retries are described as application-owned (`CAMAS_REINTENTOS_MAX`, same `clave`, attempts in `intento_asignacion`, HTTP outside write transactions). Verify the connector test commands in that guide still match the suite.
- [x] 8.2 Review `docs/backend-standards.md`, `docs/data-model.md`, and `docs/api-spec.yml`: keep `POST /asignaciones-box` as future `HU-05-02`; do not claim adapter-level retries. Update only if a discrepancy with this change exists.

## 9. Adversarial follow-up: integrity, append-only audit, TX guard (TDD)

- [x] 9.1 Add failing tests for: a second command on the same `clave` continues `numero_intento` and increments `total_intentos`; unique `(paciente_id, episodio)` with a different `clave` raises `conflicto_episodio` (SQLite + in-memory); missing patient remains `paciente_desconocido`; invoking the use case inside `ejecutar_en_transaccion` raises `transaccion_abierta` with zero HTTP calls; persist failure after a retryable HTTP attempt sends no further requests; `reintentos_max < 0` raises `ValueError`; `TestClient` `POST /asignaciones-box` returns 404. Verify the new tests fail before production code changes.
- [x] 9.2 Implement classified integrity mapping on `ConflictoIntegridadError`, append-only `numero_intento`, `total_intentos = total_intentos + 1`, `Repositorio.en_transaccion`, and in-TX rejection (`transaccion_abierta`). Keep `ConectorCamasHTTP` as a single POST. Verify `pytest tests/unitarios/test_asignacion_resiliente.py tests/integracion/test_asignacion_resiliente_sqlite.py tests/unitarios/test_puertos_y_dobles.py tests/integracion/test_smoke_arranque.py` passes.

## 10. Review and Update Existing Unit Tests (MANDATORY)

- [x] 10.1 Update `tests/dobles.py` and protocol stubs so unique-episode and `en_transaccion` match SQLite. Verify `pytest tests/unitarios/test_asignacion_resiliente.py tests/unitarios/test_puertos_y_dobles.py` passes.

## 11. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 11.1 Capture a pre-test SQLite baseline when `data/urgencia.db` exists (`PRAGMA user_version`; row counts for `asignacion_box`, `intento_asignacion`, `paciente`).
- [x] 11.2 Run targeted `pytest tests/unitarios/test_asignacion_resiliente.py tests/integracion/test_asignacion_resiliente_sqlite.py tests/conector/ tests/integracion/test_smoke_arranque.py`.
- [x] 11.3 Run full `pytest` and `ruff check .` and confirm zero failures and zero lint errors.
- [x] 11.4 Re-check the SQLite baseline from 11.1 and restore it if any value changed.
- [x] 11.5 Create `openspec/changes/hu-05-01-resilient-bed-connector/specs/hu-05-01-resilient-bed-connector/reports/YYYY-MM-DD-step-11-unit-test-and-db-verification.md` with commands, results, and database comparison (use the execution date).
- [x] 11.6 Mark this step complete only after tests pass, the database matches the baseline, and the report file exists.

## 12. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 12.1 Start `python -m simulador_camas` on `127.0.0.1:8001` (`MODO_RAPIDO=true`) and `urgencia` on a temporary SQLite file. The agent must execute this; do not hand it to the user.
- [x] 12.2 With `curl`, verify `POST http://127.0.0.1:8001/asignar` success and same-`clave` replay; `GET /salud` on `urgencia` returns 200; `POST /asignaciones-box` remains unimplemented (HTTP 404). Do not add the assignment route. Do not sleep a real 6 s wait.
- [x] 12.3 Record curl commands and responses in the step 11 report (or an addendum in the same reports folder), stop both processes, and delete the temporary SQLite database.

## 13. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 13.1 Run `pytest tests/extremo_a_extremo/` and confirm no regressions. Do not add full CA5/CA6 E2E (that waits on `HU-05-02`).
- [x] 13.2 Document E2E outcomes in the verification report.

## 14. Update Technical Documentation (MANDATORY)

- [x] 14.1 Update `docs/data-model.md` so `intento_asignacion.numero_intento` is monotonic per `clave` (not capped at 3) and `total_intentos` is a cumulative count. Update `docs/development_guide.md` / `docs/backend-standards.md` for classified integrity codes, append-only attempts, and `transaccion_abierta`. Do not add `POST /asignaciones-box`.

## 15. Adversarial follow-up: clave identity and scoped integrity mapping (TDD)

- [x] 15.1 Add failing tests for: same `clave` with a different `paciente_id` or `episodio` raises `conflicto_clave` with zero HTTP (in-memory + SQLite); persisting an `intento_asignacion` without a parent does not map to `paciente_desconocido`. Verify the tests fail before production code changes.
- [x] 15.2 Implement identity check on `clave` reuse and classify assignment integrity only inside `asegurar_asignacion_box`. Verify `pytest tests/unitarios/test_asignacion_resiliente.py tests/integracion/test_asignacion_resiliente_sqlite.py` passes.

## 16. Review and Update Existing Unit Tests (MANDATORY)

- [x] 16.1 Align `tests/dobles.py` clave-identity with SQLite. Verify `pytest tests/unitarios/test_asignacion_resiliente.py tests/unitarios/test_puertos_y_dobles.py` passes.

## 17. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 17.1 Capture a pre-test SQLite baseline when `data/urgencia.db` exists (`PRAGMA user_version`; row counts for `asignacion_box`, `intento_asignacion`, `paciente`).
- [x] 17.2 Run targeted `pytest tests/unitarios/test_asignacion_resiliente.py tests/integracion/test_asignacion_resiliente_sqlite.py tests/conector/`.
- [x] 17.3 Run full `pytest` and `ruff check .` and confirm zero failures and zero lint errors.
- [x] 17.4 Re-check the SQLite baseline from 17.1 and restore it if any value changed.
- [x] 17.5 Create `openspec/changes/hu-05-01-resilient-bed-connector/specs/hu-05-01-resilient-bed-connector/reports/YYYY-MM-DD-step-17-unit-test-and-db-verification.md` with commands, results, and database comparison (use the execution date).
- [x] 17.6 Mark this step complete only after tests pass, the database matches the baseline, and the report file exists.

## 18. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 18.1 Start `python -m simulador_camas` on `127.0.0.1:8001` (`MODO_RAPIDO=true`) and `urgencia` on a temporary SQLite file. The agent must execute this; do not hand it to the user.
- [x] 18.2 With `curl`, verify `POST http://127.0.0.1:8001/asignar` success and same-`clave` replay; `GET /salud` on `urgencia` returns 200; `POST /asignaciones-box` remains unimplemented (HTTP 404). Do not add the assignment route. Do not sleep a real 6 s wait.
- [x] 18.3 Record curl commands and responses in the step 17 report, stop both processes, and delete the temporary SQLite database.

## 19. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 19.1 Run `pytest tests/extremo_a_extremo/` and confirm no regressions. Do not add full CA5/CA6 E2E (that waits on `HU-05-02`).
- [x] 19.2 Document E2E outcomes in the verification report.

## 20. Update Technical Documentation (MANDATORY)

- [x] 20.1 Document `conflicto_clave` and assignment-scoped integrity mapping in `docs/development_guide.md` and `docs/backend-standards.md`.

## Workflow follow-up

- Run `/adversarial-review` before archiving the OpenSpec change.
- Run `/openspec-archive-change` once all tasks and review findings are resolved, then `/commit` on the feature branch.
