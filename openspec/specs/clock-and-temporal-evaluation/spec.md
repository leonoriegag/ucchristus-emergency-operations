# clock-and-temporal-evaluation Specification

## Purpose

Defines explicit separation between event-driven domain time (`reloj_de_dominio`) and injectable operational time (`ahora_operativo`), enabling deterministic temporal evaluation of SLA breaches, escalations, and C3 saturation without requiring incoming events or read-only `GET` side effects.

## Requirements

### Requirement: Explicit separation of domain clock and operational clock
The system SHALL maintain `reloj_de_dominio` strictly from accepted event timestamps (`fecha_hora`) without moving backward, while obtaining `ahora_operativo` from an injectable clock abstraction.

#### Scenario: Operational time advances without incoming events
- **WHEN** operational time advances past an episode's target wait time and no new events are ingested
- **THEN** `reloj_de_dominio` remains unchanged at the last accepted event timestamp and operational evaluation uses the advanced operational time

#### Scenario: Out-of-order historical event does not move domain clock backward
- **WHEN** an accepted event has a `fecha_hora` earlier than the current `reloj_de_dominio`
- **THEN** `reloj_de_dominio` retains its existing higher timestamp

### Requirement: Event-independent temporal evaluation use case
The system SHALL provide an injectable temporal evaluation operation that detects and persists `tiempo_excedido` alerts, `escalamiento` transitions, and `saturacion` alerts using `ahora_operativo` without requiring a new incoming event.

#### Scenario: SLA breach and escalation triggered by advancing operational clock
- **WHEN** an episode in `EN_COLA` has waited longer than its category target and twice its target at the current operational time
- **THEN** the temporal evaluation persists one `tiempo_excedido` alert and one `escalamiento` change for that episode

#### Scenario: Repeated temporal evaluation is idempotent
- **WHEN** temporal evaluation runs multiple times at the same or later operational time while the same condition persists
- **THEN** no duplicate `tiempo_excedido` alerts, duplicate `escalamiento` transitions, or duplicate `saturacion` alerts within the cooldown window are persisted

### Requirement: Read-only GET queries with explicit or operational reference time
The system SHALL keep `GET` endpoints strictly read-only, using an explicit `referencia` timestamp when supplied or defaulting to `ahora_operativo` from the injected clock without writing alerts or escalations.

#### Scenario: Querying queue at a future reference time produces no persisted side effects
- **WHEN** a read-only queue query is evaluated at a `referencia` past an episode's escalation threshold
- **THEN** no rows are written to `alerta` or `cambio_estado` during the query

### Requirement: Deterministic controllable test clock
The system SHALL allow automated tests to inject a controllable clock that advances operational time deterministically without waiting for real wall-clock time.

#### Scenario: Fast-forwarding test clock triggers saturation cooldown expiry
- **WHEN** a test advances the injected clock past the 60-minute saturation cooldown window while at least five effective `C3` episodes remain in `EN_COLA`
- **THEN** the next temporal evaluation emits a new `saturacion` alert immediately without real-time sleep
