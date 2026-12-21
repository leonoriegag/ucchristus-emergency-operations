# Code Audit Report

- Date: 2026-12-20
- Kind: **Documentary sanitization after OpenSpec closure** (not the final delivery audit)
- Scope: Align operator docs with the implemented `urgencia` + `simulador_camas` services after archiving `cierre-p5-camas-continuidad`, `hu-09-autonomous-temporal-evaluation`, and `hu-07-bed-simulator`
- Stack: Python 3.12, FastAPI, Pydantic v2, pydantic-settings, SQLite (`sqlite3`), httpx, pytest, ruff
- This file is **not** a claim that a new full-code audit of `src/` was executed in this pass

## What this document is

A status sheet for documentation and known technical debt after the three OpenSpec changes were archived. It does **not** replace a later integral delivery audit. Numbers below are either (a) reproduced in this sanitization pass or (b) labeled as prior-session evidence.

## Executive Summary

**Implementation:** two FastAPI processes (`python -m urgencia servir` on `127.0.0.1:8000`, `python -m simulador_camas` on `127.0.0.1:8001`). CLI: `servir`, `cargar`, `evaluar`. Temporal evaluation is `ejecutar_ciclo_temporal` from CLI `evaluar` and, when `EVALUACION_AUTONOMA_HABILITADA=true`, from FastAPI lifespan `_bucle_evaluacion_temporal` (`asyncio.sleep` then `asyncio.to_thread`). Ingest and GET do not persist SLA/escalation/saturation and do not call the bed system. Assignment is `POST /asignaciones-box`. Simulator contract: `POST /asignar`, `GET /estado`, `POST /control`. There is no `urgencia` `GET /estado`, `GET /pacientes`, `GET /registro`, or `GET /metricas`.

**Documentation (this pass):** README replay uses `05_urgencia/eventos.jsonl` and corte `2026-12-16T12:00`. README no longer claims in-request evaluation or that the HU-09 cycle calls `URL_CAMAS`. Architecture D6/D13 already described the lifespan cycle; S8 no longer treats `DATABASE_URL` as a service setting. OpenAPI lists only registered routes, with per-path `servers` for ports 8000 vs 8001.

**OpenSpec:** `openspec list` reports **no active changes**. Archived on 2026-12-20: `cierre-p5-camas-continuidad`, `hu-09-autonomous-temporal-evaluation`, `hu-07-bed-simulator`. Main specs include `autonomous-temporal-evaluation` and `bed-simulator`.

**Tests (this sanitization session, after documentary edits):** `pytest` **315 passed, 1 skipped**; `ruff check .` clean; README documentary tests 3 passed. See “Evidence executed”.

## Corrected (no longer open as documented defects)

| Previous item | Why it is not an open docs defect |
|---|---|
| No root README / pyproject `readme` | Fixed earlier (`README.md`, `readme = "README.md"`) |
| README named a nonexistent JSONL / date | Replay section uses `05_urgencia/eventos.jsonl` and `2026-12-16T12:00`; `test_readme_entrega.py` guards that |
| README denied the HU-09 loop | README now states the lifespan asyncio cycle and `EVALUACION_AUTONOMA_HABILITADA` |
| README implied the HU-09 cycle calls `URL_CAMAS` | Incorrect; `planificador_temporal` only runs `ejecutar_evaluacion_temporal`. Corrected in this pass |
| README implied ingest also evaluates time | `POST /eventos` sets `alertas_generadas` to `[]` and does not call the planner. Corrected in this pass |
| Phantom HTTP `GET /pacientes`, `GET /registro`, `GET /metricas` in OpenAPI | Removed in a prior docs pass; architecture §7.2 lists only real `urgencia` routes |
| Delivery zip packed `.git/` and this audit file | `scripts/empaquetar_entrega.py` now omits `.git`, caches, `lidr-specboot`, `.cursor`, `.env`, `code-audit-report.md`, and `*.db*`. `test_should_omit_forbidden_members_when_delivery_zip_is_built` covers a miniature tree. `.gitignore` lists `entrega-uc-christus-urgencia.zip` |
| CLI invalid `--corte` / `--referencia` traceback | `cli.py` catches `ValueError` from `_parse_naive` and returns `1` (unit tests exist). Not re-opened as a traceback defect |
| Oracle only mapped `OSError` to exit 2 | `scripts/verificar_ejemplos.py` `main` also maps `KeyError`, `ValueError`, `JSONDecodeError`, `TypeError` to exit 2 |
| Heading test too thin | `test_readme_entrega.py` asserts replay commands, `lifespan`, zip recipe, and HU-08-03 |
| OpenSpec HU-07 7.1 / HU-09 / camas continuity unarchived | All three changes archived 2026-12-20; 7.1 marked complete after `pytest tests/extremo_a_extremo/` (10 passed in the 7.1 evidence pass) |

