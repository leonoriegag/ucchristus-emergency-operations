# Design

## Context

See `proposal.md` for motivation. Spec delta: `delivery-readme`.

Observed baseline:

- No root `README.md`. `pyproject.toml` `readme = "docs/development_guide.md"`.
- CLI: `servir`, `cargar`, `evaluar` (`--corte`, `--referencia`). No `cola`.
- HU-08-03 command: `pytest tests/extremo_a_extremo/ tests/integracion/test_asignar_box_sqlite.py`.
- Architecture.md D6 (no background eval) is stale vs HU-09 `EVALUACION_AUTONOMA_HABILITADA`.
- Challenge zip size cap is not in this repo.

## Goals / Non-Goals

**Goals:**

- Short root README as evaluator contract; details stay in `docs/` via links.
- `pyproject.toml` readme field matches that file.
- Zip recipe + heading smoke test.

**Non-Goals:**

- New routes or CLI `cola`.
- Rewriting `architecture.md` wholesale (README must not copy stale D6 as current behaviour).
- Shipping `code-audit-report.md`.

## Decisions

1. **English README, Spanish identifiers.** Project documentation-standards win over a Spanish-only evaluator doc. Identifiers stay as in `05_urgencia/`.
   - Alternative: bilingual README. Rejected — duplication and drift.

2. **Thin README, fat links.** States as a compact table; schema in `docs/data-model.md`; HTTP in `docs/api-spec.yml`; env table in `docs/development_guide.md`.
   - Alternative: copy development_guide into README. Rejected — two sources of truth.

3. **Heading smoke test, not Playwright.** A unit test reads `README.md` and asserts required section titles, the HU-08-03 command, `cargar` / `--referencia`, Replay HTTP contracts, zip skip tokens, and the outage recovery line.
   - Alternative: no test. Rejected — RT-07 would regress silently.

4. **Zip via `scripts/empaquetar_entrega.py`, not a product CLI and not a multi-line `python -c`.** Stdlib `zipfile`; README documents `python scripts/empaquetar_entrega.py`. Excludes `.venv`, `data/`, `.env`, `*.db*`, `.git/`, `code-audit-report.md`, caches, `lidr-specboot/`, `.cursor/`. Tests build a miniature tree into `tmp_path` and assert namelist. Measured size is recorded when organizers publish no MB cap.
   - Alternative: inline `python -c`. Rejected — PowerShell breaks multi-line quoted `-c`.

5. **Apply from Group 2 HEAD.** Branch `feature/cierre-p5-entrega-readme-backend`. Do not merge `main`. Leave `code-audit-report.md` unstaged.

6. **Alignment.** No-auth is stated in README (backend-standards). No new bed HTTP. Clocks remain injectable; README tells operators to use `--referencia` for replay. “No worker” means no extra OS process; it does not deny the HU-09 FastAPI lifespan asyncio cycle when the flag is true.

## Risks / Trade-offs

- [Risk] README drifts from CLI. → Mitigation: smoke test on command strings; Apply verifies `--help`.
- [Risk] Zip includes `data/*.db` or `.git/`. → Mitigation: explicit exclude; inspect zip listing.
- [Risk] Stale D6 copied from architecture.md. → Mitigation: README describes HU-09 as a lifespan cycle (disable with the flag) plus `--referencia` for replay.
- [Risk] Unknown zip size cap. → Mitigation: measure and record; do not invent a number.

## Migration Plan

Docs-only. Rollback is deleting `README.md` and restoring `pyproject.toml` readme field.

## Open Questions

None for this change. Zip megabyte cap stays an Apply-time measurement if organizers have not published one.
