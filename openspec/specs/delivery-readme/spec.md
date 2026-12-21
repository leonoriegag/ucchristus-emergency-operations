# delivery-readme Specification

## Purpose

Gives an evaluator a root README that is enough to install, run, replay the dataset, and understand states, decisions, AI use, and delivery limits without inventing APIs.

## Requirements

### Requirement: Root README enables install and run
The repository SHALL contain a root `README.md` that a technical evaluator can follow to create a virtualenv, install `.[dev]`, configure `.env` from `.env.example`, and start `urgencia` and `simulador_camas`.

#### Scenario: Install and start from README
- **WHEN** an evaluator follows only the root README install and run sections
- **THEN** both processes start with documented ports and `URL_CAMAS` without reading other docs first

### Requirement: README documents replay and tests
The README SHALL document JSONL load with optional `--corte`, evaluation with `--referencia` vs live `evaluar`, `GET /cola`, `POST /asignaciones-box`, the HU-08-03 pytest command, and `scripts/verificar_ejemplos.py`.

#### Scenario: Replay commands are listed
- **WHEN** an evaluator opens the README replay and tests sections
- **THEN** they find `python -m urgencia cargar`, `evaluar --referencia`, `GET /cola`, `POST /asignaciones-box`, `pytest tests/extremo_a_extremo/ tests/integracion/test_asignar_box_sqlite.py`, and `python scripts/verificar_ejemplos.py` in those sections (not only under Run)

### Requirement: README documents states, decisions, AI, and limits
The README SHALL include episode and box state names from the data model, the main design decisions (ingest is not assignment; injectable clock; no separate OS worker process; HU-09 may run a FastAPI lifespan asyncio cycle when `EVALUACION_AUTONOMA_HABILITADA` is true; no `GET /estado` in `urgencia`), AI use for this project (OpenSpec, LIDR Specboot, Cursor), and that the service has no authentication and is for local evaluation only.

#### Scenario: Evaluator finds states and limits
- **WHEN** an evaluator reads the states, decisions, AI, and limits sections
- **THEN** they see `REGISTRADO` / `EN_COLA` / `EN_ATENCION` / `CERRADO`, box `SIN_ASIGNAR` / `PENDIENTE_DE_BOX` / `BOX_ASIGNADO`, no-auth local-only, and a short AI-use statement

#### Scenario: Two-hour bed outage is answered
- **WHEN** an evaluator looks for what happens if the bed system is down for two hours
- **THEN** the README states that ingest and the queue (`GET /cola`) continue and recovery is a later `POST /asignaciones-box` (the HU-09 lifespan cycle may keep calling `URL_CAMAS` until beds return)

### Requirement: Package metadata and zip exclude secrets
`pyproject.toml` SHALL name `README.md` as the project readme. Delivery zip SHALL be built with `python scripts/empaquetar_entrega.py` (stdlib `zipfile`). The recipe SHALL exclude `.venv`, `.env`, local SQLite files under `data/`, `.git/`, `code-audit-report.md`, tool caches (`__pycache__`, `.pytest_cache`, `.ruff_cache`), `lidr-specboot/`, and `.cursor/`.

#### Scenario: pyproject points at README
- **WHEN** an evaluator inspects `pyproject.toml`
- **THEN** `[project].readme` is `README.md`

#### Scenario: Zip does not include local databases
- **WHEN** the documented delivery zip is built
- **THEN** it does not contain `.env`, `*.db` files from `data/`, `.git/`, `code-audit-report.md`, `lidr-specboot/`, or `.cursor/`
