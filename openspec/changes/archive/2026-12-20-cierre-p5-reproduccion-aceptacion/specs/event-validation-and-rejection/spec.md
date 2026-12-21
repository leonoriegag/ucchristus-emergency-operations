# Spec Delta

## ADDED Requirements

### Requirement: Dataset CA4 rejections appear in the load summary
Loading `05_urgencia/eventos.jsonl` with corte `2026-12-16T12:00` SHALL reject `event_id`s `EV-9001`, `EV-9003`, `EV-9004`, and `EV-0111` under existing validation or domain codes, list them in the computed `rechazados` set, and leave episodes unmutated for those rejections. The expected id list SHALL be read from `dia_completo.rechazados` in `05_urgencia/ejemplos_aceptacion.json`.

#### Scenario: Four dataset rejections at 12:00
- **WHEN** the official JSONL is loaded with `--corte 2026-12-16T12:00`
- **THEN** the summary `rechazados` ids include exactly the four ids listed in `dia_completo.rechazados`

#### Scenario: Out-of-order lines follow existing monotonicity
- **WHEN** a later file line carries an earlier `fecha_hora` than the episode high-water mark
- **THEN** existing `tiempo_no_monotonico` or acceptance rules apply; the load does not stop, and no new HU is invented for that line
