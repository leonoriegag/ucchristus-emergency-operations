# Step 4 Report - Unit Tests, Database Verification, and Manual `curl` Checks

- Date: 2026-12-18
- Change: hu-02-prioritized-queue
- Agent: Antigravity (Gemini Hydrogen Medium)

## Commands Executed
- `.venv\Scripts\python.exe -m pytest tests/unitarios/test_consultar_cola.py`
- `.venv\Scripts\python.exe -m pytest tests/integracion/test_api_cola.py`
- `.venv\Scripts\python.exe -m pytest --cov=urgencia.aplicacion.consultar_cola --cov=urgencia.api.rutas.cola --cov-report=term-missing`
- `.venv\Scripts\python.exe -m ruff check .`
- Manual `curl.exe` verification against `uvicorn urgencia.api.app:create_app --factory --host 127.0.0.1 --port 8000` with temporary SQLite DB

## Unit & Integration Test Results
- Targeted unit tests (`tests/unitarios/test_consultar_cola.py`): 13 passed, 0 failed, 0 skipped
- Targeted integration tests (`tests/integracion/test_api_cola.py`): 3 passed, 0 failed, 0 skipped
- Full suite (`pytest`): 146 passed, 0 failed, 0 skipped (7.50s)
- Coverage on new modules: `src/urgencia/api/rutas/cola.py` 100%, `src/urgencia/aplicacion/consultar_cola.py` 96% (total 97%)
- Linter (`ruff check .`): All checks passed

## Database State Verification (Temporary SQLite DB)
- Pre-test baseline (`PRAGMA user_version = 2`):
  - `paciente`: 0, `alerta`: 0, `cambio_estado`: 0, `sistema`: 1
- Post-test validation (after 8 `POST /eventos` + 4 `GET /cola` calls):
  - `paciente`: 4, `alerta`: 0, `cambio_estado`: 8, `sistema`: 1
- State restored: Yes (temporary DB and WAL/SHM files removed after verification)

## Manual `curl` Endpoint Verification
- `GET http://127.0.0.1:8000/cola?referencia=2026-12-16T11:05` -> `200` (`total: 4`, ordered `PAC-103`, `PAC-104`, `PAC-101`, `PAC-102`; `PAC-104` `escalada: true`, `motivo: "escalada de C4 a C3: espera 245 min > 2 x 120 min"`)
- `GET http://127.0.0.1:8000/cola` (omitted `referencia`) -> `200` (`referencia: "2026-12-18T19:41"`, `total: 4`)
- `GET http://127.0.0.1:8000/cola?referencia=2026-12-16T06:00` -> `422` (`error.codigo: "referencia_pasada"`)
- `GET http://127.0.0.1:8000/cola?referencia=bad` -> `422` (`error.codigo: "payload_invalido"`)

## Outcome
- Step 4 & Step 5 status: PASS
- Blocking issues: None (`tests/extremo_a_extremo/` is empty until `HU-08-03`; CA1/CA2 verified in unit, integration, and `curl` tests)
