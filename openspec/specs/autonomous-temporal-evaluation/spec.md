# autonomous-temporal-evaluation Specification

## Purpose

Defines autonomous periodic execution of temporal evaluations (`tiempo_excedido`, `escalamiento`, and `saturacion`), fault isolation across cycles, restart re-evaluation, and on-demand execution for testing and CLI operations.

## Requirements

### Requirement: Periodic autonomous temporal evaluation
The system SHALL periodically execute temporal evaluations on a configurable interval while the service is running, using the operational clock without requiring incoming events or client queries.

#### Scenario: Overdue episode detected without incoming events
- **WHEN** a patient episode is waiting in `EN_COLA` and the operational clock advances past its wait-time threshold without any new event arriving
- **THEN** the periodic evaluation cycle persists the corresponding `tiempo_excedido` or `escalamiento` effects and updates queue state

#### Scenario: C3 saturation detected without incoming events
- **WHEN** the effective `C3` waiting count reaches the configured saturation threshold as time advances without new events
- **THEN** the periodic evaluation cycle persists a `saturacion` alert once per rolling window

### Requirement: Recoverable error isolation across evaluation cycles
The system SHALL catch and log errors occurring during an individual evaluation cycle so that subsequent scheduled cycles continue to execute normally.

#### Scenario: Failure on one tick does not stop subsequent ticks
- **WHEN** an evaluation cycle fails due to a transient error (such as a database lock or I/O error)
- **THEN** the system logs the error and executes the next scheduled evaluation cycle at the configured interval

### Requirement: Read-only GET endpoints remain side-effect free
The system SHALL NOT persist alerts, escalations, or state mutations during `GET` HTTP requests, regardless of whether autonomous evaluation is enabled or disabled.

#### Scenario: GET /cola and GET /alertas with autonomous evaluation disabled
- **WHEN** autonomous evaluation is disabled and a client requests `GET /cola` or `GET /alertas` after operational time advances past SLA thresholds
- **THEN** no `alerta` or `cambio_estado` rows are written to SQLite by the `GET` request

### Requirement: Restart-safe re-evaluation and idempotency
The system SHALL re-evaluate overdue waiting episodes upon process restart against persisted state without duplicating previously emitted alerts or performing a second escalation.

#### Scenario: Service restarts with overdue waiting episodes
- **WHEN** the service restarts against an existing SQLite database containing waiting episodes whose thresholds were already exceeded or newly exceeded
- **THEN** the evaluation evaluates current overdue conditions while preserving existing `tiempo_excedido`, `saturacion`, and `escalamiento` deduplication guarantees

### Requirement: On-demand evaluation for deterministic testing and CLI
The system SHALL support executing a single temporal evaluation cycle on demand via a CLI command and via a testable operation without waiting for real-time polling intervals.

#### Scenario: On-demand execution via CLI
- **WHEN** an operator runs `python -m urgencia evaluar`
- **THEN** the system executes one temporal evaluation cycle against the configured database and exits with status `0`

#### Scenario: On-demand CLI exits non-zero on evaluation failure
- **WHEN** an operator runs `python -m urgencia evaluar` and the evaluation cycle fails with an error
- **THEN** the system logs the error and exits with status `1`

#### Scenario: On-demand execution in automated tests
- **WHEN** a test advances the injected operational clock and invokes the on-demand evaluation cycle
- **THEN** temporal evaluation results are persisted immediately without real-time sleep delays
