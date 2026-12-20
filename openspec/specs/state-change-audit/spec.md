# state-change-audit Specification

## Purpose

Provides an append-only, transactionally consistent audit trail (`cambio_estado`) of every accepted episode state transition, temporal escalation, and box-assignment state change with explicit causality (`evento`, `tiempo`, `comando`).

## Requirements

### Requirement: Record state changes with episode, states, timestamps, and cause
The system SHALL persist an audit record in `cambio_estado` for every accepted episode state transition (`tipo="transicion"`), temporal escalation (`tipo="escalamiento"`), and box-assignment state change (`tipo="box"`), capturing `paciente_id`, `episodio`, `desde`, `hasta`, `ocurrido_en`, `registrado_en`, `causa_tipo`, `causa_id`, and optional `detalle_json`.

#### Scenario: Accepted arrival opens a new episode
- **WHEN** an initial `llegada` event is accepted for `paciente_id` `"P-001"` at `"2026-12-17T10:00"` with `event_id` `"E-1"`
- **THEN** `cambio_estado` contains a row with `episodio=1`, `tipo="transicion"`, `desde=""`, `hasta="REGISTRADO"`, `ocurrido_en="2026-12-17T10:00"`, `causa_tipo="evento"`, and `causa_id="E-1"`

#### Scenario: Re-entry after closed episode increments episode number
- **WHEN** a new `llegada` event is accepted for a patient whose previous episode (`episodio=1`) is `CERRADO`
- **THEN** `cambio_estado` records the new transition with `episodio=2`, `desde=""`, `hasta="REGISTRADO"`, and `causa_tipo="evento"`

#### Scenario: Rejected or duplicate event produces no state-change audit row
- **WHEN** an incoming event is rejected (`transicion_invalida`, `tiempo_no_monotonico`, `payload_invalido`, `duplicado_inconsistente`) or ignored as `duplicado`
- **THEN** zero new rows are inserted into `cambio_estado`

### Requirement: Distinguish causality across event, temporal evaluation, and command
The system SHALL set `causa_tipo` to `"evento"` for accepted incoming events, `"tiempo"` for deterministic temporal escalations, and `"comando"` for box-assignment or administrative state changes, with a non-empty `causa_id` identifying the trigger.

#### Scenario: Temporal evaluation records escalation with causa_tipo tiempo
- **WHEN** `ejecutar_evaluacion_temporal` escalates a waiting `C3` episode to `C2` because wait time exceeds `2 x 60` minutes
- **THEN** `cambio_estado` contains a row with `tipo="escalamiento"`, `desde="C3"`, `hasta="C2"`, `causa_tipo="tiempo"`, and `detalle_json` containing the escalation reason

#### Scenario: Box assignment outcome records box state change with causa_tipo comando
- **WHEN** a box assignment command transitions `paciente.estado_box` from `SIN_ASIGNAR` to `BOX_ASIGNADO` (or `PENDIENTE_DE_BOX`) under key `clave`
- **THEN** `cambio_estado` contains a row with `tipo="box"`, `desde="SIN_ASIGNAR"`, `hasta="BOX_ASIGNADO"` (or `"PENDIENTE_DE_BOX"`), `causa_tipo="comando"`, and `causa_id=clave`

### Requirement: Append-only immutability of audit records
The system SHALL treat `cambio_estado` as strictly append-only and SHALL NOT update or delete existing `cambio_estado` rows during normal operation.

#### Scenario: Multiple state changes preserve chronological history
- **WHEN** an episode transitions through `llegada`, `triage`, temporal escalation, box assignment, and `inicio_atencion`
- **THEN** all prior `cambio_estado` rows remain unmodified and each new change appends a new row with a strictly increasing `id`

### Requirement: Atomic commit and rollback with state mutation
The system SHALL commit the `cambio_estado` insert inside the same atomic write transaction as the corresponding `paciente` (or `asignacion_box`) state update, rolling back both if any error occurs.

#### Scenario: Failure during transaction rolls back both state and audit record
- **WHEN** an exception occurs inside `ejecutar_en_transaccion` after updating `paciente` or inserting into `cambio_estado`
- **THEN** the SQLite transaction rolls back so neither the `paciente` state change nor the `cambio_estado` row is persisted
