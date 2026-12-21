# valid-event-processing Specification

## Purpose

Defines end-to-end transactional processing of valid emergency events, atomic episode persistence and rollback guarantees, patient re-entry field resets, and event-time vs. operational-time boundary semantics across the application, persistence, and HTTP layers.

## Requirements

### Requirement: Atomic single-transaction processing for valid events
The system SHALL process every valid event (`llegada`, `triage`, `inicio_atencion`, `alta`, `hospitalizacion`) inside a single atomic write transaction that updates `paciente`, appends to `cambio_estado`, advances `sistema.reloj_de_dominio`, and records `evento_recibido` with `resultado="aceptado"`.

#### Scenario: Valid arrival creates episode and commits all domain records atomically
- **WHEN** `POST /eventos` receives a valid `llegada` event for a new `paciente_id`
- **THEN** the system returns HTTP `201` with `episodio=1`, `estado="REGISTRADO"`, and `alertas_generadas=[]`, and commits `paciente`, `cambio_estado` (`desde=""`, `hasta="REGISTRADO"`, `causa_tipo="evento"`), `sistema.reloj_de_dominio`, and `evento_recibido` (`resultado="aceptado"`) in one transaction

#### Scenario: Valid lifecycle progression updates episode fields
- **WHEN** a patient progresses through valid `triage`, `inicio_atencion`, and `alta` or `hospitalizacion` events
- **THEN** `paciente` transitions through `EN_COLA`, `EN_ATENCION`, and `CERRADO`, recording `categoria`, `triage_en`, `triage_event_id`, `atencion_en`, `box_evento` (informational), `cierre_en`, and `tipo_cierre` in the respective transactions

### Requirement: Transaction rollback prevents partial episode updates
If any write operation fails inside the domain transaction for a valid event, the system SHALL roll back the entire transaction so no partial updates remain in `paciente`, `cambio_estado`, or `sistema`.

#### Scenario: Mid-transaction failure rolls back episode and domain clock
- **WHEN** a failure occurs after updating `paciente` or `cambio_estado` but before committing the event transaction
- **THEN** `paciente`, `cambio_estado`, and `sistema.reloj_de_dominio` remain in their pre-transaction state, and a compensating `evento_recibido` record with `motivo_codigo="error_procesamiento"` is persisted outside the rolled-back transaction

### Requirement: Patient re-entry creates a clean new episode after closure
When a patient whose latest episode is `CERRADO` receives a valid `llegada` event with `fecha_hora >= ultimo_evento_en`, the system SHALL open a new episode with `episodio = anterior + 1` and `estado = "REGISTRADO"`, resetting all prior episode-specific fields.

#### Scenario: Re-entry after discharge increments episode and clears prior clinical and box state
- **WHEN** a patient in `CERRADO` with prior `categoria`, `triage_en`, `triage_event_id`, `atencion_en`, `box_evento`, `cierre_en`, `tipo_cierre`, `escalada_a`, and `box` receives a new `llegada` event
- **THEN** `paciente` is updated with `episodio = 2`, `estado = "REGISTRADO"`, `estado_box = "SIN_ASIGNAR"`, `llegada_en = fecha_hora`, `ultimo_evento_en = fecha_hora`, and `NULL` for all cleared prior-episode fields

### Requirement: Event-time and operational-time boundary semantics
The system SHALL evaluate episode monotonicity and advance `sistema.reloj_de_dominio` using event `fecha_hora`, while recording `evento_recibido.recibido_en` from operational time (`Reloj.ahora()`), without confusing the two clocks.

#### Scenario: Equal timestamp to patient last event is accepted
- **WHEN** a valid next-state event arrives with `fecha_hora == paciente.ultimo_evento_en`
- **THEN** the system accepts the event, transitions the episode, and keeps `ultimo_evento_en` at that timestamp

#### Scenario: Event earlier than global domain clock but monotonic for its patient is accepted
- **WHEN** an event for patient B arrives with `fecha_hora >= B.ultimo_evento_en` (or as B's first `llegada`) while `fecha_hora < sistema.reloj_de_dominio`
- **THEN** the system accepts the event for patient B and leaves `sistema.reloj_de_dominio` unchanged at its higher water mark

### Requirement: Ingestion stays available without the bed system
`POST /eventos` SHALL accept valid events without calling the bed system. Unavailability of the bed system MUST NOT change HTTP status, episode persistence, or `evento_recibido` outcome for that request.

#### Scenario: Arrival is accepted while beds are unreachable
- **WHEN** `URL_CAMAS` does not accept connections and `POST /eventos` receives a valid `llegada`
- **THEN** the response is HTTP 201, `evento_recibido.resultado` is `aceptado`, `paciente.estado` is `REGISTRADO`, and no `POST /asignar` request is sent

#### Scenario: Care start is accepted after a pending assignment
- **WHEN** an episode is `PENDIENTE_DE_BOX` because bed assignment exhausted retries against an unreachable bed system, and a later valid `inicio_atencion` with a non-empty `box` is posted while the bed system is still unreachable
- **THEN** the response is HTTP 201, `paciente.estado` is `EN_ATENCION` under the existing lifecycle rules, the previous accepted `llegada` and `triage` rows stay `aceptado`, the bed system is not called, and the episode is no longer in `GET /cola`
