# Spec Delta

## ADDED Requirements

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
