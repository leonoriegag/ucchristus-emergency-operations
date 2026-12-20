# Tasks

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create feature branch `feature/hu-05-02-box-assignment-orchestration-backend` from `feature/hu-05-01-resilient-bed-connector-backend` (`main` is only the initial commit and does not contain HU-05-01) and verify `git branch --show-current` prints `feature/hu-05-02-box-assignment-orchestration-backend`.
- [x] 0.2 Verify `git status` shows no unrelated edits before any code or test changes.

## 1. Assignment use case (TDD)

- [x] 1.1 Add failing tests in `tests/unitarios/test_asignar_box.py` with `RepositorioEnMemoria`, a fake `ConectorCamas`, and `RelojFijo` for the behaviors in `specs/box-assignment-orchestration/spec.md`: omitted `paciente_id` claims only the first HU-02 episode; a named lower-priority patient is claimed; `BOX_ASIGNADO` is skipped automatically and a repeat returns the stored `box` with zero bed calls; no eligible episode raises `sin_elegible` with zero bed calls; unknown, not `EN_COLA`, and missing `triage_event_id` raise `paciente_desconocido` or `paciente_no_en_cola`; a fresh `EN_CURSO` lock raises `asignacion_en_curso`; a lock at least `ttl_seg` old reuses `clave` and continues `numero_intento`; success sets `BOX_ASIGNADO`, keeps `EN_COLA`, appends one `cambio_estado` (`tipo` `box`, `causa_tipo` `comando`, `causa_id` the `clave`), and does not move `reloj_de_dominio`; three `timeout` attempts set `PENDIENTE_DE_BOX`, one `pendiente_de_box:{paciente_id}:{episodio}` alert, and unchanged queue fields; a second exhaustion does not add another alert or `cambio_estado` row; `http_4xx` and `respuesta_invalida` stop at one attempt; leaving `EN_COLA` during the call sets `ANULADA` and leaves `paciente` unchanged; a different returned `box` keeps the stored label and writes one `inconsistencia_camas:{clave}:{box_devuelto}` alert; `conflicto_episodio` does not call the bed system. Verify `pytest tests/unitarios/test_asignar_box.py` fails before `asignar_box` exists. Do not `time.sleep` for 3–6 s.
- [x] 1.2 Add `reclamar_asignacion_box`, `actualizar_cierre_asignacion`, and `registrar_alerta` to `Repositorio` and `RepositorioEnMemoria` (`tests/dobles.py`), preserving `box`, `total_intentos`, and `ultimo_error` on reclaim and using insert-if-absent on `clave_dedup`. Verify the 1.1 tests still fail on missing use-case behavior, not on `AttributeError`. Verify `pytest tests/unitarios/test_puertos_y_dobles.py` passes.
- [x] 1.3 Implement `asignar_box` in `src/urgencia/aplicacion/asignar_box.py`: selection and claim inside one `ejecutar_en_transaccion` callback via `ordenar_cola` and `clave_asignacion_box`; `ejecutar_llamadas_asignacion_resiliente` only after that callback returns; close in a second transaction that re-reads the episode and calls `guardar_episodio` only for `estado_box` and `box`. Pass `Reloj` and `ttl_seg`. Do not call `actualizar_reloj_dominio`. Verify `pytest tests/unitarios/test_asignar_box.py` passes.

## 2. SQLite claim and close (TDD)

- [x] 2.1 Add failing tests in `tests/integracion/test_asignar_box_sqlite.py` on a temporary SQLite file: `reclamar_asignacion_box` refreshes `en_curso_desde` without resetting `total_intentos`; close writes `paciente.estado_box`, `paciente.box`, `cambio_estado`, and one alert in the same transaction; a forced close failure leaves prior `intento_asignacion` rows and the previous `estado_box`; `PENDIENTE_DE_BOX` stays `EN_COLA`; `conflicto_clave` returns that codigo with no bed call. Verify the tests fail before the SQLite methods exist.
- [x] 2.2 Implement the three new methods on `RepositorioSQLite` so nested writes join the open `BEGIN IMMEDIATE` transaction. Add no migration file. Verify `pytest tests/integracion/test_asignar_box_sqlite.py` passes and `PRAGMA user_version` is unchanged from `001_inicial.sql`.

## 3. HTTP route (TDD)

- [x] 3.1 Add failing `TestClient` tests in `tests/integracion/test_asignaciones_box_http.py` for `POST /asignaciones-box`: 201 `asignado`; 200 `pendiente_de_box` with `intentos` equal to `total_intentos`; 200 repeat of an assigned box and no extra bed call; 409 `sin_elegible`, `paciente_desconocido`, `paciente_no_en_cola`, and `episodio_ya_no_en_cola`; 422 `asignacion_en_curso` and blank `paciente_id` as `payload_invalido`; 400 for a non-object body; omitted body selects one episode only. Assert `GET /cola` and `POST /eventos` write no assignment rows as a side effect of those calls. Verify the tests fail while the route is absent.
- [x] 3.2 Add `src/urgencia/api/rutas/asignaciones.py`, register it in `src/urgencia/api/app.py`, map errors through `respuesta_error`, and pass `CAMAS_REINTENTOS_MAX` plus `ASIGNACION_EN_CURSO_TTL_SEG` (default 30) from `UrgenciaConfig`. Log one line per command with `operacion=asignar_box`, `paciente_id`, `clave`, `resultado`, `intentos`, and `duracion_ms`. Update `tests/integracion/test_smoke_arranque.py` so this route is no longer expected to be 404. Verify `pytest tests/integracion/test_asignaciones_box_http.py tests/integracion/test_smoke_arranque.py` passes.
- [x] 3.3 Update `docs/api-spec.yml` for `POST /asignaciones-box` so 409 includes `episodio_ya_no_en_cola` and the error codes from the spec. Verify the documented status codes match the tests in 3.2.

