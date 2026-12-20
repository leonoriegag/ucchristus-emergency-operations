# Step 11 Report - Unit Tests and Database Verification

- Date: 2026-12-19
- Change: hu-05-01-resilient-bed-connector
- Agent: Cursor Grok 4.6

## Commands Executed
- `python -c` SQLite baseline check on `data/urgencia.db`
- `python -m pytest tests/unitarios/test_asignacion_resiliente.py tests/integracion/test_asignacion_resiliente_sqlite.py tests/conector/ tests/integracion/test_smoke_arranque.py -q`
- `python -m pytest -q --tb=line`
- `python -m ruff check .`
- `python -m pytest tests/extremo_a_extremo/ -q --tb=short`

## Unit Test Results
- Targeted tests: 44 passed, 0 failed, 0 skipped
- Full/required suite: 234 passed, 1 skipped, 0 failed (runtime ~8.64s)
- Ruff: all checks passed
- Notes: Starlette/httpx TestClient deprecation warning from FastAPI. `test_should_expose_autonomous_evaluation_defaults_in_config` fails if `EVALUACION_AUTONOMA_HABILITADA` is left `false` in the process environment (unrelated to this change; cleared before the full suite).

## Database State Verification
- Pre-test baseline:
  - `data/urgencia.db`: not present
- Post-test validation:
  - `data/urgencia.db`: still not present (tests used tmp_path)
- State restored: Yes (no persistent DB to restore)
- Restoration actions (if any): none

## Manual curl (Step 12)

Servers: `PYTHONPATH=src`, simulator `MODO_RAPIDO=true PROB_FALLO=0 LATENCIA_MAX_SEG=0` on `127.0.0.1:8001`; `urgencia servir` with `URGENCIA_BD` temp file and `EVALUACION_AUTONOMA_HABILITADA=false` on `127.0.0.1:8000`.

```text
POST http://127.0.0.1:8001/asignar
{"paciente_id":"PAC-201","box":"BOX-1"}
HTTP 200

POST http://127.0.0.1:8001/asignar (same clave)
{"paciente_id":"PAC-201","box":"BOX-1"}
HTTP 200

GET http://127.0.0.1:8000/salud
{"estado":"ok","version_esquema":2,"ultimo_contacto_camas":null}
HTTP 200

POST http://127.0.0.1:8000/asignaciones-box
{"detail":"Not Found"}
HTTP 404
```

Processes stopped; temp SQLite file deleted.

## E2E (Step 13)

- Command: `python -m pytest tests/extremo_a_extremo/ -q --tb=short`
- Result: 1 passed, 0 failed (runtime ~1.42s). No CA5/CA6 E2E added.

## Outcome
- Step 11 status: PASS
- Blocking issues: none
