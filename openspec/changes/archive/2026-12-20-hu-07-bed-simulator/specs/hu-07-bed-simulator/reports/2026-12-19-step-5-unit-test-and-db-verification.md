# Step 5 Report - Unit Tests and Database Verification

- Date: 2026-12-19
- Change: hu-07-bed-simulator
- Agent: Grok 4.7

## Commands Executed

- `pytest tests/integracion/test_smoke_arranque.py tests/conector/test_conector_camas.py tests/simulador -q --tb=line`
- `pytest -q --tb=line`
- `ruff check .`
- `pytest tests/extremo_a_extremo/ -q --tb=line`
- `curl.exe` against `http://127.0.0.1:8001` and `http://127.0.0.1:8000/salud` (commands and bodies below)

## Unit Test Results

- Targeted tests (`tests/simulador/`, `tests/conector/test_conector_camas.py`, `tests/integracion/test_smoke_arranque.py`): 40 passed, 0 failed, 0 skipped. Runtime 1.82s.
- Full suite: 101 passed, 0 failed, 0 skipped. Runtime 2.70s.
- `ruff check .`: all checks passed.
- `pytest tests/extremo_a_extremo/`: 0 tests collected (exit code 5). This branch, created from `origin/main`, contains `tests/extremo_a_extremo/__init__.py` only. CA1–CA6 sources are not on this branch, so they were not executed.
- Notes: one existing Starlette deprecation warning from `fastapi.testclient`. No retries.

## Database State Verification

- Pre-test baseline:
  - `data/urgencia.db`: absent
  - Simulator database: none. Assignments are process memory only.
- Post-test validation:
  - `data/urgencia.db`: still absent
  - Temporary curl database `data/hu07-curl-urgencia.db`: created for `python -m urgencia servir`, then deleted together with its WAL/SHM files
- State restored: Yes
- Restoration actions: stopped both processes and removed `data/hu07-curl-urgencia.db` and the curl JSON bodies under `data/`.

## Manual curl (step 6)

Started `.venv\Scripts\python.exe -m simulador_camas` with `SEMILLA=42`, `MODO_RAPIDO=true`, `PROB_FALLO=0` on `127.0.0.1:8001`, and `.venv\Scripts\python.exe -m urgencia servir` with `URGENCIA_BD=data/hu07-curl-urgencia.db` on `127.0.0.1:8000`.

- `GET /salud` → HTTP 200 `{"estado":"ok","version_esquema":1,"ultimo_contacto_camas":null}`
- `GET /estado` → HTTP 200 `{"asignaciones":[]}`
- `POST /asignar` `{"paciente_id":"PAC-201","clave":"clave-a"}` → HTTP 200 `{"paciente_id":"PAC-201","box":"BOX-1"}`
- Repeat with `paciente_id` `PAC-999` → HTTP 200 `{"paciente_id":"PAC-201","box":"BOX-1"}`
- `GET /estado` → HTTP 200 one row for `clave-a` / `BOX-1`
- `POST /control` `{"fallos_consecutivos":1}` → HTTP 200 `{"fallos_consecutivos":1,"retardo_seg":null}`
- `POST /asignar` `{"paciente_id":"PAC-202","clave":"clave-b"}` → HTTP 503, and `GET /estado` still listed only `clave-a`
- `POST /asignar` `{"paciente_id":"PAC-203"}` → HTTP 422 `{"error":"solicitud_invalida"}`
- `POST /control` `{"retardo_seg":4}` → HTTP 200 `{"fallos_consecutivos":0,"retardo_seg":4.0}`
- `POST /asignar` `{"paciente_id":"PAC-204","clave":"clave-c"}` → HTTP 200 `{"paciente_id":"PAC-204","box":"BOX-2"}` in 0.407s (4 seconds divided by 10)

## Outcome

- Step 5 status: PASS
- Step 6 status: PASS
- Blocking issues: end-to-end sources for CA1–CA6 are not present on `origin/main`, so task 7.1 is not complete.
