# c3-saturation-alerts Specification

## Purpose

Detects queue saturation for effective `C3` waiting episodes (`EN_COLA`), emitting at most one `saturacion` alert per rolling cooldown window using operational time and persisting alerts for read-only inspection.

## Requirements

### Requirement: Effective C3 queue saturation threshold
The system SHALL count waiting (`EN_COLA`) episodes whose effective category at `ahora_operativo` is `C3` and emit a `saturacion` alert when that count is greater than or equal to the configured threshold (default `5`).

#### Scenario: Below threshold does not emit saturation alert
- **WHEN** `4` episodes in `EN_COLA` have effective category `C3` at `ahora_operativo`
- **THEN** no `saturacion` alert is emitted or persisted

#### Scenario: Exact threshold emits saturation alert
- **WHEN** `5` episodes in `EN_COLA` have effective category `C3` at `ahora_operativo` and no prior `saturacion` alert is within the cooldown window
- **THEN** one `saturacion` alert is persisted with `tipo = "saturacion"`, `paciente_id = null`, `episodio = null`, `emitida_en` and `desde_en` equal to `ahora_operativo`, and `datos` containing `cantidad_c3 = 5` and `umbral = 5`

#### Scenario: Non-positive saturation threshold or cooldown window is rejected
- **WHEN** saturation evaluation is invoked with `umbral_saturacion_c3 < 1` or `ventana_saturacion_min < 1`
- **THEN** the domain rejects the call with a `ValueError` without emitting alerts

### Requirement: Dynamic category entry and exit in effective C3 count
The system SHALL include base `C4` episodes escalated to `C3` and exclude `C3` episodes escalated to `C2` as well as episodes not in `EN_COLA` when computing effective `C3` saturation.

#### Scenario: C4 escalation to C3 triggers saturation without new events
- **WHEN** `4` base `C3` episodes and `1` base `C4` episode are in `EN_COLA`, and `ahora_operativo` advances past `240` minutes from the `C4` triage timestamp with no new incoming events
- **THEN** the `C4` episode escalates to effective `C3`, bringing the effective `C3` count to `5` and emitting one `saturacion` alert

#### Scenario: C3 escalation to C2 or care start removes episode from C3 saturation count
- **WHEN** `5` base `C3` episodes are in `EN_COLA` and `1` of them either escalates to `C2` or transitions out of `EN_COLA` via `inicio_atencion` or `alta`
- **THEN** the effective `C3` count drops to `4` and subsequent evaluations do not emit a new `saturacion` alert

### Requirement: Rolling 60-minute saturation cooldown window
The system SHALL enforce a configurable rolling cooldown window (default `60` minutes) measured from the most recent persisted `saturacion` alert's `emitida_en` to `ahora_operativo`, emitting at most one alert per window.

#### Scenario: Saturation alert suppressed at 59 minutes
- **WHEN** at least `5` effective `C3` episodes remain in `EN_COLA` and `ahora_operativo` is `59` minutes after the latest persisted `saturacion` alert
- **THEN** no new `saturacion` alert is emitted

#### Scenario: Saturation alert re-emitted at 60 minutes
- **WHEN** at least `5` effective `C3` episodes remain in `EN_COLA` and `ahora_operativo` reaches `60` minutes after the latest persisted `saturacion` alert
- **THEN** one new `saturacion` alert is emitted and persisted

### Requirement: Restart-safe saturation idempotency and read-only query
The system SHALL persist `saturacion` deduplication state in SQLite across restarts and expose persisted `saturacion` alerts via `GET /alertas?tipo=saturacion` without side effects.

#### Scenario: Service restart within cooldown window does not duplicate saturation alert
- **WHEN** a `saturacion` alert was emitted at `2026-12-16T07:14`, the service restarts against the same SQLite database, and temporal evaluation runs at `2026-12-16T07:45` with `5` effective `C3` episodes
- **THEN** no second `saturacion` alert is persisted

#### Scenario: Querying GET /alertas with tipo=saturacion is read-only
- **WHEN** a client requests `GET /alertas?tipo=saturacion`
- **THEN** the service returns HTTP `200` with persisted `saturacion` alerts and performs zero database writes

### Requirement: All-day saturation list is a second replay
`dia_completo.alertas_saturacion_a_lo_largo_del_dia` in `05_urgencia/ejemplos_aceptacion.json` SHALL be verified by ingesting events through the last listed timestamp and running injected-clock temporal evaluation at each listed minute. A 12:00 cola oracle SHALL NOT be required to persist saturation alerts at 12:08 through 18:14.

#### Scenario: 12:00 evaluation does not invent afternoon saturations
- **WHEN** events are ingested only through `2026-12-16T12:00` and evaluation runs at that corte
- **THEN** persisted `saturacion` `emitida_en` values do not include timestamps after `2026-12-16T12:00`

#### Scenario: Second replay matches the listed saturation minutes
- **WHEN** the official JSONL is ingested through `2026-12-16T18:14` and temporal evaluation runs at each timestamp in `alertas_saturacion_a_lo_largo_del_dia` with injected operational time
- **THEN** persisted `saturacion` alerts include those `emitida_en` values from the JSON file, with at most one alert per cooldown window as already specified

