# Spec Delta

## MODIFIED Requirements

### Requirement: Runnable Service Entrypoints and Health Smoke Check
Both `urgencia` (`python -m urgencia servir`) and `simulador_camas` (`python -m simulador_camas`) SHALL start cleanly and expose an HTTP health check aligned with `docs/api-spec.yml`.

#### Scenario: Health check returns 200 OK on urgencia startup
- **WHEN** a client sends `GET /salud` to the initialized `urgencia` application
- **THEN** the service responds with HTTP `200` and JSON `{"estado": "ok", "version_esquema": <int>, "ultimo_contacto_camas": null}` where `version_esquema` matches `PRAGMA user_version` (`>= 1` after `001_inicial.sql`)

#### Scenario: Bed simulator application boots cleanly
- **WHEN** the `simulador_camas` FastAPI application is initialized
- **THEN** it starts without errors and exposes OpenAPI documentation at `/docs`
