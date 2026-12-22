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
- `EVALUACION_INTERVALO_SEG=10`
- `EVALUACION_AUTONOMA_HABILITADA=true` starts the HU-09 FastAPI **lifespan asyncio cycle** in the same process (not a separate OS worker). Ingest and GET do not persist SLA, escalation, or saturation. Set `false` to disable the cycle.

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

Useful HTTP contracts on `urgencia` (full schemas in `docs/api-spec.yml`):

- `GET /cola` — prioritized wait list (read-only)
- `GET /alertas` — persisted alerts (read-only)
- `POST /eventos` — ingest one event (does not call beds; does not run temporal evaluation)
- `POST /eventos/lote` — ingest a JSON array of events
- `POST /asignaciones-box` — request a box assignment (does not ingest events)
- `GET /salud` — liveness (`ultimo_contacto_camas` is always `null`)

There is **no** CLI `cola` command. Queue inspection is HTTP `GET /cola` only.

`urgencia` does **not** expose `GET /estado`. That route belongs to `simulador_camas`.

## Replay

The challenge dataset is `05_urgencia/eventos.jsonl`. The 12:00 oracle in `05_urgencia/ejemplos_aceptacion.json` uses corte `2026-12-16T12:00`. `cargar` reads the JSONL in file order (one transaction per line) and does not call the bed system or run temporal evaluation. Optional `--corte` skips lines whose `fecha_hora` is after that naive timestamp (`YYYY-MM-DDTHH:MM`).

```bash
python -m urgencia cargar 05_urgencia/eventos.jsonl --corte 2026-12-16T12:00
```

Then run one temporal evaluation cycle at that same corte. `--referencia` is a naive operational corte. If omitted, `Reloj.ahora()` is used (wall clock). For dataset replay always pass `--referencia`; do not rely on wall-clock ticks from the lifespan cycle:

```bash
python -m urgencia evaluar --referencia 2026-12-16T12:00
```

After load/eval, inspect the wait list and request boxes (HTTP only; there is no CLI `cola`):

- `GET /cola`
- `POST /asignaciones-box`

`scripts/verificar_ejemplos.py` loads the same JSONL through the 12:00 corte, evaluates at that referencia, and compares computed counts and queue rows to `ejemplos_aceptacion.json` (not hardcoded production figures):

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
- **No extra OS worker:** `urgencia` is still one process. When `EVALUACION_AUTONOMA_HABILITADA=true`, FastAPI lifespan starts an asyncio cycle (`EVALUACION_INTERVALO_SEG`) that calls `ejecutar_ciclo_temporal` with `Reloj.ahora()`. Dataset replay must use `evaluar --referencia`, not wall-clock ticks. Set the flag `false` to disable the cycle.
- **No `urgencia` `GET /estado`:** that route belongs to `simulador_camas`. Recovery of `PENDIENTE_DE_BOX` is a later `POST /asignaciones-box`, not an `urgencia` status query.
- **D7:** ingest and assignment are separate use cases.
- **Auth:** none. Local evaluation only.

**Two-hour bed outage:** JSONL `cargar`, `POST /eventos`, and `GET /cola` keep working and do not call `URL_CAMAS`. Failed or in-flight assignments remain `PENDIENTE_DE_BOX`. The HU-09 lifespan cycle evaluates wait time only; it does not assign boxes or call the bed system. Recovery is a later `POST /asignaciones-box` with the stored clave. Ingest is not blocked by bed downtime.

## AI

Implementation used AI agents (Cursor) under OpenSpec + LIDR Specboot (`openspec/`, `docs/`, `05_urgencia/`). Humans own review, scoring, and operational judgment. This README is the operator-facing map; it does not replace the specs.

## Limits

- No authentication, no multi-tenant isolation, no production hardening.
- Intended for **local / challenge evaluation** only — not a hospital network.
- No GUI; no real HIS or real bed system.
- SQLite WAL file under `data/` (do not ship live DBs).
- Do not commit `.env` or database files.

### Delivery zip

If a ZIP package is required, exclude secrets, virtual environments, databases, `.git/`, `lidr-specboot/`, `.cursor/`, and `code-audit-report.md`.

From the repository root, generate the package with:

```bash
python scripts/empaquetar_entrega.py
```

The generated file is `entrega-uc-christus-urgencia.zip`. Verify that its size does not exceed the challenge's 50 MB limit before submitting it.

The public GitHub repository can be submitted directly; a ZIP is not required when providing a repository URL.
