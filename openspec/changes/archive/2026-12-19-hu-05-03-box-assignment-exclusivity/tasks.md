# Tasks

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create and switch to `feature/hu-05-03-box-assignment-exclusivity-backend` from `feature/hu-05-02-box-assignment-orchestration-backend` (`main` does not contain HU-05-02). Verify `git branch --show-current` prints `feature/hu-05-03-box-assignment-exclusivity-backend`.
- [x] 0.2 Verify `git status` does not stage `code-audit-report.md`. Leave that file out of this change.

## 1. Occupied-label close (TDD)

- [x] 1.1 Add failing tests in `tests/unitarios/test_asignar_box.py` using `RepositorioEnMemoria`, `ConectorCamasFalso`, and `RelojFijo`. Cover `specs/active-box-exclusivity/spec.md`: a null stored box plus a returned label already `BOX_ASIGNADO` to another episode returns `pendiente_de_box`, `ultimo_error` `box_ocupado`, null boxes, one `inconsistencia_camas:{clave}:box_ocupado:{box}` alert, an unchanged occupant, and no domain-clock write; a repeat reuses the `clave` and adds neither a second alert nor a `cambio_estado` row; a stored `BOX-3` with a later `BOX-1` that someone else holds stays `BOX_ASIGNADO` on `BOX-3`; a `PENDIENTE_DE_BOX` row with null `box` does not block another episode; an `ANULADA` row does not block another episode. Verify `pytest tests/unitarios/test_asignar_box.py` fails before the close branch exists. Do not `time.sleep` for 3–6 s.
- [x] 1.2 Add `buscar_box_activo(box)` to `Repositorio` and `RepositorioEnMemoria`. Make the in-memory `actualizar_cierre_asignacion` raise `ConflictoIntegridadError` when the update would create a second `BOX_ASIGNADO` row for the same non-null `box`. Verify `pytest tests/unitarios/test_puertos_y_dobles.py` passes and the 1.1 tests still fail on missing close behavior, not on `AttributeError`.
- [x] 1.3 In `src/urgencia/aplicacion/asignar_box.py`, call `buscar_box_activo` inside the close transaction before `_cerrar_exito` when the claimant's stored `box` is null. Add `_cerrar_box_ocupado`: `PENDIENTE_DE_BOX`, both box fields null, `ultimo_error` `box_ocupado`, alert `datos` keys `clave`, `box`, `paciente_id_ocupante`, `episodio_ocupante`. If the confirming close raises `ConflictoIntegridadError` for `asignacion_box.box`, roll that transaction back and write the same outcome in a second short transaction. Keep the bed call outside both transactions and do not mint a new `clave`. Verify `pytest tests/unitarios/test_asignar_box.py` passes.

## 2. SQLite active-label constraint (TDD)

- [x] 2.1 Add failing tests in `tests/integracion/test_asignar_box_sqlite.py` on a temporary database: two overlapping commands for different episodes whose connector returns `BOX-1` leave one `BOX_ASIGNADO` row and one `PENDIENTE_DE_BOX` / `box_ocupado` row and no HTTP 500; two overlapping commands for the same `paciente_id` leave one `asignacion_box` row with `clave` `box:{paciente_id}:{triage_event_id}`; a direct second `BOX_ASIGNADO` insert for `BOX-1` raises `sqlite3.IntegrityError`; after `BOX_ASIGNADO`, `alta` or `hospitalizacion` leaves that assignment row unchanged; after `CERRADO`, a new `llegada` and `triage` keep the old row, and the new episode gets `box_ocupado` for the old label or `BOX_ASIGNADO` for a free label with `clave` `box:{paciente_id}:{new_triage_event_id}`. Verify these tests fail before migration `003`.
- [x] 2.2 Add `src/urgencia/infraestructura/persistencia/migraciones/003_asignacion_box_box_activo.sql` with unique index `uq_asignacion_box_box_activo` on `asignacion_box(box)` where `estado = 'BOX_ASIGNADO'` and `box` is not null. Implement `buscar_box_activo` on `RepositorioSQLite` through the open transaction connection. Verify `pytest tests/integracion/test_asignar_box_sqlite.py` passes and `PRAGMA user_version` is 3.
- [x] 2.3 Update `docs/data-model.md` with the partial index and the rule that only `BOX_ASIGNADO` occupies a label. Verify the index name and `WHERE` clause match `003_asignacion_box_box_activo.sql`.

## 3. HTTP outcome and simulator wrap (TDD)

