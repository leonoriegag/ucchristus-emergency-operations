# Tasks

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create feature branch `feature/cierre-p5-reproduccion-aceptacion-backend` from the current close-line HEAD (`feature/cierre-p5-camas-continuidad-backend` or descendant). Do not merge `main`. Verify `git branch --show-current` prints `feature/cierre-p5-reproduccion-aceptacion-backend`.
- [x] 0.2 Confirm `code-audit-report.md` remains a local working-tree file, unstaged unless the user later asks otherwise, and is not overwritten, discarded, or added to this change's commits.

## 1. JSONL CLI ingest (TDD, HU-01-04)

- [x] 1.1 Add failing tests in `tests/integracion/` (new file) that call the load use case with `RelojFijo` and a temp SQLite DB: empty file (summary zeros, exit 0); one valid `llegada` (`aceptados` 1); unparseable line then valid line (process continues); same file loaded twice (second pass `duplicados`, no second transitions); missing path (non-zero exit). Verify `pytest` on that file fails before `cargar_jsonl` / CLI `cargar` exist.
- [x] 1.2 Implement `cargar_jsonl` in `src/urgencia/aplicacion/` over `procesar_evento_dict` / `procesar_evento_crudo` (file order, one transaction per line, `--corte` skip only parseable `fecha_hora` after corte) and wire `python -m urgencia cargar <jsonl> [--corte YYYY-MM-DDTHH:MM]` in `cli.py` to print one JSON summary and not call beds or `ejecutar_evaluacion_temporal`. Verify 1.1 tests pass and `cli.main(["cargar", ...])` is covered.
- [x] 1.3 Add a test that load with no bed listener still accepts events and sends zero `POST /asignar`; verify `pytest` on that case. Do not add CLI `cola`.

## 2. Injected-corte evaluation (TDD, R7)

- [x] 2.1 Add a failing test that ingesting events through `2026-12-16T12:00` without a later evaluation writes zero `tiempo_excedido` / `escalamiento` / `saturacion` from the load itself; verify `pytest` fails only if ingest currently evaluates.
- [x] 2.2 Add `evaluar --referencia YYYY-MM-DDTHH:MM` so `ejecutar_evaluacion_temporal` receives that `referencia`; without the flag keep `Reloj.ahora()`. Verify a test that two wall clocks do not change SLA rows when `referencia` is the corte, and that `evaluar` without the flag does not require a dataset corte.
- [x] 2.3 If `POST /eventos/lote` is touched, wrap processing in `asyncio.to_thread` without changing `LoteResponse`; verify existing lote tests still pass.

## 3. CA1, CA3, CA4, and 12:00 oracle (TDD, HU-08-03)

- [x] 3.1 Add a named E2E test for CA1: ingest PAC-101..104 through `2026-12-16T11:05`, evaluate at that corte, `GET /cola?referencia=` matches `criterios_1_y_2.cola_esperada` **read from** `05_urgencia/ejemplos_aceptacion.json`. Reuse CA2 file or add `test_ca1_cola.py`; do not duplicate CA2 assertions. Verify `pytest` on that test.
- [x] 3.2 Add E2E for `dia_completo` at 12:00: load official JSONL with corte 12:00, evaluate at 12:00, compare `recibidos` / `duplicados` / `rechazados` ids / `cola` to `dia_completo` **from the JSON file**. Verify `pytest` fails before the replay is wired, then passes. Production code must not hardcode 161, 5, or the four ids.
- [x] 3.3 Add E2E CA3 (sequential same `event_id` → `duplicado`, no second transition) and CA4 (`EV-9001`, `EV-9003`, `EV-9004`, `EV-0111` in `rechazados` from the file). Verify `pytest` on those tests. If out-of-order JSONL lines break 3.2, fix under existing HU-06 rules only.

## 4. Saturation-day second replay and RT-08 script

- [x] 4.1 Add an E2E that ingest through 12:00 plus eval at 12:00 does **not** persist saturation `emitida_en` after 12:00, and a second replay ingesting through `2026-12-16T18:14` with evaluation at each `alertas_saturacion_a_lo_largo_del_dia` timestamp (injected clock) matches those `emitida_en` values from the JSON file. Verify `pytest` on that test. Do not sleep wall-clock minutes.
- [x] 4.2 Add `scripts/verificar_ejemplos.py` that loads JSONL, evaluates at 12:00, compares to `dia_completo` from the file, exits non-zero on mismatch with expected vs actual printed; add `--saturacion-dia` for the 11 timestamps. Add a test that a swapped cola order fails the script. Verify `python scripts/verificar_ejemplos.py` against a temp DB succeeds on the real dataset after 3.2 passes.

## 5. Review and Update Existing Unit Tests (MANDATORY)

- [x] 5.1 Review `tests/extremo_a_extremo/test_ca2_escalamiento.py`, `test_ca5_ca6_asignacion_box.py`, Group 1 continuity/recovery tests, lote HTTP tests, and `tests/unitarios/` temporal/ingest tests for compatibility. Verify `pytest tests/extremo_a_extremo/test_ca2_escalamiento.py tests/extremo_a_extremo/test_ca5_ca6_asignacion_box.py tests/integracion/test_continuidad_camas_caidas.py` still passes and CA5/CA6 were not rewritten.

