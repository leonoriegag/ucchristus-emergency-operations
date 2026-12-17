# Tasks

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Ensure Git repository is initialized (if not already initialized) and create feature branch `feature/rt-01-project-skeleton-backend` from main branch
- [x] 0.2 Verify branch creation and current branch status with `git status -sb`

## 1. Packaging, Environment Template, and Hexagonal Skeleton

- [x] 1.1 Create `pyproject.toml` with Python `>=3.12`, `src/` package discovery (`urgencia`, `simulador_camas`), runtime dependencies (`fastapi`, `pydantic`, `uvicorn`, `httpx`, `pydantic-settings`), dev dependencies (`pytest`, `pytest-cov`, `ruff`), and `pytest`/`ruff` config; verify `pip install -e ".[dev]"` succeeds in a clean venv
- [x] 1.2 Create `.env.example` with all `urgencia` and `simulador_camas` variables/defaults and `.gitignore` excluding `.venv/`, `.env`, `data/`, `*.db`, and cache directories; verify no secrets are tracked
- [x] 1.3 Create the hexagonal package skeleton under `src/urgencia/` (`__init__.py`, `dominio/`, `aplicacion/`, `infraestructura/persistencia/`, `infraestructura/camas/`, `api/rutas/`), `src/simulador_camas/`, and `tests/{unitarios,integracion,conector,simulador,extremo_a_extremo}/`; verify `python -c "import urgencia, simulador_camas"` succeeds

## 2. Configuration Validation (TDD)

- [x] 2.1 Write failing configuration tests in `tests/integracion/test_smoke_arranque.py` (`test_should_load_default_settings_when_env_is_unset`, `test_should_reject_invalid_settings_when_constraints_fail`) and verify they fail before implementation
- [x] 2.2 Implement `src/urgencia/config.py` and `src/simulador_camas/config.py` using `pydantic-settings` with startup constraint validation and `RUTA_TIEMPOS_OBJETIVO` loading; verify `pytest tests/integracion/test_smoke_arranque.py -k settings` passes

## 3. App Factories, Bootstrap `/salud`, and CLI Entrypoints (TDD)

- [x] 3.1 Write failing HTTP smoke tests in `tests/integracion/test_smoke_arranque.py` (`test_should_return_ok_when_calling_salud_endpoint`, `test_should_start_simulador_camas_app_when_initialized`) and verify they fail before implementation
- [x] 3.2 Implement `src/urgencia/api/rutas/salud.py`, `src/urgencia/api/app.py`, `src/urgencia/cli.py`, and `src/urgencia/__main__.py` (`python -m urgencia servir`), plus `src/simulador_camas/app.py` and `src/simulador_camas/__main__.py` (`python -m simulador_camas`); verify `pytest tests/integracion/test_smoke_arranque.py` passes

## 4. Review and Update Existing Unit Tests (MANDATORY)

- [x] 4.1 Review all tests in `tests/` for AAA structure, `test_should_<behavior>_when_<condition>` naming, and absence of real network/sleep side effects; verify `ruff check .` and `ruff format --check .` pass

## 5. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 5.1 Capture pre-test baseline (confirm no `data/urgencia.db` exists or record `PRAGMA user_version` if present)
- [x] 5.2 Run targeted smoke tests `pytest tests/integracion/test_smoke_arranque.py -v`
- [x] 5.3 Run full suite `pytest` and linter `ruff check .`
- [x] 5.4 Verify post-test state (confirm no unintended SQLite files or mutations remain; remove any temporary test artifacts)
- [x] 5.5 Create report `openspec/changes/rt-01-project-skeleton/specs/project-bootstrap/reports/YYYY-MM-DD-step-5-unit-test-and-db-verification.md`
- [x] 5.6 Mark Step 5 complete only after all tests pass, linter passes, and the report exists

## 6. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Start `python -m urgencia servir` (port `8000`) and `python -m simulador_camas` (port `8001`) in background test processes
- [x] 6.2 Execute `curl -i http://127.0.0.1:8000/salud` (expect `200 OK` and `{"estado":"ok","version_esquema":0,"ultimo_contacto_camas":null}`) and `curl -i http://127.0.0.1:8001/docs` (expect `200 OK`)
- [x] 6.3 Record executed `curl` commands and responses in the verification report
- [x] 6.4 Stop background service processes and confirm no stray test DB files remain

## 7. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 7.1 Run `pytest tests/extremo_a_extremo/` (confirming suite discovery/execution without errors; Playwright MCP is N/A as GUI is out of scope)
- [x] 7.2 Document the E2E execution outcome in the verification report

## 8. Update Technical Documentation (MANDATORY)

- [x] 8.1 Review `docs/development_guide.md` and `docs/backend-standards.md` against implemented `pyproject.toml`, `.env.example`, and entrypoints, updating any discrepancies
