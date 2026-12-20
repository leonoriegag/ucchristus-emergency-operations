# Step 6 & 7 Report - Manual curl Verification and E2E Check

- Date: 2026-12-17
- Change: hu-01-03-received-event-audit
- Agent: Antigravity (Gemini 4 Hydrogen)

## Step 6: Manual Endpoint Testing (`curl.exe`)

Executed against `uvicorn urgencia.api.app:create_app --factory --host 127.0.0.1 --port 8000` with a temporary SQLite database (`%TEMP%\urgencia_curl_test.db`, cleaned up afterwards):

1. `POST /eventos` (valid `llegada` `EV-CURL-1`): `HTTP 200` -> `{"resultado":"aceptado","event_id":"EV-CURL-1","paciente_id":"PAC-CURL-1","episodio":1,"estado":"REGISTRADO","alertas_generadas":[]}`
2. `POST /eventos` (identical duplicate `EV-CURL-1`): `HTTP 200` -> `{"resultado":"duplicado","event_id":"EV-CURL-1","paciente_id":"PAC-CURL-1"}`
3. `POST /eventos` (conflicting `EV-CURL-1`): `HTTP 422` -> `{"resultado":"rechazado","event_id":"EV-CURL-1","paciente_id":"PAC-CURL-1","motivo_codigo":"duplicado_inconsistente",...}`
4. `POST /eventos` (malformed JSON `{bad-json`): `HTTP 400` -> `{"error":{"codigo":"payload_invalido","mensaje":"Malformed JSON payload","detalles":{"event_id":"INVALID:ce9c6cb7-2bb4-4328-9a1d-b4bf50b7dd29"}}}`
5. `POST /eventos` (missing `event_id`): `HTTP 400` -> `{"error":{"codigo":"payload_invalido","mensaje":"Missing required identifier(s): event_id and paciente_id","detalles":{"event_id":"INVALID:8a6c2ea9-7bca-4b35-aae4-02887ec3c787"}}}`
6. `POST /eventos/lote` (unknown patient `EV-CURL-2`): `HTTP 200` -> `{"recibidos":1,"aceptados":0,"duplicados":0,"rechazados":[{"resultado":"rechazado","event_id":"EV-CURL-2","paciente_id":"PAC-UNK","motivo_codigo":"paciente_desconocido",...}],"alertas_generadas":0}`
7. Verified all 6 rows persisted append-only in `evento_recibido`, then stopped uvicorn and removed temporary DB files.

## Step 7: E2E Suite (`pytest tests/extremo_a_extremo/`)

- Command: `pytest tests/extremo_a_extremo/ -q`
- Outcome: `no tests ran in 0.04s` (no E2E tests have been added to `tests/extremo_a_extremo/` yet; GUI/Playwright is out of scope).
