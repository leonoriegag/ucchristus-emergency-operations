# Code Audit Report

- **Date:** 2026-12-17
- **Scope:** `src/urgencia/`, `src/simulador_camas/`, `tests/`, `pyproject.toml`, `.env.example`, `.gitignore`
- **Baseline:**
  - `ruff check .` — All checks passed (0 errors)
  - `ruff format --check .` — 54 files already formatted
  - `pytest --cov=src --cov-report=term-missing` — 6 passed, 1 warning in 2.36s (`89%` total coverage: 102 statements, 11 missed)

## Executive Summary

The codebase (currently at the `RT-01` skeleton baseline, with `RT-02` in `openspec/changes/rt-02-sqlite-persistence/proposal.md`) is clean, well-typed, properly formatted, and compliant with `docs/backend-standards.md`. **No Critical or High Priority issues** were found. Two **Medium Priority** items (strict type validation on `tiempos_objetivo` values and `90%` coverage threshold accounting for `__main__.py`) and two **Low Priority** items were identified.

## Findings by Priority

### Critical
- None.

### High Priority
- None.

### Medium Priority

1. **Non-strict integer coercion in `UrgenciaConfig._load_tiempos_objetivo` ([src/urgencia/config.py#L46-L51](file:///c:/Users/leono/Proyectos/uc_christus_challenge/src/urgencia/config.py#L46-L51))**
   - *Observation*: `val = int(minutes)` silently coerces booleans (`True` -> `1`) and truncates floats (`10.9` -> `10`) or numeric strings instead of enforcing strict integer values in `tiempos_objetivo.json`.
   - *Recommendation*: Validate `isinstance(minutes, int) and not isinstance(minutes, bool)` before accepting the value.
   - *Effort*: Quick win (< 10 min).

2. **Total `src/` coverage at `89%` vs `>= 90%` target ([pyproject.toml](file:///c:/Users/leono/Proyectos/uc_christus_challenge/pyproject.toml), [src/urgencia/cli.py#L34](file:///c:/Users/leono/Proyectos/uc_christus_challenge/src/urgencia/cli.py#L34))**
   - *Observation*: `pytest --cov=src` reports `89%` (102 statements, 11 missed). Ten of the 11 missed statements are `__main__.py` module entrypoints (`src/urgencia/__main__.py` and `src/simulador_camas/__main__.py`), and 1 is the defensive `return 1` in `cli.py#L34`.
   - *Recommendation*: Add `[tool.coverage.run]` with `omit = ["src/*/__main__.py"]` in `pyproject.toml` (or `pragma: no cover` on `if __name__ == "__main__":` guards) so coverage metrics accurately reflect testable application modules.
   - *Effort*: Quick win (< 10 min).

### Low Priority

1. **`StarletteDeprecationWarning` in `TestClient` ([tests/integracion/test_smoke_arranque.py#L88-L108](file:///c:/Users/leono/Proyectos/uc_christus_challenge/tests/integracion/test_smoke_arranque.py#L88-L108))**
   - *Observation*: `fastapi.testclient.TestClient` emits `StarletteDeprecationWarning: Using 'httpx' with 'starlette.testclient' is deprecated; install 'httpx2' instead.`
   - *Recommendation*: Monitor FastAPI/Starlette dependency updates; no immediate code change required.

2. **Bootstrap `version_esquema=0` placeholder in `GET /salud` ([src/urgencia/api/rutas/salud.py#L18-L24](file:///c:/Users/leono/Proyectos/uc_christus_challenge/src/urgencia/api/rutas/salud.py#L18-L24))**
   - *Observation*: `version_esquema` is hardcoded to `0` pending `RT-02` SQLite persistence implementation.
   - *Recommendation*: Wire to live `PRAGMA user_version` during `RT-02`.

## Security, Architecture & Dead Code Checks

- **Security**: No hardcoded secrets, SQL injection, or XSS risks. `.env` and `*.db` are excluded in `.gitignore`, and `.env.example` contains only safe local defaults.
- **Hexagonal Isolation**: `src/urgencia/dominio/__init__.py` has zero imports from FastAPI, `sqlite3`, `httpx`, or `pydantic_settings`.
- **Dead Code**: None detected across `src/` or `tests/`.

## Prioritized Action Plan

1. *(Quick Win)* Tighten integer type check in `UrgenciaConfig._load_tiempos_objetivo` (`isinstance(minutes, int) and not isinstance(minutes, bool)`).
2. *(Quick Win)* Configure `[tool.coverage.run]` in `pyproject.toml` to omit `*/__main__.py` so coverage meets the `>= 90%` standard.
3. Proceed with `RT-02` planning (`specs`, `design`, `tasks`) and implementation to replace the `version_esquema=0` placeholder in `/salud`.
