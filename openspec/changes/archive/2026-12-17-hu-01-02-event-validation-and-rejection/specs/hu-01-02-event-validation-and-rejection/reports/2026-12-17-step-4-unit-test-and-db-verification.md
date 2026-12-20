# Step 4 Report - Unit Tests, Manual Curl, E2E, and Database Verification

- Date: 2026-12-17
- Change: `hu-01-02-event-validation-and-rejection`
- Agent: Gemini 4 Hydrogen (Medium)

## Commands Executed
- `.venv\Scripts\python.exe -m pytest tests/unitarios/test_validacion_y_rechazos.py tests/integracion/test_api_validacion_rechazos.py tests/integracion/test_api_eventos_auditoria.py -v`
- `.venv\Scripts\ruff.exe check .`
- `.venv\Scripts\python.exe -m pytest -q`
- `.venv\Scripts\python.exe -m pytest tests/extremo_a_extremo/ -v`
- Live `uvicorn urgencia.api.app:create_app --factory --host 127.0.0.1 --port 8000` + `curl.exe` verification against `%TEMP%\urgencia_curl_test.db`

## Unit & Integration Test Results
- Targeted tests: `31 passed, 0 failed, 0 skipped` (`2.97s`)
- Full suite: `116 passed, 0 failed, 0 skipped` (`5.72s`)
- Linter (`ruff check .`): `All checks passed!`
- E2E suite (`tests/extremo_a_extremo/`): `collected 0 items` (no E2E tests exist yet in `tests/extremo_a_extremo/`)

## Manual `curl` Endpoint Verification
1. Valid `llegada` (`POST /eventos`): `HTTP 201` -> `{"resultado":"aceptado","event_id":"C-1","paciente_id":"PAC-C1","episodio":1,"estado":"REGISTRADO","alertas_generadas":[]}`
2. Identical duplicate (`POST /eventos`): `HTTP 200` -> `{"resultado":"duplicado","event_id":"C-1","paciente_id":"PAC-C1"}`
3. Malformed JSON (`POST /eventos`): `HTTP 400` -> `error.codigo = "payload_invalido"`
4. Unknown patient (`POST /eventos`): `HTTP 422` -> `motivo_codigo = "paciente_desconocido"`
5. Repeated `llegada` on open episode (`POST /eventos`): `HTTP 422` -> `motivo_codigo = "llegada_repetida"`
6. Non-monotonic timestamp (`POST /eventos`): `HTTP 422` -> `motivo_codigo = "tiempo_no_monotonico"`
7. Invalid state transition (`POST /eventos`): `HTTP 422` -> `motivo_codigo = "transicion_invalida"`
8. Mixed batch (`POST /eventos/lote`): `HTTP 200` -> `recibidos: 2, aceptados: 1, duplicados: 0, rechazados: [motivo_codigo: "payload_invalido"]`

## Database State Verification
- Pre-test baseline: No persistent workspace SQLite DB modified; all tests use isolated `tmp_path` or `%TEMP%\urgencia_curl_test.db`.
- Post-test validation: Rejection tests verified `paciente` and `cambio_estado` remained unchanged on every rejection while `evento_recibido` persisted `resultado = 'rechazado'`.
- State restored: Yes (`%TEMP%\urgencia_curl_test.db*` removed after server shutdown).

## Outcome
- Step 4–6 status: PASS
- Blocking issues: None
