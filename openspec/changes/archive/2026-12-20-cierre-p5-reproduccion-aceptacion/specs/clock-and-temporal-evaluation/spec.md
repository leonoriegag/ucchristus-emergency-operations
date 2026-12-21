# Spec Delta

## ADDED Requirements

### Requirement: Dataset replay evaluates at injected corte
After events with `fecha_hora` less than or equal to a corte are ingested, the system SHALL persist SLA, escalation, and saturation effects only when a separate temporal evaluation runs with injected operational time equal to that corte, not wall-clock time and not inside event ingest.

#### Scenario: Evaluation at 12:00 after dataset ingest
- **WHEN** events with `fecha_hora` less than or equal to `2026-12-16T12:00` have been ingested and temporal evaluation runs with operational time `2026-12-16T12:00`
- **THEN** persisted `tiempo_excedido`, `escalamiento`, and `saturacion` effects match that corte, independent of the host wall clock

#### Scenario: Ingest does not use wall clock for R7
- **WHEN** the same ingest runs on two hosts whose wall clocks differ
- **THEN** episode transitions still follow event `fecha_hora`, and no SLA or saturation row is written until evaluation at the injected corte

### Requirement: Live evaluation still uses operational now
`python -m urgencia evaluar` without an explicit reference and the HU-09 periodic cycle SHALL keep using `Reloj.ahora()` as operational time. An optional `--referencia` on `evaluar` SHALL pass that timestamp as the evaluation corte.

#### Scenario: evaluar without referencia uses the live clock
- **WHEN** an operator runs `python -m urgencia evaluar` with no `--referencia`
- **THEN** `ejecutar_ciclo_temporal` is called with `referencia` equal to `None` so evaluation uses the injected runtime clock's `ahora()`, not a dataset corte

#### Scenario: evaluar with referencia uses the corte
- **WHEN** an operator runs `python -m urgencia evaluar --referencia 2026-12-16T12:00`
- **THEN** evaluation persists effects at `2026-12-16T12:00` even if wall clock is later
