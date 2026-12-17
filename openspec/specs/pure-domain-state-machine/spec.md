# pure-domain-state-machine Specification

## Purpose

Defines the pure, deterministic emergency episode state machine, clinical prioritization, wait-time SLA/escalation rules, C3 saturation detection, and reference-time evaluation for the Emergency Triage Service without infrastructure or wall-clock dependencies.

## Requirements

### Requirement: Pure Domain Isolation
The domain core SHALL execute all state transitions, prioritization, escalation, and saturation rules deterministically using only explicit inputs and explicit reference timestamps, without importing or calling HTTP frameworks, database drivers, network clients, or wall-clock functions.

#### Scenario: Deterministic evaluation with identical inputs
- **WHEN** the domain evaluation is invoked twice with the same episode states, configuration, and explicit reference timestamp
- **THEN** both invocations return identical transition outcomes, queue order, escalations, and alerts

### Requirement: Episode Lifecycle State Machine
The domain core SHALL enforce the emergency episode lifecycle (`REGISTRADO` -> `EN_COLA` -> `EN_ATENCION` -> `CERRADO`, or `EN_COLA` -> `CERRADO`) and allow patient re-entry by opening a new episode (`episodio + 1`) only after the previous episode is `CERRADO`.

#### Scenario: Complete happy-path episode lifecycle
- **WHEN** a patient receives `llegada`, `triage` (category `1`–`5`), `inicio_atencion` (with `box`), and `alta` (or `hospitalizacion`) in order
- **THEN** the episode transitions through `REGISTRADO`, `EN_COLA`, `EN_ATENCION`, and `CERRADO` with corresponding timestamps and audit transitions

#### Scenario: Direct closure from waiting queue
- **WHEN** an episode in `EN_COLA` receives `alta` or `hospitalizacion`
- **THEN** the episode transitions directly to `CERRADO` and records `cierre_en` and `tipo_cierre`

#### Scenario: Patient re-entry after closed episode
- **WHEN** a patient whose latest episode is `CERRADO` receives a new `llegada` event
- **THEN** a new episode opens in `REGISTRADO` with `episodio` incremented by `1`, `estado_box` reset to `SIN_ASIGNAR`, and prior triage/attention/closure/escalation fields cleared

### Requirement: Deterministic Transition and Payload Rejection
The domain core SHALL validate event payloads, transition preconditions, and per-patient timestamp monotonicity before mutating state, rejecting invalid events with stable `motivo_codigo` values while leaving episode state unchanged.

#### Scenario: Event for unknown patient
- **WHEN** `triage`, `inicio_atencion`, `alta`, or `hospitalizacion` is applied to a patient with no existing episode
- **THEN** the event is rejected with `motivo_codigo = paciente_desconocido` and no episode is created

#### Scenario: Repeated arrival on open episode
- **WHEN** `llegada` is applied to a patient whose current episode is `REGISTRADO`, `EN_COLA`, or `EN_ATENCION`
- **THEN** the event is rejected with `motivo_codigo = llegada_repetida` and the existing episode remains unchanged

#### Scenario: Invalid state transition
- **WHEN** an event is not valid for the episode's current state (such as `alta` in `REGISTRADO` or `triage` in `EN_COLA`)
- **THEN** the event is rejected with `motivo_codigo = transicion_invalida` and the episode remains unchanged

#### Scenario: Non-monotonic event timestamp
- **WHEN** an event's `fecha_hora` is strictly earlier than `ultimo_evento_en` on the patient's episode
- **THEN** the event is rejected with `motivo_codigo = tiempo_no_monotonico` and the episode remains unchanged

#### Scenario: Invalid event payload
- **WHEN** an event has an unknown `tipo`, `triage` without `categoria` in `1`–`5`, or `inicio_atencion` without a non-empty `box`
- **THEN** the event is rejected with `motivo_codigo = payload_invalido` and the episode remains unchanged