## 4. Review and Update Existing Unit Tests (MANDATORY)

- [x] 4.1 Review `tests/unitarios/test_asignacion_resiliente.py`, `tests/unitarios/test_puertos_y_dobles.py`, and `tests/integracion/test_smoke_arranque.py` for assumptions that the assignment route is absent or that `estado_box` never changes. Update only assertions that this change invalidates. Verify `pytest tests/unitarios/test_asignar_box.py tests/unitarios/test_asignacion_resiliente.py tests/unitarios/test_puertos_y_dobles.py tests/integracion/test_asignaciones_box_http.py` passes.

## 5. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 5.1 Capture a pre-test SQLite baseline when `data/urgencia.db` exists (`PRAGMA user_version`; row counts for `paciente`, `asignacion_box`, `intento_asignacion`, `cambio_estado`, `alerta`).
- [x] 5.2 Run `pytest tests/unitarios/test_asignar_box.py tests/integracion/test_asignar_box_sqlite.py tests/integracion/test_asignaciones_box_http.py tests/integracion/test_smoke_arranque.py`.
- [x] 5.3 Run full `pytest` and `ruff check .` and confirm zero failures and zero lint errors.
- [x] 5.4 Re-check the SQLite baseline from 5.1 and restore it if any value changed.
- [x] 5.5 Create `openspec/changes/hu-05-02-box-assignment-orchestration/specs/hu-05-02-box-assignment-orchestration/reports/YYYY-MM-DD-step-5-unit-test-and-db-verification.md` using the execution date. Include commands, pass/fail counts, runtime, and the pre/post database comparison.
- [x] 5.6 Mark this step complete only after tests pass, the database matches the baseline or was restored, and the report file exists.

## 6. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Start `python -m simulador_camas` on `127.0.0.1:8001` with `MODO_RAPIDO=true` and `urgencia` on `127.0.0.1:8000` with a temporary SQLite file. The agent must execute this; do not hand it to the user.
- [x] 6.2 With `curl`, exercise `POST /asignaciones-box`: success 201, same-patient repeat 200 without a second simulator `clave`, forced timeout or 503 ending in 200 `pendiente_de_box`, omitted body assigning one of two queued patients, unknown patient 409, blank `paciente_id` 422, and a non-object body 400. Use simulator `POST /control` instead of a real 6-second wait. Confirm `POST /eventos` still returns without waiting on the bed system.
- [x] 6.3 Record the curl commands and status codes in the step 5 report (or an addendum in that reports folder), stop both processes, and delete the temporary SQLite database.

## 7. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 7.1 Add `tests/extremo_a_extremo/` coverage for CA5 (two forced 503 responses, then one `box`, three attempts, one `clave`, patient still `EN_COLA`) and CA6 (forced delay above the timeout, three attempts, `pendiente_de_box`, one alert, patient still in queue). Use fast mode and `POST /control`. Verify those tests fail before the scenario is wired, then pass with the route from section 3.
- [x] 7.2 Run `pytest tests/extremo_a_extremo/` and confirm no regressions. The agent must execute this; do not hand it to the user.
- [x] 7.3 Document the E2E command, pass count, and CA5/CA6 result in the verification report.

## 8. Update Technical Documentation (MANDATORY)

- [x] 8.1 Update `docs/development_guide.md` so `POST /asignaciones-box` is described as implemented: one episode per command, HTTP outside the reserve and close transactions, and `ASIGNACION_EN_CURSO_TTL_SEG`. Verify the documented pytest paths exist.
- [x] 8.2 Update Open Point 2 in `docs/backend-standards.md`: the trigger is resolved as `POST /asignaciones-box` with automatic selection when `paciente_id` is omitted; background recovery stays open for HU-05-04B. Review `docs/data-model.md` and change it only if a field written by this change is missing or wrong.
- [x] 8.3 Re-read `docs/api-spec.yml` against section 3.3 and the curl results from 6.2. Verify status codes and the `AsignacionBoxResponse` fields still match.

## 9. Review follow-up

- [x] 9.1 Run `asignar_box` and `POST /eventos` processing through `asyncio.to_thread` after reading the request body, and prove `GET /salud` returns while a bed call is held.
- [x] 9.2 Add overlapping automatic SQLite claims, `paciente_id` tie-break through `asignar_box`, and a `GET /cola` table snapshot. Split `_cerrar` by outcome, drop the unreachable `error_interno` branch, and record that an unexpected connector exception leaves `EN_CURSO` for TTL reclaim.

## Workflow follow-up

- Apply this change only after a new request to implement it.
- Archive only after the mandatory reports, curl notes, E2E run, and documentation updates above are complete, and only when asked.