## Open technical debt (implementation — unchanged in this docs pass)

### [MEDIUM] Box-conflict detection still parses the SQLite message

**Location:** `src/urgencia/aplicacion/asignar_box.py` (`_es_conflicto_box_activo`)

**Problem:** Classification still depends on exception text containing `asignacion_box.box` and not `paciente_id`.

**After:** Raise `ConflictoIntegridadError(..., codigo="box_ocupado")` from the adapter and branch on `codigo`.

**Effort:** M. Out of this documentary task.

### [LOW] HTTP lote size is still unbounded

**Location:** `src/urgencia/api/esquemas.py` (`LoteRequest.eventos`)

CLI `cargar` remains the dataset path. Not required by the challenge text.

### [LOW] Duplicate naive-timestamp parsing

**Location:** `src/urgencia/aplicacion/cargar_jsonl.py` vs event processing vs `cli._parse_naive`

### [LOW] A new HTTP client is built for every bed attempt

**Location:** `src/urgencia/infraestructura/camas/conector_http.py`

Cost is small for three local attempts.

### [LOW] `asignar_box.py` remains a large close orchestrator

Carry-forward. Not a defect unless another close path appears.

### [LOW] Port `consultar_estado` is unused by application code

**Location:** `ConectorCamasHTTP.consultar_estado` — defined, not called from `aplicacion/`. Recovery uses a later `POST /asignaciones-box`. Intentional reduced HU-05-04B, not a missing README command.

## OpenSpec / validation limitations (preexisting)

- `openspec validate --specs --strict` still **fails** `resilient-bed-assignment` because two requirement bodies exceed 500 characters. Normal `openspec validate --specs` is the non-blocking check. **Do not edit that capability in this sanitization.**
- Starlette `TestClient` / httpx deprecation warning remains when pytest loads FastAPI tests. Do not add `httpx2` only to silence it.

## Evidence executed

**This sanitization pass (2026-12-20, after documentary edits):**

- `pytest tests/unitarios/test_readme_entrega.py -q --tb=short` → **3 passed**
- `pytest -q --tb=line` → **315 passed, 1 skipped**, 61.68 s (Starlette/httpx TestClient deprecation warning only)
- `ruff check .` → All checks passed
- OpenAPI: PyYAML is **not** installed. Path inventory via regex on `docs/api-spec.yml` matched the nine implemented routes and per-path servers 8000/8001
- `openspec list --json` → `"changes": []`
- `openspec validate --specs` → 19 passed, 0 failed; **preexisting** length warnings on `resilient-bed-assignment` only (capability not edited)

**Prior-session evidence (OpenSpec closure, not re-run in this pass):**

- HU-09 verify: targeted + E2E 24 passed; `verificar_ejemplos.py --bd <temp>` printed `OK`
- HU-07 verify: `tests/simulador/` + conector + smoke + E2E **52 passed**
- Task 7.1: `pytest tests/extremo_a_extremo/ -q --tb=short` → **10 passed**, 0 failed, 0 skipped, 37.63 s

## Files in this documentary set

| File | Role after sanitization |
|---|---|
| `README.md` | Operator map: install, run, replay (`cargar` + `evaluar --referencia` + `verificar_ejemplos.py`), tests, states, HU-09 lifespan, two-hour outage without HU-09 calling beds |
| `architecture.md` | D6 GET read-only + lifespan eval; D13 mixed async; no phantom audit HTTP; S8 `URGENCIA_BD` only |
| `docs/api-spec.yml` | Real routes only; path-level servers 8000 vs 8001 |
| `tests/unitarios/test_readme_entrega.py` | Unchanged in this pass; still guards headings, HU-08-03, real replay paths, zip excludes |
| This report | Status after OpenSpec archives; remaining code debt listed; **not** the final delivery audit |

## Action Plan (remaining, not started here)

| Step | Priority | Effort |
|---|---|---|
| Classify active-box conflict by `codigo` | Medium | M |
| Cap HTTP lote length | Low | S |
| Share `fecha_hora` parser | Low | S |
| Reuse one `httpx.Client` per assignment command | Low | M |
| Integral delivery audit (separate phase) | — | — |

## Files Reviewed (this documentary pass)

- `README.md`, `architecture.md`, `docs/api-spec.yml`, this report, `tests/unitarios/test_readme_entrega.py`
- `src/urgencia/cli.py`, `src/urgencia/api/app.py`, route modules, `src/urgencia/config.py`, `.env.example`
- `src/simulador_camas/app.py`, `src/simulador_camas/__main__.py`
- `scripts/empaquetar_entrega.py`, `scripts/verificar_ejemplos.py`
- `openspec list` (empty active set); archive dirs dated 2026-12-20 for the three changes
