# Design

## Context

See `proposal.md` for motivation. Spec deltas: `jsonl-cli-ingest`, `clock-and-temporal-evaluation`, `prioritized-queue-query`, `received-event-audit`, `event-validation-and-rejection`, `c3-saturation-alerts`.

Observed baseline on this close line:

- CLI (`src/urgencia/cli.py`) is `servir` and `evaluar` only. `evaluar` calls `ejecutar_ciclo_temporal` with `RelojSistema()`.
- `POST /eventos` uses `asyncio.to_thread(procesar_evento_crudo, ...)`. `POST /eventos/lote` still loops `procesar_evento_dict` on the event loop (`docs/api-spec.yml` contract already exists).
- Ingest never calls `ejecutar_evaluacion_temporal`. That function already accepts optional `referencia` (CA2 E2E uses it after ingest with `RelojFijo`).
- `RelojFijo` lives in `tests/dobles.py`, not in `src/`.
- Dataset: `05_urgencia/eventos.jsonl` (311 lines); `ejemplos_aceptacion.json` has `criterios_1_y_2` (11:05) and `dia_completo` (12:00, 161 events, 5 dups, four rejection ids, cola, 11 saturation timestamps including after 12:00).
- `scripts/verificar_ejemplos.py` is named in `docs/development_guide.md` and `docs/backend-standards.md` but is missing.
- CA2, CA5, CA6, Group 1 continuity tests exist under `tests/extremo_a_extremo/`. No named CA1/CA3/CA4 or 12:00 oracle tests.
- OpenSpec `hu-07-bed-simulator` task 7.1 is still open (dataset/CA/out-of-order). Do not archive it in this change.
- Alignment point 1 (GET read-only vs evaluation) is already resolved. Replay must not write on `GET /cola`.

## Goals / Non-Goals

**Goals:**

- CLI JSONL adapter over existing `procesar_evento_*`; one transaction per line.
- Deterministic replay: ingest then `ejecutar_evaluacion_temporal(..., referencia=corte)` with a test-injected `Reloj`, never `datetime.now()` as the SLA corte.
- File-backed oracles for 11:05 and 12:00; second replay for the saturation list.
- HU-08-03 command = `pytest tests/extremo_a_extremo/ tests/integracion/test_asignar_box_sqlite.py` (CA1–CA6 plus existing box-exclusivity concurrency).
- RT-08 script computes figures from processing vs JSON; exit non-zero on mismatch.

**Non-Goals:**

- New domain transition or duplicate rules unless a CA fails (then the smallest existing-HU fix).
- Moving `RelojFijo` into `src/` as a public product clock.
- CLI `cola` (use `GET /cola` / `consultar_cola`).
- README / packaging (Group 3).
- Archiving `hu-07-bed-simulator` or merging `main`.
- Worker, `GET /estado` in `urgencia`, box release.

## Decisions

1. **Thin `cargar_jsonl` use case, CLI as adapter.** Iterate non-empty lines in file order. Valid JSON objects go to `procesar_evento_dict`; raw/unparseable lines go to `procesar_evento_crudo`. Optional `--corte`: skip only lines whose parseable `fecha_hora` is **after** the corte; unparseable lines are still processed so they count as rejected. Print one JSON object on stdout: `recibidos`, `aceptados`, `duplicados`, `rechazados` (list of `{event_id, motivo_codigo}`). Exit `0` if the file was read; non-zero on missing path / IO. Do not start uvicorn or the simulator.
   - Alternative: only HTTP lote. Rejected — HU-01-04 and challenge replay expect a file CLI; lote stays the HTTP path.
   - Alternative: subprocess `cargar` from E2E. Prefer calling the use case in tests with `RelojFijo` and a temp SQLite path; add one CLI parser/integration test that invokes `cli.main([...])`.

