# Design

## Context

See `proposal.md` for motivation and scope. Currently the repository contains only documentation, OpenSpec configuration, and challenge fixtures (`05_urgencia/`). This design establishes the `src/`-layout Python 3.12 packaging, `pydantic-settings` configuration, hexagonal package boundaries, and minimal FastAPI/CLI entrypoints required before implementing `RT-02` through `RT-06`.

## Goals / Non-Goals

**Goals:**
- Establish `pyproject.toml` with `src/` package discovery (`urgencia` and `simulador_camas`), Python `>=3.12`, pinned minimum dependencies, `pytest`, and `ruff` configuration.
- Enforce Clean/Hexagonal Architecture boundaries from day one (`dominio/` has zero imports from `fastapi`, `sqlite3`, `httpx`, or `pydantic_settings`).
- Provide validated `pydantic-settings` configuration classes for `urgencia` and `simulador_camas`, loading `RUTA_TIEMPOS_OBJETIVO` cleanly.
- Provide runnable CLI/Uvicorn entrypoints (`python -m urgencia servir`, `python -m simulador_camas`) and a minimal `GET /salud` endpoint for smoke testing.

**Non-Goals:**
- Implementing SQLite connection management or SQL migrations (`RT-02`).
- Defining domain port protocols or test doubles (`RT-03`), state machine rules (`RT-04`), or injectable clocks (`RT-06`).
- Implementing business endpoints (`/eventos`, `/cola`, `/asignar`, etc.).

## Decisions

1. **Use `src/` layout with `setuptools` in `pyproject.toml`**
   - *Rationale*: Matches `docs/backend-standards.md` (`src/urgencia`, `src/simulador_camas`) and prevents accidental imports from the repository root during `pytest` runs.
   - *Alternative considered*: Flat root-level packages; rejected because it diverges from `docs/backend-standards.md` and risks import shadowing.

2. **Separate `Settings` classes via `pydantic-settings` (`BaseSettings`)**
   - *Rationale*: `urgencia/config.py` and `simulador_camas/config.py` validate their own environment variables independently so neither app couples to the other's settings. `SettingsConfigDict(env_file=".env", extra="ignore")` allows a shared `.env` file locally without failing on the other service's variables.
   - *Alternative considered*: Single shared config module; rejected because `urgencia` and `simulador_camas` run as separate processes (`architecture.md` D1).

3. **App factory pattern (`create_app()`) in `urgencia/api/app.py` and `simulador_camas/app.py`**
   - *Rationale*: Accepts optional settings injection for deterministic testing with FastAPI `TestClient` without mutating global environment variables.
   - *Alternative considered*: Module-level global `app = FastAPI()` with eager env loading; rejected because it makes config validation tests brittle.

4. **Bootstrap `GET /salud` returning `version_esquema: 0`**
   - *Rationale*: Aligns with `docs/api-spec.yml` `/salud` schema while keeping `RT-01` independent of `RT-02` (SQLite migrations). `RT-02` will wire the real `PRAGMA user_version` lookup into `/salud`.

## Risks / Trade-offs

- **[Risk] Empty `tests/` subdirectories or missing `__init__.py` causing pytest import issues** → **Mitigation**: Use `pythonpath = ["src"]` in `[tool.pytest.ini_options]` and include `tests/integracion/test_smoke_arranque.py` as an executable smoke suite.
- **[Risk] `RUTA_TIEMPOS_OBJETIVO` default path relative to CWD** → **Mitigation**: Default to `05_urgencia/tiempos_objetivo.json` per `docs/development_guide.md` and validate file existence and JSON structure at settings load time.
