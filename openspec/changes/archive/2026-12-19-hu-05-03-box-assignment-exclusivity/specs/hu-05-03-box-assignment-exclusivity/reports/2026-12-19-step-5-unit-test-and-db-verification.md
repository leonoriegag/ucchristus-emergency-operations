# Step 5 Report - Unit Tests and Database Verification

- Date: 2026-12-19
- Change: hu-05-03-box-assignment-exclusivity
- Agent: Cursor Grok 4.7

## Commands Executed

- `pytest tests/unitarios/test_asignar_box.py tests/integracion/test_asignar_box_sqlite.py tests/integracion/test_asignaciones_box_http.py tests/simulador/test_servicio_camas.py -q --tb=line`
- `pytest -q --tb=line`
- `ruff check .`

## Unit Test Results

- Targeted tests: 55 passed, 0 failed, 0 skipped. Runtime: 4.21s
- Full suite: 279 passed, 0 failed, 1 skipped. Runtime: 24.15s
- Ruff: all checks passed
- Notes: one Starlette deprecation warning from FastAPI TestClient. End-to-end CA5 emitted websockets deprecation warnings and passed.

## Database State Verification

- Pre-test baseline: `data/urgencia.db` does not exist. No `PRAGMA user_version` or row counts to capture.
- Post-test validation: `data/urgencia.db` still does not exist. Tests use temporary SQLite files.
- State restored: Yes
- Restoration actions: none required

## Outcome

- Step 5 status: PASS
- Blocking issues: none

## Step 6 curl (agent-executed)

Services: `python -m simulador_camas` on `127.0.0.1:8001` with `MODO_RAPIDO=true`, `CANTIDAD_BOXES=1`, `PROB_FALLO=0`, `SEMILLA=1`, `LATENCIA_MAX_SEG=0`. `python -m urgencia servir --host 127.0.0.1 --port 8000` with `URGENCIA_BD` set to a temporary file and `URL_CAMAS=http://127.0.0.1:8001`. Both processes were stopped and the temporary database was deleted.

| Call | HTTP | Result |
|---|---|---|
| `POST /control` `{"fallos_consecutivos":0,"retardo_seg":0}` | 200 | control accepted |
| `POST /eventos` llegada + triage for `PAC-A` and `PAC-B` | 201 | both `EN_COLA` |
| `POST /asignaciones-box` `{"paciente_id":"PAC-A"}` | 201 | `asignado`, `box` `BOX-1`, `clave` `box:PAC-A:EV-A` |
| `POST /asignaciones-box` `{"paciente_id":"PAC-B"}` | 200 | `pendiente_de_box`, `box` null, `ultimo_error` `box_ocupado`, no occupant fields |
| `GET /alertas?tipo=inconsistencia_camas` | 200 | one alert, `paciente_id_ocupante` `PAC-A`, `episodio_ocupante` `1` |
| Repeat `POST /asignaciones-box` for `PAC-A` | 200 | `asignado`, same `clave` `box:PAC-A:EV-A`, `BOX-1` |
| `GET /estado` | 200 | both claves stored by the simulator on `BOX-1`; the service did not confirm the second |
| `POST /eventos` llegada `PAC-C` | 201 | 0.026s, did not wait on the bed system |

## Step 7 end-to-end

Command: `pytest tests/extremo_a_extremo/ -q --tb=short`

Result: 4 passed in 17.11s. `test_should_leave_second_episode_pending_when_pool_has_one_box` confirms HTTP 200 `pendiente_de_box` with `ultimo_error` `box_ocupado` and `box` null for the second episode when `CANTIDAD_BOXES=1`. CA5 and CA6 still pass. The failing-first run for this close was the unit suite: those tests failed with `asignado` != `pendiente_de_box`, then with `ConflictoIntegridadError` on `asignacion_box.box`, until `_cerrar_box_ocupado` existed. The end-to-end case was added after that branch and passes on the first run here.