2. **Evaluation is never inside ingest.** After load, tests/script/operator call `ejecutar_evaluacion_temporal` (or `python -m urgencia evaluar --referencia YYYY-MM-DDTHH:MM`). `evaluar` without `--referencia` keeps `Reloj.ahora()`. `--referencia` passes the keyword already on `ejecutar_evaluacion_temporal`; still inject `RelojSistema` for any `ahora()` the cycle might read. `recibido_en` during CLI load may be wall clock; R7 and queue projection use event time + evaluation `referencia`.
   - Alternative: auto-eval at `--corte` inside `cargar`. Rejected — mixes D7/ingest with RT-06 and would surprise live operators loading a file during the day.
   - Alternative: wall-clock `evaluar` after load. Rejected — CA2 already fails that model.

3. **Oracles read `ejemplos_aceptacion.json`.** Tests and `scripts/verificar_ejemplos.py` load expected cola, counts, rejection ids, and saturation timestamps from that file. Production code MUST NOT embed 161 / 5 / the four ids / cola rows as constants.
   - Default script mode: ingest through 12:00, eval at 12:00, compare `dia_completo` (and optionally `criterios_1_y_2` as a named CA1 test, not necessarily the script default).
   - Flag `--saturacion-dia`: ingest through last listed saturation minute (`2026-12-16T18:14`), eval at each listed timestamp with injected clock (advance `RelojFijo` or pass `referencia=` each time). Do not require 12:00 eval to create 12:08–18:14 alerts.

4. **Reuse CA2/CA5/CA6 files.** New tests: CLI integration; CA1 (can share PAC-101..104 ingest with CA2 or a dedicated named test); 12:00 oracle; CA3 sequential duplicate; CA4 four ids; saturation-day. Box exclusivity concurrency stays in existing HU-05-03 tests under `tests/integracion/test_asignar_box_sqlite.py`; the documented HU-08-03 command MUST include that file so an evaluator who runs only the named command still hits concurrency. Do not rewrite those tests into `tests/extremo_a_extremo/`.

5. **Lote off the event loop if touched.** Wrap `post_eventos_lote` body in `asyncio.to_thread` (same pattern as `POST /eventos`). Do not change `LoteResponse` fields. No second batch API.

6. **Out-of-order JSONL lines.** Existing HU-06 / monotonicity. If 12:00 oracle fails because of those three lines, fix under current rejection/acceptance rules; do not add HU-08-04 as a new story.

7. **Git / HU-07.** Apply on `feature/cierre-p5-reproduccion-aceptacion-backend` from current close-line HEAD (`feature/cierre-p5-camas-continuidad-backend` or descendant). Do not merge `main`. After dataset E2E passes, HU-07 7.1 is *satisfiable*; checking that box and archiving `hu-07-bed-simulator` remain a **separate** user-requested step. Leave `code-audit-report.md` unstaged.

8. **Architectural alignment.** Replay is ingest (event `fecha_hora`) then write-path evaluation (injected corte). `GET /cola?referencia=` stays read-only (point 1). No bed calls from CLI (point 2).

## Risks / Trade-offs

- [Risk] `recibido_en` on CLI load is wall clock while SLA uses corte. → Mitigation: accepted; queue `espera_min` uses `triage_en` vs `referencia`, not `recibido_en`.
- [Risk] `--corte` skip vs unparseable lines without `fecha_hora`. → Mitigation: only skip when `fecha_hora` parses and is after corte; otherwise process.
- [Risk] Duplicate count 5 vs counting every `duplicado` row including reruns. → Mitigation: oracle compares one load of the official file through 12:00 against `duplicados_ignorados`; rerun tests are separate.
- [Risk] Saturation-day replay is slower (many eval ticks). → Mitigation: in-process SQLite + `RelojFijo`; no HTTP sleep; 11 timestamps plus ingest of 311 lines is acceptable.
- [Risk] `post_eventos_lote` `to_thread` changes TestClient behavior. → Mitigation: keep sequential processing; existing lote tests must still pass.
- [Risk] HU-07 7.1 checkbox still open after this change ships. → Mitigation: document that the E2E command now includes dataset/CA; archive is not this change.

## Migration Plan

No schema migration. Rollback is reverting CLI, script, and tests. Operator databases loaded with `cargar` remain valid event history; no backfill.

## Open Questions

None. CLI stdout is JSON (decision 1). CLI `cola` is out. Saturation list is the `--saturacion-dia` second replay.
