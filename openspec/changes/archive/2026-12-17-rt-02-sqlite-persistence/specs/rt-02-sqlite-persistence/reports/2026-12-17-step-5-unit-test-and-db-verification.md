# Step 5 Report - Unit Tests and Database Verification

- Date: 2026-12-17
- Change: `rt-02-sqlite-persistence`
- Agent: Antigravity

## Commands Executed
- `.venv\Scripts\python.exe -m pytest tests/integracion/test_persistencia_migraciones.py tests/integracion/test_smoke_arranque.py`
- `.venv\Scripts\python.exe -m pytest --cov=src --cov-report=term-missing`
- `.venv\Scripts\python.exe -m ruff check .`
- `.venv\Scripts\python.exe -m ruff format --check .`
- `curl.exe -s -w "\nHTTP_CODE:%{http_code}" http://127.0.0.1:8013/salud` (against live `python -m urgencia servir` with temporary `URGENCIA_BD`)
- `.venv\Scripts\python.exe -m pytest tests/extremo_a_extremo/`

## Unit & Integration Test Results
- Targeted tests: 11 passed, 0 failed, 0 skipped (1.85s)
- Full suite: 13 passed, 0 failed, 0 skipped (4.06s, `92%` total coverage across `src/`, `96%` on `bd.py`, `100%` on `app.py` and `salud.py`)
- Linters: `ruff check .` passed (0 errors); `ruff format --check .` passed (60 files already formatted)
- E2E suite (`tests/extremo_a_extremo/`): 0 items collected (exit code 5 — no E2E tests implemented yet at `RT-02` stage)
- Manual `curl` check (`GET /salud`): HTTP `200`, `{"estado":"ok","version_esquema":1,"ultimo_contacto_camas":null}`

## Database State Verification
- Pre-test baseline:
  - `Test-Path data/urgencia.db`: `False` (no persistent DB present)
- Post-test validation:
  - `Test-Path data/urgencia.db`: `False` (all unit/integration/manual tests used `tmp_path` or `$env:TEMP`)
  - Manual live server DB inspection: `PRAGMA user_version = 1`, `PRAGMA journal_mode = wal`, tables = `['alerta', 'asignacion_box', 'cambio_estado', 'evento_recibido', 'intento_asignacion', 'paciente', 'sistema']`
- State restored: Yes
- Restoration actions (if any): Temporary server stopped and temp directory deleted.

## Outcome
- Step 5 status: PASS
- Blocking issues: None
