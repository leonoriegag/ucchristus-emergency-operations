# Spec Delta

## ADDED Requirements

### Requirement: All-day saturation list is a second replay
`dia_completo.alertas_saturacion_a_lo_largo_del_dia` in `05_urgencia/ejemplos_aceptacion.json` SHALL be verified by ingesting events through the last listed timestamp and running injected-clock temporal evaluation at each listed minute. A 12:00 cola oracle SHALL NOT be required to persist saturation alerts at 12:08 through 18:14.

#### Scenario: 12:00 evaluation does not invent afternoon saturations
- **WHEN** events are ingested only through `2026-12-16T12:00` and evaluation runs at that corte
- **THEN** persisted `saturacion` `emitida_en` values do not include timestamps after `2026-12-16T12:00`

#### Scenario: Second replay matches the listed saturation minutes
- **WHEN** the official JSONL is ingested through `2026-12-16T18:14` and temporal evaluation runs at each timestamp in `alertas_saturacion_a_lo_largo_del_dia` with injected operational time
- **THEN** persisted `saturacion` alerts include those `emitida_en` values from the JSON file, with at most one alert per cooldown window as already specified
