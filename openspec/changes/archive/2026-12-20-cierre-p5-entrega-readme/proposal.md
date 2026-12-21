# Proposal

## Why

The challenge requires a root README with the state model, design decisions, and AI use so an evaluator can install and run the service. Groups 1–2 left that file out; setup still lives in `docs/development_guide.md` and `pyproject.toml` advertises that guide as the package readme. RT-07 and “Qué entregas” are therefore unfinished.

## What Changes

- Add root `README.md` (English prose, Spanish contract identifiers) covering install, run both processes, JSONL load + injected-corte eval, `GET /cola`, `POST /asignaciones-box`, HU-08-03 test command, `scripts/verificar_ejemplos.py`, episode/box states, decisions (D7, clocks, no extra OS worker, HU-09 lifespan cycle when the flag is true, no `urgencia` `GET /estado`), AI use (LIDR Specboot / OpenSpec / Cursor), and no-auth local-only limits.
- Point `pyproject.toml` `[project].readme` at `README.md`.
- Point `docs/development_guide.md` at the root README as the evaluator entry.
- Document and run a delivery zip recipe (exclude `.venv`, `data/`, `*.db*`, `.env`); record size. If organizers publish a hard limit, match it; otherwise document the measured size.
- Add a small test that fails if required README headings or the HU-08-03 command string are missing.
- Answer the two-hour bed-outage defence question in one README paragraph (ingest continues; recovery is later `POST /asignaciones-box`).

## Capabilities

### New Capabilities

- `delivery-readme`: Root README is the evaluator contract for install, replay, tests, states, decisions, AI use, and delivery limits.

### Modified Capabilities

- None. `project-bootstrap` stays the install/config/health capability; this change does not alter those requirements.

## Impact

- **Code:** none in `src/` except metadata if `pyproject.toml` counts. Optional tiny `tests/` README heading check.
- **APIs:** none. No CLI `cola`. No `GET /registro` / `GET /pacientes/{id}`.
- **Docs:** `README.md` (new), `pyproject.toml`, `docs/development_guide.md`; `docs/data-model.md` / `docs/api-spec.yml` unchanged (link only).
- **Out of scope:** GUI, real bed system, authentication. Worker / circuit breaker / `GET /estado` in `urgencia`. Inventing HUs. Archiving `hu-07-bed-simulator` or `cierre-p5-camas-continuidad` unless asked. Committing `code-audit-report.md`. Merging `main`.
- **Git:** Apply on `feature/cierre-p5-entrega-readme-backend` from the current close-line HEAD (Group 2 descendant). Do not merge `main`.
