# Step 5 Report - Unit Tests and Database Verification

- Date: 2026-12-19
- Change: hu-05-02-box-assignment-orchestration
- Agent: Grok 4.7

## Commands Executed

- `python -m pytest tests/unitarios/test_asignar_box.py tests/integracion/test_asignar_box_sqlite.py tests/integracion/test_asignaciones_box_http.py tests/integracion/test_smoke_arranque.py`
- `python -m pytest`
- `python -m ruff check .`

## Unit Test Results

- Targeted tests: 28 passed, 0 failed (`test_asignar_box.py`, `test_asignar_box_sqlite.py`, `test_asignaciones_box_http.py`, `test_smoke_arranque.py`, 4.06s)
- Full suite: 260 passed, 1 skipped, 0 failed
- Runtime: 12.06s for the full suite
- Ruff: all checks passed
- Notes: one Starlette deprecation warning from `fastapi.testclient`

## Database State Verification

- Pre-test baseline: `data/urgencia.db` does not exist, so there was no persistent row count to capture
- Post-test validation: `data/urgencia.db` still does not exist
- State restored: Yes
- Restoration actions: none required; tests use temporary SQLite files

## Outcome

- Step 5 status: PASS
- Blocking issues: none

## Step 6 — curl against live processes

Processes:

- `MODO_RAPIDO=true python -m simulador_camas` on `127.0.0.1:8001`
- `python -m urgencia servir --host 127.0.0.1 --port 8000` with `URGENCIA_BD=tmp-hu0502.db`, `URL_CAMAS=http://127.0.0.1:8001`, `EVALUACION_AUTONOMA_HABILITADA=false`

Payloads were ASCII files under `tmp-curl-hu0502/` and sent with `curl.exe --data-binary`.

| Call | HTTP | Body |
|---|---|---|
| `POST /eventos` llegada and triage for `PAC-HIGH` (`EV-H2`, category 2) and `PAC-201` (`EV-A2`, category 3) | 201 | accepted |
| `POST /asignaciones-box` `{}` | 201 | `{"estado":"asignado","paciente_id":"PAC-HIGH","clave":"box:PAC-HIGH:EV-H2","box":"BOX-1","intentos":1,"ultimo_error":null}` |
| `GET /estado` on the simulator, before and after repeating `PAC-HIGH` | 200 | one assignment, clave `box:PAC-HIGH:EV-H2` |
| `POST /asignaciones-box` `{"paciente_id":"PAC-HIGH"}` | 200 | same body as the 201 |
| `POST /control` `{"fallos_consecutivos":3}` | 200 | `{"fallos_consecutivos":3,"retardo_seg":null}` |
| `POST /asignaciones-box` `{"paciente_id":"PAC-201"}` | 200 | `{"estado":"pendiente_de_box","paciente_id":"PAC-201","clave":"box:PAC-201:EV-A2","box":null,"intentos":3,"ultimo_error":"http_503"}` |
| `POST /asignaciones-box` `{"paciente_id":"NOBODY"}` | 409 | `error.codigo` `paciente_desconocido` |
| `POST /asignaciones-box` `{"paciente_id":" "}` | 422 | `error.codigo` `payload_invalido` |
| `POST /asignaciones-box` `[]` | 400 | `error.codigo` `payload_invalido` |
| `POST /eventos` llegada `PAC-Z` | 201 | ingestion does not wait on the bed system |

SQLite after those calls: `PAC-HIGH` stayed `EN_COLA` / `BOX_ASIGNADO` / `BOX-1` with one `ok` attempt; `PAC-201` stayed `EN_COLA` / `PENDIENTE_DE_BOX` with three `http_503` attempts and one alert `pendiente_de_box:PAC-201:1`. The simulator stored only `box:PAC-HIGH:EV-H2`. A later repeat of `PAC-HIGH` was HTTP 200 and did not add a second clave. Both processes were stopped and `tmp-hu0502.db` plus `tmp-curl-hu0502/` were deleted.

## Step 7 — end-to-end

- Command: `python -m pytest tests/extremo_a_extremo/`
- Result: 3 passed, 0 failed, 10.86s (`test_ca2_escalamiento.py`, `test_ca5_ca6_asignacion_box.py`)
- CA5: `fallos_consecutivos=2` with `PROB_FALLO=0` returns HTTP 201, `intentos` 3, one simulator clave, patient stays `EN_COLA` with `BOX_ASIGNADO`
- CA6: `fallos_consecutivos=3` and `retardo_seg=3` in fast mode (0.3s sleep) with `CAMAS_TIMEOUT_SEG=0.2` returns HTTP 200 `pendiente_de_box`, `intentos` 3, `ultimo_error` `timeout`, one `pendiente_de_box` alert, patient stays in queue
- The route from section 3 was already mounted, so these tests were not collected against a missing route. The first run failed on simulator control: a random third 503, and a delay on a successful attempt stores the box before sleeping so the next call is idempotent. The control setup above then passed.
- Full suite after these tests: `python -m pytest` — 262 passed, 1 skipped, 33.92s. `python -m ruff check .` passed.
