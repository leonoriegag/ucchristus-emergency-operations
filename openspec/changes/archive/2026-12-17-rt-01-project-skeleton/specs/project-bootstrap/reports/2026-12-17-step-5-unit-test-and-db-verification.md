# Step 5, 6 & 7 Verification Report - Unit Tests, DB State, curl & E2E

- Date: 2026-12-17
- Change: `rt-01-project-skeleton`
- Agent: Antigravity (Gemini 4 Hydrogen)

## Commands Executed
- `.\.venv\Scripts\pytest.exe tests/integracion/test_smoke_arranque.py -v`
- `.\.venv\Scripts\pytest.exe -v`
- `.\.venv\Scripts\pytest.exe tests/extremo_a_extremo/ -v`
- `.\.venv\Scripts\ruff.exe check .`
- `.\.venv\Scripts\ruff.exe format --check .`
- `curl.exe -i -s http://127.0.0.1:8000/salud`
- `curl.exe -i -s http://127.0.0.1:8001/docs`

## Unit & Integration Test Results
- Targeted smoke suite (`tests/integracion/test_smoke_arranque.py`): 4 passed, 0 failed, 0 skipped
- CLI unit suite (`tests/unitarios/test_cli.py`): 2 passed, 0 failed, 0 skipped
- Full suite (`pytest --cov=src --cov-report=term-missing`): 6 passed, 0 failed, 0 skipped (2.50s; `config.py` 100%, `cli.py` 95%, `app.py` 100%, `salud.py` 100%, total 89% including `__main__.py` entrypoints)
- E2E suite (`pytest tests/extremo_a_extremo/`): 0 items collected, 0 failed (expected for `RT-01`; Playwright MCP N/A as GUI is out of scope)
- Linter & Formatter: `ruff check .` passed (`All checks passed!`); `ruff format --check .` passed (`52 files already formatted`)

## Database State Verification
- Pre-test baseline: `Test-Path data\urgencia.db` -> `False` (no SQLite database created in `RT-01`; schema migrations are scoped to `RT-02`).
- Post-test validation: `Test-Path data\urgencia.db` -> `False`.
- State restored: Yes (no persistent DB mutations).

## Manual Endpoint Testing (`curl`)
1. `curl.exe -i -s http://127.0.0.1:8000/salud`
   - Status: `HTTP/1.1 200 OK`
   - Body: `{"estado":"ok","version_esquema":0,"ultimo_contacto_camas":null}`
2. `curl.exe -i -s http://127.0.0.1:8001/docs`
   - Status: `HTTP/1.1 200 OK`
   - Body: OpenAPI HTML (`<!DOCTYPE html>...`)
3. Both background Uvicorn processes were terminated cleanly after verification.

## Outcome
- Step 5, 6 & 7 status: PASS
- Blocking issues: None
