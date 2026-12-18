# Spec Delta

## MODIFIED Requirements

### Requirement: Repeated event_id auditing without overwriting original record
The system SHALL detect repeated `event_id` values using canonical JSON payload equivalence, enforce database-level uniqueness against simultaneous inserts, append a new `evento_recibido` row while preserving the original reception row untouched, and execute zero domain side effects (`cambio_estado`, `alerta`, `asignacion_box`, `paciente`, `sistema.reloj_de_dominio`).

#### Scenario: Identical duplicate payload records duplicado
- **WHEN** an event arrives with an `event_id` whose original reception has an identical canonical `payload_hash`
- **THEN** a new row is appended to `evento_recibido` with `resultado = 'duplicado'`, the original row is unchanged, `paciente`, `cambio_estado`, `alerta`, `asignacion_box`, and `sistema.reloj_de_dominio` remain untouched, and `POST /eventos` returns HTTP `200` with `resultado = 'duplicado'`

#### Scenario: Key-reordered equivalent JSON payload records duplicado
- **WHEN** an event arrives with an `event_id` whose JSON object has identical keys and values to the original reception in a different key order
- **THEN** canonical hashing produces the same `payload_hash`, a new row is appended to `evento_recibido` with `resultado = 'duplicado'`, zero domain side effects occur, and `POST /eventos` returns HTTP `200`

#### Scenario: Conflicting duplicate payload records duplicado_inconsistente
- **WHEN** an event arrives with an `event_id` whose original reception has a different canonical `payload_hash`
- **THEN** a new row is appended to `evento_recibido` with `resultado = 'rechazado'` and `motivo_codigo = 'duplicado_inconsistente'`, the original row is unchanged, `paciente`, `cambio_estado`, `alerta`, `asignacion_box`, and `sistema.reloj_de_dominio` remain untouched, and `POST /eventos` returns HTTP `422`

#### Scenario: Concurrent duplicate event_id race resolves cleanly
- **WHEN** two concurrent transactions or requests submit the same `event_id` simultaneously and SQLite raises `IntegrityError` on `uq_evento_recibido_event_id_no_dup`
- **THEN** the system catches `ConflictoIntegridadError`, re-queries the original `evento_recibido` row, classifies the second request as `duplicado` (HTTP `200`) or `duplicado_inconsistente` (HTTP `422`) with zero additional domain side effects, and never returns HTTP `500`

#### Scenario: Repeated event_id missing paciente_id resolves without HTTP 500
- **WHEN** an event arrives with an `event_id` that already exists in `evento_recibido` but omits `paciente_id`
- **THEN** the system resolves it against the original `evento_recibido` row (or catches `ConflictoIntegridadError` on concurrent insert) as `duplicado` (HTTP `200`) or `duplicado_inconsistente` (HTTP `422`) with zero additional domain side effects and never returns HTTP `500`
