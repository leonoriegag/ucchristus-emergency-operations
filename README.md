# Emergency Triage & Bed Assignment (`urgencia`)

Challenge UC CHRISTUS **Problema 5**. This repository is a local evaluation service: HTTP APIs, a JSONL CLI, SQLite persistence, and a standalone bed simulator. There is no GUI and no authentication.

Identifiers, rejection codes, and HTTP paths stay in Spanish as required by `05_urgencia/`. Prose in this file is English.

- Data model: [`docs/data-model.md`](docs/data-model.md)
- OpenAPI: [`docs/api-spec.yml`](docs/api-spec.yml)
- Developer depth (venv, pytest, env vars): [`docs/development_guide.md`](docs/development_guide.md)

## Install

Python **3.12**. Create a venv, then install the project editable with dev extras:

```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows PowerShell:
.venv\Scripts\Activate.ps1

pip install -e ".[dev]"
```

Copy [`.env.example`](.env.example) to `.env` and adjust paths if needed. Defaults:

- `URGENCIA_BD=data/urgencia.db`
- `URL_CAMAS=http://localhost:8001`
- `EVALUACION_AUTONOMA_HABILITADA=true` (HU-09 FastAPI **lifespan asyncio cycle** plus in-request evaluation; not a separate OS worker). Set `false` to disable the cycle.

## Run

Start the triage API (binds `127.0.0.1:8000` by default):

```bash
python -m urgencia servir
```

Start the bed simulator in another terminal (`127.0.0.1:8001` by default):

```bash
python -m simulador_camas
```

Health check (optional):

```bash
curl http://127.0.0.1:8000/salud
```

Useful HTTP contracts (full schemas in `docs/api-spec.yml`):

- `GET /cola` — prioritized wait list
- `POST /eventos` — ingest one event
- `POST /asignaciones-box` — request a box assignment (does not ingest events)
- `GET /salud` — liveness

There is **no** CLI `cola` command. Queue inspection is HTTP `GET /cola` only.

`urgencia` does **not** expose `GET /estado`. That route belongs to `simulador_camas`.

## Replay

Load a UTF-8 JSONL dataset (skip lines after `--corte` when provided):

```bash
python -m urgencia cargar 05_urgencia/ejemplos/dia_completo.jsonl --corte 2026-01-15T12:00
```

Run one temporal evaluation cycle. `--referencia` is a naive operational corte (`YYYY-MM-DDTHH:MM`). If omitted, `Reloj.ahora()` is used (wall clock). For dataset replay always pass `--referencia`; do not rely on wall-clock ticks from the lifespan cycle:

```bash
python -m urgencia evaluar --referencia 2026-01-15T12:00
```

After load/eval, inspect the wait list and request boxes (HTTP only; there is no CLI `cola`):

- `GET /cola`
- `POST /asignaciones-box`

Challenge example check:

```bash
python scripts/verificar_ejemplos.py
```

## Tests

HU-08-03 (box assignment + E2E, including concurrent assignment):

```bash
pytest tests/extremo_a_extremo/ tests/integracion/test_asignar_box_sqlite.py
```

Full suite and lint:

```bash
pytest
ruff check .
```

## States

| Field | Values |
|---|---|
| `paciente.estado` | `REGISTRADO` → `EN_COLA` → `EN_ATENCION` → `CERRADO` |
| `paciente.estado_box` | `SIN_ASIGNAR`, `PENDIENTE_DE_BOX`, `BOX_ASIGNADO` |
| `asignacion_box.estado` | `EN_CURSO`, `BOX_ASIGNADO`, `PENDIENTE_DE_BOX`, `ANULADA` |

Assignment is **not** ingest (D7). `POST /eventos` never calls the bed system. `POST /asignaciones-box` uses idempotency key `box:{paciente_id}:{triage_event_id}`. Only `BOX_ASIGNADO` occupies a box label.

## Decisions

- **Clocks:** event `fecha_hora` is naive local time. Evaluation corte is injectable (`--referencia` or `Reloj`); production default is wall clock.
- **No extra OS worker:** `urgencia` is still one process. When `EVALUACION_AUTONOMA_HABILITADA=true`, FastAPI lifespan starts an asyncio cycle (`EVALUACION_INTERVALO_SEG`) that calls `ejecutar_ciclo_temporal` on wall clock, and ingest requests may also evaluate. Set the flag `false` to disable the cycle.
- **No `urgencia` `GET /estado`:** bed occupancy is queried only when assigning boxes, against `simulador_camas`.
- **D7:** ingest and assignment are separate use cases.
- **Auth:** none. Local evaluation only.

**Two-hour bed outage:** JSONL `cargar`, `POST /eventos`, and `GET /cola` keep working. Failed or in-flight assignments remain `PENDIENTE_DE_BOX`. The HU-09 lifespan cycle may keep calling `URL_CAMAS` until beds return. Recovery is a later `POST /asignaciones-box` (or wait for that cycle). Ingest is not blocked by bed downtime.

## AI

Implementation used AI agents (Cursor) under OpenSpec + LIDR Specboot (`openspec/`, `docs/`, `05_urgencia/`). Humans own review, scoring, and operational judgment. This README is the operator-facing map; it does not replace the specs.

## Limits

- No authentication, no multi-tenant isolation, no production hardening.
- Intended for **local / challenge evaluation** only — not a hospital network.
- No GUI; no real HIS or real bed system.
- SQLite WAL file under `data/` (do not ship live DBs).
- Do not commit `.env` or database files.

### Delivery zip

Exclude secrets, venvs, databases, `.git/`, `lidr-specboot/`, `.cursor/`, and `code-audit-report.md`. From the repository root:

```bash
python scripts/empaquetar_entrega.py
```

Organizers have not published a zip size cap; use the measured byte size of `entrega-uc-christus-urgencia.zip` after running the command above.
