# Step 6 Report - Unit Tests and Database Verification

- Date: 2026-12-20
- Change: cierre-p5-reproduccion-aceptacion
- Agent: Cursor Grok 4.6

## Commands Executed
- `python -m pytest tests/integracion/test_cargar_jsonl.py tests/integracion/test_verificar_ejemplos.py tests/unitarios/test_cli.py tests/extremo_a_extremo/test_ca1_cola.py tests/extremo_a_extremo/test_dia_completo_aceptacion.py tests/integracion/test_api_eventos_auditoria.py -q --tb=short`
- `python -m pytest tests/extremo_a_extremo/test_ca2_escalamiento.py tests/extremo_a_extremo/test_ca5_ca6_asignacion_box.py tests/integracion/test_continuidad_camas_caidas.py -q --tb=line`
- `python -m pytest -q --tb=line`
- `python -m ruff check .`
- `$env:PYTHONPATH='src'; python scripts/verificar_ejemplos.py --bd %TEMP%\verificar_p5.db`
- `$env:PYTHONPATH='src'; python scripts/verificar_ejemplos.py --bd %TEMP%\verificar_sat.db --saturacion-dia`

## Unit Test Results
- Targeted CLI/oracle/lote: 30 passed, 0 failed (runtime ~52 s)
- Existing CA2/CA5/CA6 + continuity: 7 passed, 0 failed (runtime ~19 s)
- Full suite: 305 passed, 1 skipped, 0 failed (runtime ~90 s)
- `ruff check .`: all checks passed
- Notes: CA5/CA6 files were not rewritten. `scripts/verificar_ejemplos.py` prints `OK` for 12:00 and `--saturacion-dia`. Starlette/httpx and websockets deprecation warnings only.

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
- New production: `cargar_jsonl`, CLI `cargar` / `evaluar --referencia`, lote `asyncio.to_thread`, `scripts/verificar_ejemplos.py`

## Manual curl (AGENT EXECUTED)

Temporary DB: `%TEMP%\urgencia_p5_curl.db` (`EVALUACION_AUTONOMA_HABILITADA=false`). Simulator not started.

```
GET /salud
HTTP 200 {"estado":"ok","version_esquema":3,"ultimo_contacto_camas":null}

POST /eventos/lote --data-binary @lote_p5.json
HTTP 200 {"recibidos":3,"aceptados":1,"duplicados":1,"rechazados":[{"event_id":"EV-CURL-BAD","motivo_codigo":"paciente_desconocido"}],"alertas_generadas":0}

POST /eventos --data-binary @triage_p5.json
HTTP 201 PAC-CURL EN_COLA

python -m urgencia evaluar --referencia 2026-12-16T12:00
exit 0

GET /cola?referencia=2026-12-16T12:00
HTTP 200 total=1 PAC-CURL espera_min=115 excedido=true

GET /alertas before and after a second GET /cola
total=1 tiempo_excedido emitida_en=2026-12-16T12:00 (unchanged)
```

Cleanup: stopped uvicorn on port 8000 and deleted `%TEMP%\urgencia_p5_curl.db`.

## E2E (step 8)

- `pytest tests/extremo_a_extremo/` included in the full suite: CA1, CA2, CA3, CA4, CA5, CA6, 12:00 oracle, saturation-day, Group 1 continuity/recovery.
- `python scripts/verificar_ejemplos.py`: OK
- `python scripts/verificar_ejemplos.py --saturacion-dia`: OK
- HU-07 task 7.1 is evidenced by that E2E command; `hu-07-bed-simulator` was not archived in this change.
- `code-audit-report.md` was not edited.