- [x] 3.1 Add failing `TestClient` tests in `tests/integracion/test_asignaciones_box_http.py`: `POST /asignaciones-box` returns HTTP 200 `pendiente_de_box` with `ultimo_error` `box_ocupado`, `box` null, and no occupant fields; `GET /alertas?tipo=inconsistencia_camas` returns `paciente_id_ocupante` and `episodio_ocupante`. Verify the tests fail before the response is asserted.
- [x] 3.2 Document `ultimo_error` `box_ocupado` on `POST /asignaciones-box` in `docs/api-spec.yml` without adding a status code. Verify the documented 200 body matches the test in 3.1.
- [x] 3.3 Extend `tests/simulador/test_servicio_camas.py` so that after `CANTIDAD_BOXES` successful new claves, the next new `clave` receives `BOX-1` while the first `clave` still returns `BOX-1`. Do not change `src/simulador_camas/`. Verify `pytest tests/simulador/test_servicio_camas.py` passes.

## 4. Review and Update Existing Unit Tests (MANDATORY)

- [x] 4.1 Review `tests/unitarios/test_asignar_box.py`, `tests/unitarios/test_asignacion_resiliente.py`, `tests/integracion/test_asignar_box_sqlite.py`, and `tests/integracion/test_asignaciones_box_http.py`. Keep the same-`clave` different-label case confirming the stored box, and update only assertions this change invalidates. Verify `pytest tests/unitarios/test_asignar_box.py tests/unitarios/test_asignacion_resiliente.py tests/integracion/test_asignar_box_sqlite.py tests/integracion/test_asignaciones_box_http.py` passes.

## 5. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 5.1 Capture a pre-test SQLite baseline when `data/urgencia.db` exists (`PRAGMA user_version`; row counts for `paciente`, `asignacion_box`, `intento_asignacion`, `cambio_estado`, `alerta`).
- [x] 5.2 Run `pytest tests/unitarios/test_asignar_box.py tests/integracion/test_asignar_box_sqlite.py tests/integracion/test_asignaciones_box_http.py tests/simulador/test_servicio_camas.py`.
- [x] 5.3 Run full `pytest` and `ruff check .` and confirm zero failures and zero lint errors.
- [x] 5.4 Re-check the SQLite baseline from 5.1 and restore it if any value changed.
- [x] 5.5 Create `openspec/changes/hu-05-03-box-assignment-exclusivity/specs/hu-05-03-box-assignment-exclusivity/reports/YYYY-MM-DD-step-5-unit-test-and-db-verification.md` using the execution date. Include commands, pass/fail counts, runtime, and the pre/post database comparison.
- [x] 5.6 Mark this step complete only after tests pass, the database matches the baseline or was restored, and the report file exists.

## 6. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Start `python -m simulador_camas` on `127.0.0.1:8001` with `MODO_RAPIDO=true` and `CANTIDAD_BOXES=1`, and start `urgencia` on `127.0.0.1:8000` with a temporary SQLite file. The agent must execute this; do not hand it to the user.
- [x] 6.2 With `curl`, put two triaged patients in `EN_COLA` and call `POST /asignaciones-box` for each. The first confirmed assignment is HTTP 201 with `BOX-1`. The second is HTTP 200 `pendiente_de_box`, `ultimo_error` `box_ocupado`, `box` null. `GET /alertas?tipo=inconsistencia_camas` shows the occupant, and the assignment body does not. Also repeat one assigned patient (HTTP 200 `asignado`, no second `clave`) and confirm `POST /eventos` still does not wait on the bed system. Use `POST /control` on the simulator instead of a real 6-second wait.
- [x] 6.3 Record the curl commands and status codes in the reports folder from 5.5, stop both processes, and delete the temporary SQLite database.

## 7. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 7.1 Add an end-to-end case under `tests/extremo_a_extremo/` with `CANTIDAD_BOXES=1`: the second episode that receives the still-held label stays `EN_COLA` / `PENDIENTE_DE_BOX` with `ultimo_error` `box_ocupado`, and the first episode remains the only `BOX_ASIGNADO` holder. Verify that test fails before the close branch, then passes. The agent must execute this; do not hand it to the user.
- [x] 7.2 Run `pytest tests/extremo_a_extremo/` and confirm CA5 and CA6 still pass. The agent must execute this; do not hand it to the user.
- [x] 7.3 Document the E2E command, pass count, and the occupied-label result in the verification report.

## 8. Update Technical Documentation (MANDATORY)

- [x] 8.1 Update `docs/development_guide.md` so `box_ocupado` is the close used when a returned label is already `BOX_ASIGNADO` to another episode, and state that pool wrap is not a release. Verify the documented pytest paths exist.
- [x] 8.2 Update `docs/backend-standards.md`: local exclusivity is the partial index; D10 still means the simulator does not release labels; Open Point 2 recovery stays open for HU-05-04B. Verify the same-`clave` different-label paragraph still says the stored box is kept.
- [x] 8.3 Re-read `docs/api-spec.yml` and `docs/data-model.md` against 2.3, 3.2, and the curl results from 6.2. Verify `ultimo_error` `box_ocupado` and `uq_asignacion_box_box_activo` match the code.

## Workflow follow-up

- Apply this change only after a new request to implement it.
- Archive only after the mandatory reports, curl notes, E2E run, and documentation updates above are complete, and only when asked.
