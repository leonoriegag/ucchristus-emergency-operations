# Code Audit Report — `rt-01-project-skeleton`

- **Date:** 2026-12-17
- **Scope:** `src/urgencia/`, `src/simulador_camas/`, `tests/`, `pyproject.toml`, `.env.example`, `.gitignore`
- **Baseline:** `pytest --cov=src --cov-report=term-missing` (4 passed, 65% total coverage), `ruff check .` (0 errors), `ruff format --check .` (49 files formatted)

## Executive Summary

The `RT-01` project skeleton is clean, well-typed, and adheres to the hexagonal architecture and security standards in `docs/backend-standards.md`. No **Critical** or **High Priority** issues were found. Two **Medium Priority** coverage gaps and one **Low Priority** dependency warning were identified.

## Findings by Priority

### Critical
- None.

### High Priority
- None.

### Medium Priority
1. **CLI parser and entrypoint untested (`src/urgencia/cli.py`: 0% coverage, 20 missed statements)**
   - *Observation*: `build_parser()` and `main()` in [cli.py](file:///c:/Users/leono/Proyectos/uc_christus_challenge/src/urgencia/cli.py#L10-L34) are not covered by unit tests, bringing overall `src/` coverage to `65%` (below the `90%` target in [backend-standards.md](file:///c:/Users/leono/Proyectos/uc_christus_challenge/docs/backend-standards.md#L233)).
   - *Recommendation*: Add unit tests for `build_parser()` and `main(["servir", ...])` (mocking `uvicorn.run`) in `tests/unitarios/test_cli.py`.
   - *Effort*: Quick win (< 15 min).

2. **Malformed `tiempos_objetivo.json` branch uncovered (`src/urgencia/config.py#L36`: 96% coverage)**
   - *Observation*: The `Invalid tiempos_objetivo.json: missing 'objetivo' mapping` branch in [config.py](file:///c:/Users/leono/Proyectos/uc_christus_challenge/src/urgencia/config.py#L35-L36) is not exercised by `tests/integracion/test_smoke_arranque.py`.
   - *Recommendation*: Add a test case passing a JSON file without `"objetivo"` to verify fast-fail validation.
   - *Effort*: Quick win (< 10 min).

### Low Priority
1. **`StarletteDeprecationWarning` from `fastapi.testclient`**
   - *Observation*: Starlette `1.10.0` warns that `httpx` with `starlette.testclient` is deprecated in favor of `httpx2`.
   - *Recommendation*: Monitor FastAPI/Starlette compatibility in future dependency updates; no code change required now.

## Security, Architecture & Dead Code Checks
- **Secrets & `.gitignore`**: Verified `.env` and `*.db` are excluded in [.gitignore](file:///c:/Users/leono/Proyectos/uc_christus_challenge/.gitignore); [.env.example](file:///c:/Users/leono/Proyectos/uc_christus_challenge/.env.example) contains only safe local defaults.
- **Hexagonal Isolation**: [src/urgencia/dominio/__init__.py](file:///c:/Users/leono/Proyectos/uc_christus_challenge/src/urgencia/dominio/__init__.py) has zero imports from FastAPI, `sqlite3`, `httpx`, or `pydantic_settings`.
- **Dead Code**: None detected across `src/` or `tests/`.

## Prioritized Action Plan
1. Add `cli.py` unit tests (mocking `uvicorn.run`) and invalid `tiempos_objetivo.json` structure test to bring `src/` coverage above 90% (excluding `__main__.py` entrypoints).
2. Proceed to `/openspec-archive-change` once satisfied.
