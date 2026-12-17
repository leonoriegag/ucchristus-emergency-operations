# project-bootstrap Specification

## Purpose

Provides the foundational Python 3.12 project layout, validated environment-based configuration, runnable service entrypoints, and startup health check for `urgencia` and `simulador_camas`.

## Requirements

### Requirement: Clean Dependency Installation
The project SHALL declare all Python 3.12+ runtime and development dependencies in `pyproject.toml` so they install cleanly in an isolated virtual environment.

#### Scenario: Editable installation with dev extras
- **WHEN** a developer runs `pip install -e ".[dev]"` in a clean Python 3.12 virtual environment
- **THEN** both `urgencia` and `simulador_camas` packages and all runtime and development tools (`pytest`, `ruff`) are installed without errors

### Requirement: Environment-Based Configuration Validation
The system SHALL load all runtime settings for `urgencia` and `simulador_camas` from environment variables or `.env`, validating types and constraints at startup, with `.env.example` providing safe defaults and no secrets committed.

#### Scenario: Default configuration loading
- **WHEN** settings are instantiated without custom environment overrides and `05_urgencia/tiempos_objetivo.json` exists
- **THEN** default values (`URGENCIA_BD="data/urgencia.db"`, `URL_CAMAS="http://localhost:8001"`, `CAMAS_TIMEOUT_SEG=3`, `CAMAS_REINTENTOS_MAX=2`, `SATURACION_UMBRAL_C3=5`, `SATURACION_VENTANA_MIN=60`) are loaded and validated

#### Scenario: Invalid configuration fails fast
- **WHEN** a configuration constraint is violated (e.g., negative `CAMAS_TIMEOUT_SEG`, `PROB_FALLO` outside `[0.0, 1.0]`, or missing `RUTA_TIEMPOS_OBJETIVO` file)
- **THEN** settings instantiation raises a validation error immediately at startup

### Requirement: Runnable Service Entrypoints and Health Smoke Check
Both `urgencia` (`python -m urgencia servir`) and `simulador_camas` (`python -m simulador_camas`) SHALL start cleanly and expose an HTTP health check aligned with `docs/api-spec.yml`.

#### Scenario: Health check returns 200 OK on urgencia startup
- **WHEN** a client sends `GET /salud` to the initialized `urgencia` application
- **THEN** the service responds with HTTP `200` and JSON `{"estado": "ok", "version_esquema": <int>, "ultimo_contacto_camas": null}` where `version_esquema` matches `PRAGMA user_version` (`>= 1` after `001_inicial.sql`)

#### Scenario: Bed simulator application boots cleanly
- **WHEN** the `simulador_camas` FastAPI application is initialized
- **THEN** it starts without errors and exposes OpenAPI documentation at `/docs`
