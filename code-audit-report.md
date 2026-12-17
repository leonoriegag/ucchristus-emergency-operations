# Code Audit Report

- **Date:** 2026-12-17
- **Branch:** `feature/rt-03-ports-adapters-doubles-backend`
- **Scope:** `src/urgencia/`, `src/simulador_camas/`, `tests/` (post-`RT-03` implementation)
- **Baseline Checks:** `pytest --cov=src/urgencia` (**26 passed**, 0 failed, **95% coverage**), `ruff check .` (**All checks passed**)

---

## Executive Summary

The codebase is clean, modular, and strictly adheres to the Hexagonal Architecture boundaries defined in `docs/backend-standards.md` and `openspec/changes/rt-03-ports-adapters-doubles/`. No **Critical** or **High Priority** security, correctness, or concurrency issues were found. Two **Medium Priority** architectural/operational improvements and two **Low Priority** quick wins are documented below.

---

## Critical & High Priority Issues

None found.
- **SQL Injection:** All queries in `src/urgencia/infraestructura/persistencia/repositorio.py` and `bd.py` use parameterized `?` placeholders.
- **Domain Isolation:** `src/urgencia/dominio/puertos.py` has zero imports from `fastapi`, `sqlite3`, `httpx`, or wall-clock `datetime.now()`, enforced by AST inspection in `tests/unitarios/test_puertos_y_dobles.py`.
- **Secrets & Config:** All settings are loaded via `pydantic-settings` in `src/urgencia/config.py` with startup validation.

---

## Medium Priority Findings

### 1. Per-call `httpx.Client` instantiation in `ConectorCamasHTTP`
- **Location:** [conector_http.py](file:///c:/Users/leono/Proyectos/uc_christus_challenge/src/urgencia/infraestructura/camas/conector_http.py#L25-L38)
- **Observation:** `_build_client()` creates and closes a fresh `httpx.Client` on every `asignar_box` and `consultar_estado` call.
- **Impact:** Prevents TCP connection reuse across retries (up to 3 attempts in `HU-05-01`). Acceptable for current challenge volume, but suboptimal under repeated retries.
- **Recommendation (Effort: ~15 min):** Accept an optional shared `httpx.Client` or manage a persistent client instance with an explicit `close()` method wired to FastAPI lifespan in `HU-05`.

### 2. Unexercised non-transactional fallback branches in `RepositorioSQLite`
- **Location:** [repositorio.py](file:///c:/Users/leono/Proyectos/uc_christus_challenge/src/urgencia/infraestructura/persistencia/repositorio.py#L25-L44)
- **Observation:** Coverage on `repositorio.py` is 89%; lines 25, 33, and 43–44 (nested `ejecutar_en_transaccion` when `_conn` is already open, and standalone `actualizar_reloj_dominio` outside a transaction) are not covered by current tests.
- **Recommendation (Effort: ~10 min):** Add unit/integration assertions in `tests/integracion/test_repositorio_sqlite.py` covering both branches to reach 100% coverage.

---

## Low Priority / Quick Wins

1. **Remove `# type: ignore[no-untyped-def]` in test stub** ([test_puertos_y_dobles.py](file:///c:/Users/leono/Proyectos/uc_christus_challenge/tests/unitarios/test_puertos_y_dobles.py#L72)): Add explicit `Callable[[Repositorio], T]` annotation to `_DummyRepo.ejecutar_en_transaccion`.
2. **Add explicit non-negative version guard in `aplicar_migraciones`** ([bd.py](file:///c:/Users/leono/Proyectos/uc_christus_challenge/src/urgencia/infraestructura/persistencia/bd.py#L99)): Validate `version > 0` before formatting `PRAGMA user_version = {int(version)};` for defense in depth.

---

## Prioritized Action Plan

| Priority | Item | Target File | Effort |
|---|---|---|---|
| Medium | Reuse `httpx.Client` across retries (when wiring `HU-05`) | `src/urgencia/infraestructura/camas/conector_http.py` | 15 min |
| Medium | Cover non-tx fallback branches in `RepositorioSQLite` | `tests/integracion/test_repositorio_sqlite.py` | 10 min |
| Low | Replace `# type: ignore` with typed signature in `_DummyRepo` | `tests/unitarios/test_puertos_y_dobles.py` | 5 min |
| Low | Add `version > 0` guard in `aplicar_migraciones` | `src/urgencia/infraestructura/persistencia/bd.py` | 5 min |
