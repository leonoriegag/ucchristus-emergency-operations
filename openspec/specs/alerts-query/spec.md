# alerts-query Specification

## Purpose

Provides a strictly read-only query capability (`GET /alertas`) to inspect persisted operational and clinical alerts (`tiempo_excedido`, `saturacion`, `pendiente_de_box`, `inconsistencia_camas`) with optional filtering.

## Requirements

### Requirement: Read-only alerts listing endpoint
The system SHALL expose `GET /alertas` returning persisted alerts ordered deterministically without mutating any database state.

#### Scenario: Listing all persisted alerts
- **WHEN** a client requests `GET /alertas` with no filter parameters
- **THEN** the service returns HTTP `200` with `total` and `alertas` containing every `AlertaItem` (`id`, `tipo`, `emitida_en`, `desde_en`, `paciente_id`, `episodio`, `datos`) up to `limit`

#### Scenario: Querying alerts performs no writes
- **WHEN** a client requests `GET /alertas`
- **THEN** no rows are inserted, updated, or deleted in `alerta`, `paciente`, `cambio_estado`, or `sistema`

### Requirement: Alert filtering by type, patient, time range, and limit
The system SHALL support optional query parameters `tipo`, `paciente_id`, `desde`, `hasta`, and `limit` (`1..500`, default `100`) on `GET /alertas`.

#### Scenario: Filtering alerts by tipo and paciente_id
- **WHEN** a client requests `GET /alertas?tipo=tiempo_excedido&paciente_id=PAC-104`
- **THEN** the service returns HTTP `200` containing only alerts matching both `tipo = 'tiempo_excedido'` and `paciente_id = 'PAC-104'`

#### Scenario: Filtering alerts by emitida_en time range
- **WHEN** a client requests `GET /alertas?desde=2026-12-16T09:00&hasta=2026-12-16T11:30`
- **THEN** the service returns HTTP `200` containing only alerts whose `emitida_en` falls within `[desde, hasta]` inclusive

#### Scenario: Invalid limit or filter timestamp returns validation error
- **WHEN** a client requests `GET /alertas?limit=0` or `GET /alertas?desde=invalid-date`
- **THEN** the service returns HTTP `422` with a structured error response
