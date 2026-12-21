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

### Requirement: Strict-inequality SLA breach and escalation boundaries
The system SHALL detect `tiempo_excedido` only when elapsed wait time from `triage_en` to `ahora_operativo` is strictly greater than `objetivo_min`, and SHALL trigger `escalamiento` only when elapsed wait time is strictly greater than `2 * objetivo_min`.

#### Scenario: Exact target boundary does not trigger tiempo_excedido
- **WHEN** an `EN_COLA` episode in `C3` (`objetivo_min = 60`) has waited exactly `60` minutes at `ahora_operativo`
- **THEN** no `tiempo_excedido` alert is emitted; when wait reaches `61` minutes, one `tiempo_excedido` alert is emitted

#### Scenario: Exact double-target boundary does not trigger escalation
- **WHEN** an `EN_COLA` episode in `C4` (`objetivo_min = 120`) has waited exactly `240` minutes at `ahora_operativo`
- **THEN** `escalada_a` remains `NULL` and no `escalamiento` change is recorded; when wait reaches `241` minutes, `escalada_a` becomes `3`

### Requirement: Single-step escalation and non-escalatable categories
The system SHALL escalate at most once per episode (`C3->C2`, `C4->C3`, `C5->C4`) while preserving base `categoria`, and SHALL NEVER escalate `C1` or `C2` episodes.

#### Scenario: C1 and C2 episodes exceed SLA without escalating
- **WHEN** `EN_COLA` episodes in `C1` (`objetivo_min = 0`) and `C2` (`objetivo_min = 10`) exceed twice their target wait times
- **THEN** `tiempo_excedido` alerts are emitted for each, while `escalada_a` remains `NULL` and no `escalamiento` record is created

#### Scenario: Already escalated episode does not escalate a second time
- **WHEN** an episode initially triaged as `C5` escalates to `C4` after `481` minutes and remains `EN_COLA` past `721` minutes
- **THEN** `categoria` remains `5`, `escalada_a` remains `4`, and only one `escalamiento` record exists in `cambio_estado`

### Requirement: Restart-safe idempotency and CA2 reason formatting
The system SHALL preserve escalation and `tiempo_excedido` deduplication state in SQLite across service restarts and format escalation reasons as `"escalada de C{origen} a C{destino}: espera {espera} min > 2 x {objetivo} min"`.

#### Scenario: Service restart does not duplicate alerts or escalations
- **WHEN** `PAC-104` (`C4`, triaged at `2026-12-16T07:00`) is evaluated at `2026-12-16T11:05`, the service restarts against the same SQLite database, and evaluation runs again at `2026-12-16T11:10`
- **THEN** `alerta` contains exactly one `tiempo_excedido` row and `cambio_estado` contains exactly one `escalamiento` row with reason `"escalada de C4 a C3: espera 245 min > 2 x 120 min"` (or updated wait in read-only queue projection)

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
