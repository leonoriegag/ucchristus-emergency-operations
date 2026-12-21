# event-validation-and-rejection Specification

## Purpose

Defines end-to-end syntactic and semantic event validation, deterministic rejection codes and precedence, HTTP `400`/`422` error differentiation, and episode non-mutation guarantees for `POST /eventos` and `POST /eventos/lote`.

## Requirements

### Requirement: Syntactic and identifier validation returns HTTP 400
The system SHALL reject unparseable JSON, non-object JSON payloads, or payloads missing a non-empty string `event_id` or `paciente_id` on `POST /eventos` with HTTP `400` and `ErrorResponse` (`codigo: "payload_invalido"`), after auditing the reception in `evento_recibido`.

#### Scenario: Malformed JSON body
- **WHEN** a client sends invalid JSON to `POST /eventos`
- **THEN** the system persists an `evento_recibido` row with `resultado="rechazado"` and `motivo_codigo="payload_invalido"` and returns HTTP `400` with `error.codigo="payload_invalido"`

#### Scenario: Missing required identifier
- **WHEN** a client sends a JSON object missing `event_id` or `paciente_id` (or with blank values) to `POST /eventos`
- **THEN** the system persists an `evento_recibido` row with `resultado="rechazado"` and `motivo_codigo="payload_invalido"` and returns HTTP `400` with `error.codigo="payload_invalido"`

### Requirement: Event-level payload validation returns HTTP 422
The system SHALL reject structurally identifiable events that have an unsupported `tipo`, invalid `fecha_hora` format, non-integer or out-of-range `categoria` (`1..5`) on `triage`, or missing/blank `box` on `inicio_atencion` with HTTP `422` and `motivo_codigo="payload_invalido"`.

#### Scenario: Triage with invalid category
- **WHEN** a `triage` event has `categoria` equal to `0`, `6`, a boolean, or a non-integer
- **THEN** the system records `resultado="rechazado"` with `motivo_codigo="payload_invalido"`, leaves `paciente` unchanged, and returns HTTP `422`

#### Scenario: Inicio de atencion without box
- **WHEN** an `inicio_atencion` event omits `box` or provides a blank string
- **THEN** the system records `resultado="rechazado"` with `motivo_codigo="payload_invalido"`, leaves `paciente` unchanged, and returns HTTP `422`

#### Scenario: Invalid tipo or fecha_hora format
- **WHEN** an event has an unknown `tipo` or a `fecha_hora` not matching `YYYY-MM-DDTHH:MM`
- **THEN** the system records `resultado="rechazado"` with `motivo_codigo="payload_invalido"` and returns HTTP `422`

### Requirement: Domain transition and monotonicity rejection
The system SHALL validate every structurally valid event against the episode state machine and per-patient timestamp monotonicity before mutating state, rejecting invalid requests with HTTP `422` and a stable `motivo_codigo`.

#### Scenario: Unknown patient receives non-arrival event
- **WHEN** a `triage`, `inicio_atencion`, `alta`, or `hospitalizacion` event arrives for a `paciente_id` with no prior episode
- **THEN** the system rejects the event with HTTP `422` and `motivo_codigo="paciente_desconocido"` without creating a `paciente` row

#### Scenario: Repeated arrival on open episode
- **WHEN** a `llegada` event arrives for a patient whose current episode is in `REGISTRADO`, `EN_COLA`, or `EN_ATENCION`
- **THEN** the system rejects the event with HTTP `422` and `motivo_codigo="llegada_repetida"` without modifying `paciente`

#### Scenario: Non-monotonic event timestamp
- **WHEN** an event arrives with `fecha_hora` strictly earlier than `paciente.ultimo_evento_en`
- **THEN** the system rejects the event with HTTP `422` and `motivo_codigo="tiempo_no_monotonico"` without modifying `paciente`

#### Scenario: Invalid state transition
- **WHEN** an event requests a transition not permitted from `paciente.estado` (such as `inicio_atencion` from `REGISTRADO` or `triage` from `EN_COLA`)
- **THEN** the system rejects the event with HTTP `422` and `motivo_codigo="transicion_invalida"` without modifying `paciente`

#### Scenario: Re-entry arrival after closed episode is allowed
- **WHEN** a `llegada` event with monotonic `fecha_hora` arrives for a patient whose latest episode is `CERRADO`
- **THEN** the system accepts the event, increments `episodio`, sets `estado="REGISTRADO"`, and returns HTTP `201`

### Requirement: Episode and state-audit non-mutation on rejection
The system SHALL guarantee that any rejected event leaves `paciente` and `cambio_estado` completely unchanged while persisting the rejection in `evento_recibido`.

#### Scenario: Rejected event does not mutate episode or state-change log
- **WHEN** an event is rejected for any `motivo_codigo`
- **THEN** `paciente` retains its prior `estado`, `episodio`, and timestamps, and no new `cambio_estado` row is written

### Requirement: Accepted event HTTP status and batch rejection reporting
The system SHALL return HTTP `201` for newly accepted events on `POST /eventos`, and SHALL report all rejected items (including format-invalid items) in `POST /eventos/lote` `rechazados` without halting the batch.

#### Scenario: Single accepted event returns 201
- **WHEN** a valid `llegada` event is posted to `POST /eventos`
- **THEN** the system returns HTTP `201` with `EventoAceptadoResponse`

#### Scenario: Batch with mixed valid and invalid events
- **WHEN** `POST /eventos/lote` receives a batch containing valid events, domain-rejected events, and an item missing `paciente_id`
- **THEN** the system returns HTTP `200` with accurate `aceptados` count and every rejected item listed in `rechazados` with its `motivo_codigo`

### Requirement: Dataset CA4 rejections appear in the load summary
Loading `05_urgencia/eventos.jsonl` with corte `2026-12-16T12:00` SHALL reject `event_id`s `EV-9001`, `EV-9003`, `EV-9004`, and `EV-0111` under existing validation or domain codes, list them in the computed `rechazados` set, and leave episodes unmutated for those rejections. The expected id list SHALL be read from `dia_completo.rechazados` in `05_urgencia/ejemplos_aceptacion.json`.

#### Scenario: Four dataset rejections at 12:00
- **WHEN** the official JSONL is loaded with `--corte 2026-12-16T12:00`
- **THEN** the summary `rechazados` ids include exactly the four ids listed in `dia_completo.rechazados`

#### Scenario: Out-of-order lines follow existing monotonicity
- **WHEN** a later file line carries an earlier `fecha_hora` than the episode high-water mark
- **THEN** existing `tiempo_no_monotonico` or acceptance rules apply; the load does not stop, and no new HU is invented for that line
