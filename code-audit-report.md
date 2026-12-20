# Code Audit Report — `uc_christus_challenge` (`urgencia` resilient bed connector)

- **Date:** 2026-12-19
- **Branch:** `feature/hu-05-01-resilient-bed-connector-backend`
- **Scope:** `HU-05-01` (`src/urgencia/aplicacion/asignacion_camas.py`, `src/urgencia/dominio/puertos.py` assignment DTOs/methods, `src/urgencia/infraestructura/persistencia/repositorio.py` assignment persistence, `tests/dobles.py`, `tests/unitarios/test_asignacion_resiliente.py`, `tests/integracion/test_asignacion_resiliente_sqlite.py`, `tests/conector/test_asignacion_resiliente_http.py`, `tests/unitarios/test_puertos_y_dobles.py` stubs)
- **Baseline:** `ruff check` on HU-05-01 paths (0 errors). `ruff format --check` would reformat 4 files. Targeted pytest: 19 passed, `asignacion_camas.py` 97% coverage (miss: `reintentos_max < 0`).

## Executive Summary

The HU-05-01 retry loop lives in the application layer, keeps `ConectorCamasHTTP.asignar_box` as a single `POST /asignar`, and persists each attempt after HTTP returns. SQL uses bound parameters. Hexagonal layering matches `docs/backend-standards.md`.

**Zero Critical** issues. **One High** mapping bug: every `ConflictoIntegridadError` from parent-row insert is labeled `paciente_desconocido`, including unique `(paciente_id, episodio)` clashes. Medium items are format drift, a second-round-trip after insert, and a stub that returns `None`.

Do **not** add `tenacity` or similar: the spec forbids backoff and requires an explicit attempt audit.

## File-by-File Findings (`HU-05-01`)

| File | Coverage | Security / Architecture | Findings |
|---|---|---|---|
| [`asignacion_camas.py`](src/urgencia/aplicacion/asignacion_camas.py) | 97% | HTTP outside write TX; retry set is `EstadoIntentoCamas`; no `sleep` | All integrity errors mapped to `paciente_desconocido`; `reintentos_max < 0` untested |
| [`puertos.py`](src/urgencia/dominio/puertos.py) | n/a (protocol) | New DTOs stay in domain; no I/O | Extra `obtener_asignacion_box` vs design’s three methods (justified by tests) |
| [`repositorio.py`](src/urgencia/infraestructura/persistencia/repositorio.py) | assignment methods | Parameterized SQL; `ON CONFLICT(clave) DO NOTHING` | Insert then separate read; unique `(paciente_id, episodio)` not distinguished from missing FK |
| [`dobles.py`](tests/dobles.py) | n/a | Snapshot rollback includes assignments | `ruff format` would wrap long lines |
| [`test_asignacion_resiliente.py`](tests/unitarios/test_asignacion_resiliente.py) | n/a | No 3–6 s sleeps; TX spy | Retry matrix complete |
| [`test_asignacion_resiliente_sqlite.py`](tests/integracion/test_asignacion_resiliente_sqlite.py) | n/a | FK + audit rows | Missing-patient path only covers absent `paciente` |
| [`test_asignacion_resiliente_http.py`](tests/conector/test_asignacion_resiliente_http.py) | n/a | MockTransport | `_run` types `handler`/`resultado` as `object` |
| [`test_puertos_y_dobles.py`](tests/unitarios/test_puertos_y_dobles.py) | n/a | Protocol stub | `asegurar_asignacion_box` returns `None` |

## Findings

### Critical

- None found.

### High Priority

1. **Integrity conflicts are all reported as `paciente_desconocido`**
   - **Location:** [`asignacion_camas.py:62-72`](src/urgencia/aplicacion/asignacion_camas.py)
   - **Issue:** `asegurar_asignacion_box` can fail on missing `paciente` FK **or** on `UNIQUE (paciente_id, episodio)` when a second `clave` is used for the same episode. Both become `ErrorAsignacionCamas(codigo="paciente_desconocido")`. Callers (and later HU-05-03) cannot tell a missing patient from a clave clash.
   - **Effort:** 20–30 min.
   - **Recommendation:** Inspect the SQLite message / constraint name, or catch FK vs unique separately in the adapter and raise distinct `codigo` values (`paciente_desconocido` vs `conflicto_asignacion`). Add a SQLite test that inserts one `asignacion_box` then retries with another `clave` for the same episode.

### Medium Priority

1. **Insert and fetch of `asignacion_box` use two connections**
   - **Location:** [`repositorio.py:141-157`](src/urgencia/infraestructura/persistencia/repositorio.py)
   - **Issue:** `_ejecutar_escritura` commits, then `obtener_asignacion_box` opens a new read. A failed follow-up read raises `ConflictoIntegridadError`, which the use case again maps to `paciente_desconocido`.
   - **Effort:** 15 min.
   - **Recommendation:** Return the row from the same write transaction (`INSERT … RETURNING` or `SELECT` inside `_write`).

2. **`ruff format` not applied to new files**
   - **Location:** `asignacion_camas.py`, `tests/dobles.py`, `test_asignacion_resiliente.py`, `test_asignacion_resiliente_sqlite.py`
   - **Issue:** `ruff check` is clean; `ruff format --check` wants 4 files reformatted. CI that runs format will fail.
   - **Effort:** 5 min (`ruff format` on those paths).

### Low Priority

1. **`reintentos_max < 0` is untested** (`asignacion_camas.py:59-60`).
2. **HTTP helper types** (`test_asignacion_resiliente_http.py:18-23`): `handler: object` and `tuple[..., object]` plus `type: ignore`. Use `Callable[[httpx.Request], httpx.Response]` and `ResultadoLlamadaResiliente`.
3. **Protocol stub returns `None`** (`test_puertos_y_dobles.py:132-134`) instead of `AsignacionBoxRegistro`.
4. **No pytest for `POST /asignaciones-box` 404** (curl-only in the OpenSpec report). Acceptable for this HU; one `TestClient` case would lock the out-of-scope route.

### Quick Wins (< 30 min)

- Run `ruff format` on the four files.
- Narrow integrity mapping (High #1) if HU-05-03 is next.
- Type the HTTP `_run` helper.

## Pattern Detection

- Retry policy is centralized; adapter stays single-POST — consistent with RT-03 D3.
- Persistence uses `BEGIN IMMEDIATE` helpers already used by other repository methods.
- Tests follow `test_should_<behavior>_when_<condition>` and AAA.

## Library Recommendations

- **Keep the hand-written retry loop.** `tenacity` / backoff libraries would hide per-attempt persistence and violate no-backoff / no circuit-breaker (D9).
- **Keep stdlib `sqlite3`.** No ORM is in the approved stack.
- **Keep sync `httpx`.** Matches the existing adapter and MockTransport tests.

## Prioritized Action Plan

| Priority | Item | Effort |
|---|---|---|
| High | Distinguish FK vs unique integrity errors | 20–30 min |
| Medium | Insert+read `asignacion_box` in one TX | 15 min |
| Medium | `ruff format` new files | 5 min |
| Low | Cover `reintentos_max < 0`; tighten HTTP test types | 15 min |

## Security

- No secrets in the change.
- Assignment SQL is parameterized; table names are literals.
- Auth remains out of scope for the challenge.

## Outcome

Safe to archive HU-05-01 after treating High #1 as known follow-up for HU-05-03, or fix it first if the next story will send a second `clave` for the same episode. Format drift should be cleaned before a format-gate CI job.
