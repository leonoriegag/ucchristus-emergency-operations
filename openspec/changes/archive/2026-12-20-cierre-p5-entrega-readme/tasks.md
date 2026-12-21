# Tasks

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create feature branch `feature/cierre-p5-entrega-readme-backend` from the current close-line HEAD (Group 2 descendant). Do not merge `main`. Verify `git branch --show-current` prints `feature/cierre-p5-entrega-readme-backend`.
- [x] 0.2 Confirm `code-audit-report.md` remains unstaged unless the user later asks otherwise.

## 1. README heading contract (TDD, RT-07)

- [x] 1.1 Add a failing test (e.g. `tests/unitarios/test_readme_entrega.py`) that requires root `README.md` to contain documented headings (Install, Run, Replay, Tests, States, Decisions, AI, Limits) and the HU-08-03 command `pytest tests/extremo_a_extremo/ tests/integracion/test_asignar_box_sqlite.py`. Verify `pytest` on that file fails before `README.md` exists.
- [x] 1.2 Write root `README.md` (English prose, Spanish identifiers) covering venv + `pip install -e ".[dev]"`, `.env.example`, `python -m urgencia servir`, `python -m simulador_camas`, `cargar`/`evaluar --referencia`, `GET /cola`, `POST /asignaciones-box`, HU-08-03 command, `scripts/verificar_ejemplos.py`, episode/box states, D7/clocks/no worker/no `urgencia` `GET /estado`/HU-09 flag, AI use, no-auth local-only, two-hour bed-outage answer. Link `docs/data-model.md` and `docs/api-spec.yml`. Do not add CLI `cola`. Verify 1.1 tests pass.
- [x] 1.3 Set `pyproject.toml` `[project].readme` to `README.md` and add a one-line pointer in `docs/development_guide.md` to the root README. Verify the toml field and the pointer exist.

## 2. Delivery zip recipe

- [x] 2.1 Document a zip command in the README that excludes `.venv`, `.env`, `data/`, and `*.db*`. Run it (agent), list archive members to confirm no `.env` or `data/*.db`, record byte size in the step 6 report. If organizers publish a size cap, match it; otherwise record the measured size as the assumption.

## 3. Review and Update Existing Unit Tests (MANDATORY)

- [x] 3.1 Confirm no production `src/` behaviour change. Run `pytest tests/unitarios/test_readme_entrega.py tests/unitarios/test_cli.py` and verify they pass.

## 4. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 4.1 Capture a pre-test SQLite baseline when `data/urgencia.db` exists (`PRAGMA user_version` and row counts).
- [x] 4.2 Run targeted pytest for the README test and CLI `--help` path; verify they pass.
- [x] 4.3 Run `pytest` and `ruff check .` and verify zero failures and zero lint errors.
- [x] 4.4 Re-check the SQLite baseline from 4.1 and restore it if any value changed.
- [x] 4.5 Create `openspec/changes/cierre-p5-entrega-readme/specs/cierre-p5-entrega-readme/reports/YYYY-MM-DD-step-4-unit-test-and-db-verification.md` with commands, results, zip size, and database comparison.
- [x] 4.6 Mark this step complete only after the tests pass, the database matches the baseline, and the report file exists.

## 5. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 5.1 No API contract change. Agent must still execute README-documented smoke: `python -m urgencia servir --help`, `cargar --help`, `evaluar --help`. Optionally start `urgencia` on a temp DB and `curl` `GET /salud` as written in README. Do not add endpoints. Do not touch `code-audit-report.md`.
- [x] 5.2 Append command output to the step 4 report and stop any temp server; delete the temp DB.

## 6. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Run `pytest tests/extremo_a_extremo/` (compatibility; GUI/Playwright does not apply). Record pass/fail in the step 4 report.

## 7. Update Technical Documentation (MANDATORY)

- [x] 7.1 Confirm `docs/data-model.md` and `docs/api-spec.yml` were not edited (link-only). Confirm `docs/backend-standards.md` still points no-auth at README. Do not edit `code-audit-report.md`.

## Workflow follow-up

- Do not invent HUs or CLI `cola`.
- Do not archive `hu-07-bed-simulator` or `cierre-p5-camas-continuidad` in this change unless the user asks.
- Do not merge `main`. Do not commit `code-audit-report.md`.
- Do not run Verify, Code Auditing, Adversarial Review, Archive, or Commit until the user asks.

## 8. Review follow-up (verify suggestions + adversarial next steps)

- [x] 8.1 Align delta spec/design: HU-09 lifespan cycle vs “no OS worker”; Replay section must list `GET /cola` and `POST /asignaciones-box`; zip excludes `.git/` and `code-audit-report.md`.
- [x] 8.2 Update README: HU-09 wording, Replay HTTP lines, states table, outage mentions `GET /cola`, AI names Cursor, tighter zip skip list. Add `entrega-uc-christus-urgencia.zip` to `.gitignore`.
- [x] 8.3 Rebuild the zip; confirm namelist has no `.git/`, `.env`, `data/*.db`, or `code-audit-report.md`; record the new byte size in the step 4 report.
- [x] 8.4 Strengthen `tests/unitarios/test_readme_entrega.py` (`test_should_*`) for Replay contracts, `cargar`/`--referencia`, zip skip tokens, and outage recovery. Run that file plus `ruff check` on it.

## 9. Optional zip script (adversarial gaps)

- [x] 9.1 Add `scripts/empaquetar_entrega.py` (`zipfile`) excluding `.venv`, `data/`, `.env`, `*.db*`, `.git/`, `code-audit-report.md`, caches, `lidr-specboot/`, `.cursor/`. Point README at `python scripts/empaquetar_entrega.py`.
- [x] 9.2 Test: build a zip from a miniature tree under `tmp_path` and assert forbidden members are absent. README test asserts the script command. Run those tests and `ruff check` on the new files.
- [x] 9.3 Rebuild the workspace zip with the script; record byte size and namelist checks in the step 4 report. Do not edit `code-audit-report.md`.
