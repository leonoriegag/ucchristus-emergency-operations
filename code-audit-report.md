# Code Audit Report — `uc_christus_challenge` (`simulador_camas`)

- **Date:** 2026-12-19
- **Branch:** `feature/hu-07-bed-simulator-backend`
- **Scope:** `HU-07` (`src/simulador_camas/*`, `tests/simulador/*`, `tests/conector/test_conector_camas.py` ASGI proof, `docs/api-spec.yml` / `docs/development_guide.md` / `docs/backend-standards.md` contract notes)
- **Baseline:** `ruff check` on HU-07 paths (0 errors), `ruff format --check` (9 files already formatted), `pytest tests/simulador tests/conector/test_conector_camas.py --cov=simulador_camas` (35 passed, 89% package coverage; `__main__.py` 0% as process entrypoint)

## Executive Summary

The HU-07 simulator is a small in-memory FastAPI app that matches `05_urgencia/sistema_camas_simulado.md` and architecture D10 (rotating labels, no release). `ServicioCamas` owns pool, `clave` store, seed, and control overrides under one lock and sleeps after the lock is released. Routes stay in `app.py` and do not import `urgencia` or SQLite. Tests inject a sleeper instead of waiting 3–6 real seconds.

**Zero Critical or High Priority** issues were found. Medium items are coverage gaps and silent truncation of a non-integer control field, not broken contract behavior.

## File-by-File Findings (`HU-07`)

| File | Coverage | Security / Architecture | Findings |
|---|---|---|---|
| [`config.py`](src/simulador_camas/config.py) | 100% | `pydantic-settings`; `CANTIDAD_BOXES ge=1`, `PROB_FALLO` in `[0,1]` | None |
| [`servicio.py`](src/simulador_camas/servicio.py) | 96% | Thread-safe in-memory store; sleep outside lock; no `urgencia` import | `fallos_consecutivos` 1.5 becomes `int(1.5)`; `_dormir_real` untested by design |
| [`app.py`](src/simulador_camas/app.py) | 87% | Manual JSON parse to distinguish omitted vs null `retardo_seg`; 422 `solicitud_invalida` | Uncovered: non-object body, HTTP 503 route, invalid JSON |
| [`__main__.py`](src/simulador_camas/__main__.py) | 0% | Binds `127.0.0.1:8001` | Inspected by `test_should_bind_loopback_when_module_entrypoint_starts` |
| [`__init__.py`](src/simulador_camas/__init__.py) | 100% | Package marker | None |
| [`test_servicio_camas.py`](tests/simulador/test_servicio_camas.py) | n/a | Mutates `servicio._dormir` for late-binding tests | Test-only private access |
| [`test_contrato_http.py`](tests/simulador/test_contrato_http.py) | n/a | `TestClient`; sqlite connect monkeypatch | HTTP 503 not asserted here (covered at service layer + curl) |
| [`test_conector_camas.py`](tests/conector/test_conector_camas.py) | n/a | Sync wrapper around `httpx.ASGITransport` | Wrapper is test-only; does not change `ConectorCamasHTTP` |

## Findings

### Critical / High Priority

- None found.

### Medium Priority

1. **Non-integer `fallos_consecutivos` is truncated**
   - **Location:** [`servicio.py:104-107`](src/simulador_camas/servicio.py)
   - **Issue:** `_es_no_negativo` accepts any `int | float >= 0`, then `int(fallos_consecutivos)` turns `1.5` into `1` without HTTP 422.
   - **Effort:** 15–20 min (reject non-`int` in `aplicar_control` and add one HTTP test).
   - **Recommendation:** Require an `int` (not `bool`) when the key is present.

2. **HTTP 503 and invalid JSON bodies are not covered by `TestClient`**
   - **Location:** [`app.py:36-38, 59, 67-68, 85-89`](src/simulador_camas/app.py)
   - **Issue:** Coverage misses those branches. Service tests and the step-5 curl report already show HTTP 503. Restart-empty-state is also untested at HTTP level.
   - **Effort:** 20–30 min.
   - **Recommendation:** Add `TestClient` cases for forced HTTP 503, a non-object `/asignar` body, and a second `create_app` instance with an empty `GET /estado`.

### Low Priority / Quick Wins

1. **Starlette `TestClient` deprecation warning (< 5 min to note, not to change stack)**
   - FastAPI still re-exports Starlette’s client; the suite warns to install `httpx2`. Stay on the project-pinned FastAPI/httpx pair until the stack is upgraded.

2. **Private sleeper swap in tests (< 10 min)**
   - **Location:** [`test_servicio_camas.py:217-229`](tests/simulador/test_servicio_camas.py)
   - Tests assign `servicio._dormir`. Optional: add a `con_dormir` helper on `ServicioCamas` if more late-binding tests appear.

3. **Lazy `import time` in `_dormir_real` (informational)**
   - **Location:** [`servicio.py:138-141`](src/simulador_camas/servicio.py)
   - Keeps production sleep out of unit tests. A module-level `time.sleep` default would be equally fine.

## Pattern Detection

- Simulator logging is JSON on logger `simulador_camas` and does not import `urgencia.infraestructura.registro` (matches design).
- Control field presence is handled by `campos=set(payload)` instead of Pydantic defaults, which is the right FastAPI deviation for omitted vs `null`.
- No duplicated assignment logic: HTTP routes delegate to `ServicioCamas`.
- No hardcoded secrets, SQL, or XSS surface. `POST /control` is a local test hook on loopback; authentication is out of challenge scope.

## Library Recommendations

- Do **not** add SQLAlchemy, Redis, or an extra HTTP client. In-memory state and FastAPI/`httpx` already match `docs/backend-standards.md`.
- Keep `httpx.ASGITransport` + `anyio.run` in **tests only**. Do not change the sync `ConectorCamasHTTP` client for this story.
- Do not add a third-party fault-injection library; `POST /control` and `SEMILLA` already provide deterministic faults.

## Prioritized Action Plan

| Priority | Action | Effort |
|---|---|---|
| Medium | Reject non-integer `fallos_consecutivos` | 15–20 min |
| Medium | HTTP tests for 503, invalid JSON, empty restart state | 20–30 min |
| Low | Leave FastAPI TestClient warning until a stack bump | — |

None of these block HU-07 delivery of the bed contract. Task 7.1 (CA1–CA6 E2E suite) is an OpenSpec tracking item, not a defect in this package.

## Outcome

- **Critical:** 0
- **High:** 0
- **Medium:** 2
- **Low:** 3
