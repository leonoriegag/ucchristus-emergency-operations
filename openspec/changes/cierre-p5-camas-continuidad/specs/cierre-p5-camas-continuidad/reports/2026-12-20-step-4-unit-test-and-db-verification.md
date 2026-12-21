# Step 4 Report - Unit Tests and Database Verification

- Date: 2026-12-20
- Change: cierre-p5-camas-continuidad
- Agent: Cursor Grok 4.6

## Commands Executed
- `python -m pytest tests/integracion/test_continuidad_camas_caidas.py tests/extremo_a_extremo/test_recuperacion_pendiente_respuesta_tardia.py -q --tb=short`
- `python -m pytest tests/unitarios/test_asignar_box.py tests/integracion/test_asignar_box_sqlite.py tests/integracion/test_asignaciones_box_http.py tests/extremo_a_extremo/test_ca5_ca6_asignacion_box.py -q --tb=line`
- `python -m pytest tests/integracion/test_continuidad_camas_caidas.py tests/extremo_a_extremo/test_recuperacion_pendiente_respuesta_tardia.py tests/unitarios/test_asignar_box.py tests/integracion/test_asignar_box_sqlite.py tests/simulador/ -q --tb=line`
- `python -m pytest -q --tb=line`
- `python -m ruff check .`

## Unit Test Results
- Targeted new tests: 3 passed, 0 failed, 0 skipped (runtime ~16 s)
- Existing assignment HTTP/SQLite/CA5/CA6: 43 passed, 0 failed
- Targeted + simulator: 61 passed, 0 failed (runtime ~18 s)
- Full/required suite: 287 passed, 1 skipped, 0 failed (runtime ~53 s after step 8)
- `ruff check .`: all checks passed
- Notes: No production assignment/ingest code change. HU-05-04A and reduced HU-05-04B passed against the existing three-phase command. CA5/CA6 files were not modified. Starlette/httpx and websockets deprecation warnings only.

## Database State Verification
- Pre-test baseline:
  - `data/urgencia.db`: not present
- Post-test validation:
  - `data/urgencia.db`: still not present
- State restored: Yes (nothing to restore)
- Restoration actions (if any): none

## Outcome
- Step N+1 status: PASS
- Blocking issues: none
- Production code: unchanged (`asignar_box`, `procesar_evento`, simulator)
- New tests: `tests/integracion/test_continuidad_camas_caidas.py`, `tests/extremo_a_extremo/test_recuperacion_pendiente_respuesta_tardia.py`

## Manual curl (AGENT EXECUTED)

Temporary DB: `%TEMP%\urgencia-cierre-p5.db` (`EVALUACION_AUTONOMA_HABILITADA=false`, `CAMAS_TIMEOUT_SEG=0.5`). Simulator: `MODO_RAPIDO=true`, `SEMILLA=1`, `PROB_FALLO=0`.

With beds up:

```
curl.exe -X POST http://127.0.0.1:8000/eventos --data-binary @llegada.json
HTTP 201 {"resultado":"aceptado","event_id":"EV-C301-L","paciente_id":"PAC-301","episodio":1,"estado":"REGISTRADO"}
curl.exe -X POST http://127.0.0.1:8000/eventos --data-binary @triage.json
HTTP 201 {"resultado":"aceptado","event_id":"EV-C301","estado":"EN_COLA"}
curl.exe http://127.0.0.1:8000/cola?referencia=2026-12-16T11:05
HTTP 200 total=1 PAC-301 estado_box=SIN_ASIGNAR
```

After stopping the simulator process:

```
curl.exe -X POST http://127.0.0.1:8000/eventos --data-binary @llegada2.json
HTTP 201 PAC-302 REGISTRADO (accepted while beds down)
curl.exe http://127.0.0.1:8000/cola?referencia=2026-12-16T11:05
HTTP 200 PAC-301 still in cola
curl.exe -X POST http://127.0.0.1:8000/asignaciones-box --data-binary @asignar.json
HTTP 200 {"estado":"pendiente_de_box","paciente_id":"PAC-301","clave":"box:PAC-301:EV-C301","box":null,"intentos":3,"ultimo_error":"timeout"}
```

After restarting the simulator (clave was not bound during the outage):

```
curl.exe -X POST http://127.0.0.1:8000/asignaciones-box --data-binary @asignar.json
HTTP 201 {"estado":"asignado","clave":"box:PAC-301:EV-C301","box":"BOX-1","intentos":4}
GET /cola: estado_box=BOX_ASIGNADO box=BOX-1
GET /alertas?tipo=pendiente_de_box&paciente_id=PAC-301: total=1
GET http://127.0.0.1:8001/estado: one row for box:PAC-301:EV-C301 BOX-1
```

Last-attempt late-success bind (simulator still up, delayed success) is covered by `tests/extremo_a_extremo/test_recuperacion_pendiente_respuesta_tardia.py`, not this curl outage path.

Cleanup: stopped uvicorn PIDs for ports 8000/8001 and deleted `%TEMP%\urgencia-cierre-p5.db`.

## E2E / simulator (step 6)

- `pytest tests/extremo_a_extremo/` included in the suite (CA2, CA5, CA6, Group 1 continuity/recovery). This does **not** close HU-07 task 7.1 (dataset, CA1–CA4, out-of-order remain Group 2).
- `pytest tests/simulador/ tests/conector/test_conector_camas.py` included in targeted and full suite. No simulator contract changes.

## Adversarial follow-up (step 8)

- `python -m pytest tests/integracion/test_continuidad_camas_caidas.py tests/extremo_a_extremo/test_recuperacion_pendiente_respuesta_tardia.py -q --tb=short`: 4 passed
- `python -m pytest -q --tb=line`: 287 passed, 1 skipped
- `python -m ruff check .`: all checks passed
- `data/urgencia.db`: still not present
- Specs: `inicio_atencion` after pending; Group 1 does not release an orphaned external `clave`
- Tests: connector counters on continuity; `inicio_atencion` HTTP 201 `EN_ATENCION` then `paciente_no_en_cola`; first late-success command `intentos == 3`
- Docs: HU-07 7.1 stays open; `cargar` marked not implemented; orphan-clave window documented
- `code-audit-report.md` not edited in this follow-up
