# Proposal

## Why

The repository currently has documentation, OpenSpec configuration, and challenge fixtures (`05_urgencia/`), but no Python package structure, dependency manifest, validated configuration loader, or runnable service entrypoints. Establishing the `RT-01` project skeleton and configuration baseline unblocks all subsequent P0 technical enablers (`RT-02`, `RT-03`, `RT-04`, `RT-06`) and user stories.

## What Changes

- Declare Python 3.12+ packaging, runtime dependencies (`fastapi`, `pydantic`, `uvicorn`, `httpx`, `pydantic-settings`), and development tooling (`pytest`, `pytest-cov`, `ruff`) in `pyproject.toml`.
- Add `.env.example` with safe local defaults and `.gitignore` to prevent committing `.env`, virtual environments, or local SQLite database files.
- Create the hexagonal package skeleton for `urgencia` (`src/urgencia/{dominio,aplicacion,infraestructura,api}`) and the standalone `simulador_camas` package (`src/simulador_camas/`) with strict dependency boundaries.
- Implement validated `pydantic-settings` configuration for `urgencia` (`src/urgencia/config.py`) and `simulador_camas` (`src/simulador_camas/config.py`), including loading `RUTA_TIEMPOS_OBJETIVO` (`05_urgencia/tiempos_objetivo.json`).
- Provide minimal runnable entrypoints (`python -m urgencia servir` and `python -m simulador_camas`) and a bootstrap `GET /salud` endpoint aligned with `docs/api-spec.yml`.
- Add startup, configuration validation, and HTTP smoke tests under `tests/integracion/test_smoke_arranque.py`.

## Capabilities

### New Capabilities
- `project-bootstrap`: Clean Python 3.12 package layout, validated environment-based configuration for `urgencia` and `simulador_camas`, runnable CLI/HTTP entrypoints, and `GET /salud` startup smoke check.

### Modified Capabilities
- None.

## Scope & Traceability

- **In Scope (`RT-01`, Priority P0)**: Repository skeleton, dependency declaration, environment configuration, runnable startup commands, and startup smoke tests (`user-stories.md` §3 `RT-01`).
- **Out of Scope**:
  - Graphical User Interface (GUI), real hospital bed system integration, and user authentication (`05_urgencia/LEEME.txt`, `docs/backend-standards.md` §Overview).
  - SQLite schema and migrations (`RT-02`), port protocols and test doubles (`RT-03`), pure domain state machine (`RT-04`), injectable clocks (`RT-06`), and full API/simulator business endpoints (deferred to their respective changes).
- **Open Architectural Alignment Points (`docs/backend-standards.md`)**: None of the three open alignment points (temporal evaluation trigger, manual vs. automatic box assignment, unparseable event persistence) affect `RT-01`; they remain deferred to `RT-06`, `HU-01-03`, and `HU-05-*`.

## Impact

- **New files**: `pyproject.toml`, `.env.example`, `.gitignore`, `src/urgencia/**`, `src/simulador_camas/**`, `tests/**`.
- **Dependencies**: Installs `fastapi`, `pydantic`, `uvicorn`, `httpx`, `pydantic-settings`, `pytest`, `pytest-cov`, `ruff`.
- **Systems**: Local development and CI/test environments; no external services or database state modified yet.