### Requirement: Orthogonal Box State and Idempotency Key
The domain core SHALL track `estado_box` (`SIN_ASIGNAR`, `PENDIENTE_DE_BOX`, `BOX_ASIGNADO`) independently of `estado` so patients in `PENDIENTE_DE_BOX` or `BOX_ASIGNADO` remain in `EN_COLA` until `inicio_atencion`, and SHALL compute deterministic box idempotency keys as `box:{paciente_id}:{triage_event_id}`.

#### Scenario: Deterministic box assignment idempotency key
- **WHEN** a box idempotency key is generated for `paciente_id = PAC-101` and `triage_event_id = EV-0010`
- **THEN** the resulting key is `box:PAC-101:EV-0010`

### Requirement: Wait Targets and Single-Step Escalation
The domain core SHALL measure wait time from `triage_en` against configurable category targets (defaulting to `C1: 0`, `C2: 10`, `C3: 60`, `C4: 120`, `C5: 240` min), emit `tiempo_excedido` when `espera > objetivo`, and escalate `C3`/`C4`/`C5` episodes once when `espera > 2 * objetivo`.

#### Scenario: Exact target and double-target boundaries do not trigger breach or escalation
- **WHEN** a `C4` episode (`objetivo = 120` min) is evaluated at `espera = 120` min and at `espera = 240` min
- **THEN** `tiempo_excedido` is not emitted at `120` min and escalation is not triggered at `240` min

#### Scenario: Single-step escalation above double target matches acceptance format
- **WHEN** `PAC-104` (`C4`, `triage_en = 2026-12-16T07:00`) is evaluated at `2026-12-16T11:05` (`espera = 245` min)
- **THEN** the episode escalates once to `categoria_efectiva = 3` with `ocurrido_en = 2026-12-16T11:00` and reason `"escalada de C4 a C3: espera 245 min > 2 x 120 min"`

#### Scenario: Categories C1 and C2 never escalate
- **WHEN** `C1` (`objetivo = 0`) and `C2` (`objetivo = 10`) episodes exceed twice their target wait times
- **THEN** `tiempo_excedido` is emitted when applicable, and neither episode escalates

### Requirement: Deterministic Queue Ordering
The domain core SHALL build the waiting queue exclusively from episodes in `EN_COLA`, ordered by ascending `categoria_efectiva`, then descending wait time from `triage_en` at the reference timestamp, then ascending `paciente_id`.

#### Scenario: Queue ordering for CA1 and CA2 acceptance example
- **WHEN** at `2026-12-16T11:05` the queue contains `PAC-101` (`C3`, `10:00`), `PAC-102` (`C4`, `10:05`), `PAC-103` (`C2`, `10:20`), and `PAC-104` (`C4`, `07:00`)
- **THEN** the ordered queue is `PAC-103` (`C2`), `PAC-104` (`C3` escalated), `PAC-101` (`C3`), and `PAC-102` (`C4`)

#### Scenario: Deterministic tie-breaking by paciente_id
- **WHEN** two `EN_COLA` episodes share the same `categoria_efectiva` and identical `triage_en`
- **THEN** the episode with lexicographically smaller `paciente_id` appears first

### Requirement: Effective-C3 Saturation Detection
The domain core SHALL count `EN_COLA` episodes with `categoria_efectiva == 3` at the reference timestamp and emit a `saturacion` alert when the count is `>= umbral` (default `5`) and no `saturacion` alert occurred within the preceding 60-minute rolling window.

#### Scenario: Saturation threshold and 60-minute rolling cooldown
- **WHEN** 5 `EN_COLA` episodes have `categoria_efectiva == 3` at `2026-12-16T07:14`, and 5 remain at `2026-12-16T08:13` (`59` min later) and `2026-12-16T08:14` (`60` min later)
- **THEN** a `saturacion` alert is emitted at `07:14`, suppressed at `08:13`, and emitted again at `08:14`
