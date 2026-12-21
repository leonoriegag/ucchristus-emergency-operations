# received-event-audit Specification

## Purpose

Provides append-only auditing of every event received by `urgencia`—including accepted, duplicate, inconsistent duplicate, domain-rejected, unparseable, and processing-failed receptions—with explicit transaction boundaries so audit records survive domain rollbacks.

## Requirements

### Requirement: Append-only reception audit for every event
The system SHALL persist an immutable row in `evento_recibido` for every received event with `event_id`, `recibido_en`, `payload_json`, canonical `payload_hash`, `resultado` (`aceptado`, `duplicado`, or `rechazado`), and `motivo_codigo` when rejected.

#### Scenario: Accepted event is recorded in evento_recibido
- **WHEN** a valid event is received and accepted by domain processing
- **THEN** `evento_recibido` contains a row with `event_id`, `paciente_id`, `episodio`, `payload_json`, SHA-256 `payload_hash`, `resultado = 'aceptado'`, `motivo_codigo = NULL`, and `recibido_en`

#### Scenario: Domain-rejected event is recorded in evento_recibido
- **WHEN** a structurally valid event is rejected by domain rules (e.g., `paciente_desconocido`, `transicion_invalida`, `llegada_repetida`, `tiempo_no_monotonico`, `payload_invalido`)
- **THEN** `evento_recibido` contains a row with `resultado = 'rechazado'` and the corresponding `motivo_codigo`, and `POST /eventos` returns HTTP `422`

### Requirement: Explicit transaction boundaries preserve audit on domain rollback
The system SHALL isolate reception auditing from domain state mutations so that a domain rejection or unexpected processing failure rolls back domain changes without losing the `evento_recibido` record.

#### Scenario: Domain rejection leaves episode state untouched while persisting audit
- **WHEN** an event triggers a domain rejection during processing
- **THEN** `paciente`, `cambio_estado`, `alerta`, and `sistema.reloj_de_dominio` remain unchanged, and the `evento_recibido` row with `resultado = 'rechazado'` is committed

#### Scenario: Unexpected processing failure rolls back domain writes but commits audit row
- **WHEN** an unexpected exception occurs mid-transaction after mutating domain state
- **THEN** all domain writes are rolled back, and `evento_recibido` persists a row with `resultado = 'rechazado'` and `motivo_codigo = 'error_procesamiento'`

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

### Requirement: Unparseable or identifier-missing payloads are audited before HTTP 400
The system SHALL persist malformed JSON or payloads missing `event_id` or `paciente_id` in `evento_recibido` before returning HTTP `400`.

#### Scenario: Malformed JSON body is audited and returns HTTP 400
- **WHEN** `POST /eventos` receives invalid JSON bytes
- **THEN** `evento_recibido` persists a row with a synthetic `INVALID:<uuid4>` `event_id`, raw body in `payload_json`, raw-body SHA-256 in `payload_hash`, `resultado = 'rechazado'`, and `motivo_codigo = 'payload_invalido'`, and the endpoint returns HTTP `400`

#### Scenario: Payload missing event_id or paciente_id is audited and returns HTTP 400
- **WHEN** `POST /eventos` receives valid JSON missing `event_id` or `paciente_id`
- **THEN** `evento_recibido` persists a row with `resultado = 'rechazado'` and `motivo_codigo = 'payload_invalido'` (using `INVALID:<uuid4>` if `event_id` is missing), and the endpoint returns HTTP `400`

### Requirement: Batch ingestion audits each event independently
The system SHALL process `POST /eventos/lote` items sequentially in independent transaction boundaries so rejected or invalid items are audited without halting or rolling back other items.

#### Scenario: Batch with mixed accepted and rejected events
- **WHEN** `POST /eventos/lote` receives a batch containing valid, duplicate, and rejected events
- **THEN** each event has its own `evento_recibido` row and `LoteResponse` reports accurate `recibidos`, `aceptados`, `duplicados`, and `rechazados` counts

### Requirement: Dataset load reports computed duplicates
Loading `05_urgencia/eventos.jsonl` with corte `2026-12-16T12:00` SHALL produce duplicate and received counts by processing the file, not by hardcoding gold numbers in production code. The 12:00 oracle SHALL treat `dia_completo.duplicados_ignorados` and `eventos_hasta_el_corte` from `05_urgencia/ejemplos_aceptacion.json` as the expected values.

#### Scenario: Five ignored duplicates at 12:00
- **WHEN** the official JSONL is loaded with `--corte 2026-12-16T12:00`
- **THEN** the computed summary reports `recibidos` equal to `eventos_hasta_el_corte` and `duplicados` equal to `duplicados_ignorados` from `dia_completo`

#### Scenario: Sequential same event_id is CA3
- **WHEN** the same `event_id` is submitted twice in sequence with an equivalent payload
- **THEN** the second reception is `duplicado`, the original audit row is unchanged, and no second domain transition occurs
