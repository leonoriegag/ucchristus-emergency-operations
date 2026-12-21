# Proposal

## Why

The evaluator must reproduce CA1–CA2 and the 12:00 `dia_completo` oracle from `05_urgencia/` without hardcoding counts. Group 1 closed bed continuity on this line, but `python -m urgencia cargar` does not exist, `scripts/verificar_ejemplos.py` is documented and missing, ingest does not run temporal evaluation, and `python -m urgencia evaluar` uses `RelojSistema`, so R7 replay would depend on wall clock. Named CA1, CA3, CA4, and the 12:00 cut are not a single documented suite.

## What Changes

- Add CLI `python -m urgencia cargar <jsonl>` (HU-01-04): UTF-8 JSONL, file order, one `procesar_evento_*` transaction per line, invalid lines counted without stopping the rest, computed summary `recibidos` / `aceptados` / `duplicados` / `rechazados`. Optional `--corte` filters by `fecha_hora` inclusive. Does not call the bed system or temporal evaluation.
- Replay R7 at an injected corte: after ingesting events with `fecha_hora <= corte`, call `ejecutar_evaluacion_temporal` with injected `Reloj` and/or `referencia` equal to that corte. Do not fold evaluation into `procesar_evento`. Live `servir` / HU-09 stay on `Reloj.ahora()`.
- Match `05_urgencia/ejemplos_aceptacion.json` by **reading the file**: CA1 queue at `2026-12-16T11:05` (`criterios_1_y_2`); `dia_completo` at `2026-12-16T12:00` (161 events, 5 ignored duplicates, rejections `EV-9001` / `EV-9003` / `EV-9004` / `EV-0111`, `cola_esperada`).
- Add CA3 (sequential same-`event_id` duplicates) and CA4 (those four dataset rejections) as automated E2E. Keep existing CA2, CA5, CA6 files; do not rewrite them.
- Make `pytest tests/extremo_a_extremo/ tests/integracion/test_asignar_box_sqlite.py` the HU-08-03 command (CA1–CA6, 12:00 oracle, plus existing box-exclusivity concurrency). Injected clock; no real 6 s sleeps.
- Add `scripts/verificar_ejemplos.py` (RT-08): figures from real processing vs the JSON file, not hardcoded gold. Second replay for `alertas_saturacion_a_lo_largo_del_dia` (11 timestamps, several after 12:00); do not claim a 12:00 evaluation emits 12:08–18:14 alerts.
- Offload `POST /eventos/lote` with `asyncio.to_thread` if that route is touched; do not invent a second batch API. Do not add CLI `cola` unless the oracle cannot use `GET /cola` / `consultar_cola` (default: skip `cola`).

Traceability: `user-stories.md` HU-01-04, HU-08-03, RT-08, HU-07 task 7.1 (dataset/E2E); original CA1–CA4, R7; `05_urgencia/eventos.jsonl`, `ejemplos_aceptacion.json`.

## Capabilities

### New Capabilities

- `jsonl-cli-ingest`: Operator JSONL load via `urgencia cargar`: file-order independent processing, `--corte` filter, computed summary, no bed calls, no temporal evaluation inside ingest.

### Modified Capabilities

- `clock-and-temporal-evaluation`: Dataset replay uses injected operational time equal to the corte **after** ingest; live HU-09 / `evaluar` without `--referencia` still uses `Reloj.ahora()`.
- `prioritized-queue-query`: Named CA1 at 11:05 and `dia_completo` cola at 12:00 must match `ejemplos_aceptacion.json` after injected-clock evaluation.
- `received-event-audit`: Dataset replay and CLI load produce computed duplicate/rejection counts (CA3 / `duplicados_ignorados`) without stopping the file.
- `event-validation-and-rejection`: CA4 dataset `event_id`s `EV-9001`, `EV-9003`, `EV-9004`, `EV-0111` are rejected under existing codes and appear in the load summary.
- `c3-saturation-alerts`: All-day saturation list is a **second** injected-clock replay (events through the last listed minute), not a side effect of the 12:00 cola oracle.

## Impact

- **Code:** `src/urgencia/cli.py` (`cargar`; optional `evaluar --referencia`); thin `src/urgencia/aplicacion/` JSONL iterator over `procesar_evento_dict` / `procesar_evento_crudo`; `scripts/verificar_ejemplos.py` (new). Call existing `ejecutar_evaluacion_temporal` after ingest. Possibly `src/urgencia/api/rutas/eventos.py` lote off the event loop. No schema change. No `dominio/` rule rewrite unless a CA fails against existing HU-01/HU-06.
- **Tests:** Integration for CLI (empty, valid, mid-file invalid, rerun). E2E for CA1, 12:00 oracle, CA3, CA4, saturation-day replay. Reuse `tests/extremo_a_extremo/test_ca2_escalamiento.py` and `test_ca5_ca6_asignacion_box.py`.
- **Docs:** `docs/development_guide.md` (`cargar`, corte + eval clock, HU-08-03 command, HU-07 7.1 dataset evidence). `docs/backend-standards.md` CLI row vs reality. `docs/api-spec.yml` only if lote contract comments change. Do not edit `code-audit-report.md`. No README root (Group 3).
- **Out of scope:** GUI, real bed system, authentication. Worker / `GET /estado` in `urgencia`, box release, inventing HUs, merging `main`, Group 3 README, archiving `hu-07-bed-simulator` (separate step after 7.1 passes), CLI `cola` unless oracle cannot query the queue.
- **Git:** Apply from this close line (`feature/cierre-p5-camas-continuidad-backend` / descendant). Do not merge `main`. Leave local `code-audit-report.md` unstaged.