## 6. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 6.1 Capture a pre-test SQLite baseline when `data/urgencia.db` exists (`PRAGMA user_version` and row counts for `paciente`, `evento_recibido`, `alerta`, `cambio_estado`).
- [x] 6.2 Run targeted pytest for CLI load, new E2E CA/oracle/saturation tests, and `tests/unitarios/` ingest/temporal modules; verify they pass.
- [x] 6.3 Run `pytest` and `ruff check .` and verify zero failures and zero lint errors.
- [x] 6.4 Re-check the SQLite baseline from 6.1 and restore it if any value changed.
- [x] 6.5 Create `openspec/changes/cierre-p5-reproduccion-aceptacion/specs/cierre-p5-reproduccion-aceptacion/reports/YYYY-MM-DD-step-6-unit-test-and-db-verification.md` with commands, results, and database comparison.
- [x] 6.6 Mark this step complete only after the tests pass, the database matches the baseline, and the report file exists.

## 7. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 7.1 Start `urgencia` against a temporary SQLite file (simulator not required for ingest). The agent must execute this. Do not touch `code-audit-report.md`.
- [x] 7.2 With `curl`, `POST /eventos/lote` a small mix (valid, duplicate, invalid), then `GET /cola?referencia=...` after `python -m urgencia evaluar --referencia ...` on that DB; verify lote HTTP 200 summary fields unchanged and GET does not write alerts. Optionally run `python -m urgencia cargar` on a tiny JSONL against the same DB.
- [x] 7.3 Append the `curl`/CLI commands and responses to the step 6 report, stop the process, and delete the temporary `urgencia` database.

## 8. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 8.1 Run `pytest tests/extremo_a_extremo/ tests/integracion/test_asignar_box_sqlite.py` as the HU-08-03 command (CA1–CA6, 12:00 oracle, CA3/CA4, saturation-day, Group 1 continuity/recovery, box-exclusivity concurrency). GUI/Playwright does not apply. Record pass/fail in the step 6 report. Injected clock only; no real 6 s sleeps.
- [x] 8.2 Run `python scripts/verificar_ejemplos.py` (and `--saturacion-dia` if not already covered by 8.1) and record exit code and mismatch output in the report.

## 9. Update Technical Documentation (MANDATORY)

- [x] 9.1 Update `docs/development_guide.md`: uncomment/document `python -m urgencia cargar` and `--corte`; document eval-after-ingest with `--referencia` / injected clock vs live `evaluar`; document `pytest tests/extremo_a_extremo/ tests/integracion/test_asignar_box_sqlite.py` as HU-08-03; document `scripts/verificar_ejemplos.py`. Leave CLI `cola` unimplemented (use `GET /cola`). Do not create README root (Group 3).
- [x] 9.2 Update `docs/backend-standards.md` CLI tree (`servir`, `cargar`, `evaluar`) vs reality; note lote `to_thread` if implemented. Leave `docs/data-model.md` unchanged unless a schema actually changed. Update `docs/api-spec.yml` only if lote contract comments need the off-loop note.
- [x] 9.3 State that HU-07 task 7.1 is now evidenced by the dataset E2E command on this branch, but do **not** archive `hu-07-bed-simulator` in this change. Do not edit `code-audit-report.md`.

## 10. Adversarial proofs (post-review)

- [x] 10.1 Strengthen the JSONL load bed test so `ConectorCamasHTTP.asignar_box` and `httpx.Client.post` are never called (zero `POST /asignar`). Keep the temporal-eval spy. Verify `pytest` on that case.
- [x] 10.2 Add CLI tests: `evaluar` without `--referencia` forwards `referencia=None`; `cargar` without `--corte` processes a line whose `fecha_hora` is after 12:00. Verify `pytest` on those cases.
- [x] 10.3 Document the HU-08-03 command as `pytest tests/extremo_a_extremo/ tests/integracion/test_asignar_box_sqlite.py` (CA1–CA6 plus box-exclusivity concurrency). Run that integration file and record the command in `docs/development_guide.md` and `docs/backend-standards.md`.
- [x] 10.4 Add named tests: later JSONL line with earlier `fecha_hora` is rejected under existing monotonicity and load continues; load writes zero `cambio_estado` rows with `tipo='escalamiento'`. Map invalid `--corte`/`--referencia` to CLI exit 1. Map oracle-file `KeyError` / JSON decode errors in `verificar_ejemplos.py` to exit 2. Verify `pytest` on those cases.
- [x] 10.5 Run targeted pytest for the new cases, `ruff check .`, and `pytest tests/integracion/test_asignar_box_sqlite.py`. Do not edit `code-audit-report.md`.

## 11. Verify/adversarial follow-up (suggestions)

- [x] 11.1 Align `proposal.md` and task 8.1 with the documented HU-08-03 command `pytest tests/extremo_a_extremo/ tests/integracion/test_asignar_box_sqlite.py`.
- [x] 11.2 Add CLI tests: `main(["cargar", empty])` exits 0 with a zero JSON summary; `main(["cargar", jsonl])` without `--corte` processes a line whose `fecha_hora` is after `2026-12-16T12:00`. Verify `pytest` on those cases. Do not edit `code-audit-report.md`.

## Workflow follow-up

- Do not Apply Group 3 (`cierre-p5-entrega-readme`) in this change.
- Do not archive `hu-07-bed-simulator` until the user asks after 8.1 passes.
- Do not merge `main`. Do not commit `code-audit-report.md`.
- Do not run Verify, Code Auditing, Adversarial Review, Archive, or Commit until the user asks.
