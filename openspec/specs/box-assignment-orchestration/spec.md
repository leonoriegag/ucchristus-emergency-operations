# box-assignment-orchestration Specification

## Purpose

Selects at most one eligible waiting episode and completes box assignment through `POST /asignaciones-box`, including reserve, the bed call, and close of `estado_box`, audit, and alerts.

## Requirements

### Requirement: Assignment is an explicit command
The system SHALL call the bed system for box assignment only from `POST /asignaciones-box`. Accepting events, loading a batch, querying the queue or alerts, and running temporal evaluation MUST NOT call the bed system.

#### Scenario: Triage does not request a box
- **WHEN** a `triage` event is accepted and the episode enters `EN_COLA`
- **THEN** `paciente.estado_box` stays `SIN_ASIGNAR` and no bed-system request is sent

#### Scenario: Queue query does not assign
- **WHEN** `GET /cola` is called while eligible `EN_COLA` episodes exist
- **THEN** no rows are written to `asignacion_box`, `intento_asignacion`, `alerta`, `cambio_estado`, or `paciente`

### Requirement: One episode per command
The system SHALL close at most one episode per `POST /asignaciones-box` call. Success, pending close, and annulment MUST NOT start another candidate in that call.

#### Scenario: Remaining episodes stay unassigned
- **WHEN** three eligible `EN_COLA` episodes exist and `POST /asignaciones-box` is called without `paciente_id`
- **THEN** exactly one episode is claimed and the other two remain `estado_box` `SIN_ASIGNAR`

### Requirement: Automatic selection follows queue order
When the body is absent, empty, or `paciente_id` is null, the system SHALL select the first eligible episode ordered by ascending `categoria_efectiva`, then descending `espera_min`, then ascending `paciente_id`, at `max(operational clock truncated to the minute, reloj_de_dominio)`. That ordering MUST NOT persist escalations.

#### Scenario: Higher effective category is selected
- **WHEN** an eligible category-2 episode and an eligible category-4 episode with a longer wait are both `EN_COLA` and `paciente_id` is omitted
- **THEN** the category-2 episode is the one claimed

#### Scenario: Equal priority breaks on paciente_id
- **WHEN** two eligible episodes share `categoria_efectiva` and `espera_min` and `paciente_id` is omitted
- **THEN** the lexicographically smaller `paciente_id` is claimed

### Requirement: Explicit patient does not yield to priority
When `paciente_id` is a non-empty string, the system SHALL target that patient and MUST NOT substitute a higher-priority episode.

#### Scenario: Named lower-priority patient is claimed
- **WHEN** the body names an eligible `EN_COLA` patient who is not first in queue order
- **THEN** that patient is claimed and the higher-priority episode stays `SIN_ASIGNAR`

### Requirement: Eligibility and stable clave
An episode is eligible only when `estado` is `EN_COLA`, `triage_event_id` is present, `estado_box` is `SIN_ASIGNAR` or `PENDIENTE_DE_BOX`, and it has no `EN_CURSO` lock younger than 30 seconds on the operational clock. The `clave` MUST be `box:{paciente_id}:{triage_event_id}`.

#### Scenario: Pending episode retries the same clave
- **WHEN** an `EN_COLA` episode has `estado_box` `PENDIENTE_DE_BOX` and the command names that `paciente_id`
- **THEN** the bed system is called with the existing `clave` `box:{paciente_id}:{triage_event_id}`

#### Scenario: Assigned episode is skipped automatically
- **WHEN** the first queue episode is `BOX_ASIGNADO` and the next eligible episode is `SIN_ASIGNAR`, and `paciente_id` is omitted
- **THEN** the `SIN_ASIGNAR` episode is claimed

### Requirement: Repeat of an assigned box is idempotent
When the target is already `BOX_ASIGNADO` with a stored `box`, the system SHALL return HTTP 200 with `estado` `asignado`, that `box`, and the stored `clave`, and MUST NOT call the bed system or append another `cambio_estado` row.

#### Scenario: Second command returns the stored box
- **WHEN** `POST /asignaciones-box` names a patient whose `estado_box` is `BOX_ASIGNADO` and `box` is `BOX-3`
- **THEN** the response is HTTP 200, `estado` is `asignado`, `box` is `BOX-3`, and no bed-system request is sent

### Requirement: No eligible episode
When automatic selection finds no eligible episode, the system SHALL return HTTP 409 with `error.codigo` `sin_elegible` and MUST NOT call the bed system.

#### Scenario: Every waiting episode is busy or assigned
- **WHEN** every `EN_COLA` episode is `BOX_ASIGNADO` or holds an `EN_CURSO` lock younger than 30 seconds, and `paciente_id` is omitted
- **THEN** the response is HTTP 409 with `error.codigo` `sin_elegible` and zero bed-system requests are sent

### Requirement: Reject an unusable explicit target
The system SHALL reject an explicit target that cannot be assigned, using the standard error envelope `{"error": {"codigo", "mensaje", "detalles"}}`.

#### Scenario: Unknown patient
- **WHEN** `paciente_id` is not present in `paciente`
- **THEN** the response is HTTP 409 with `error.codigo` `paciente_desconocido` and the bed system is not called

#### Scenario: Patient is not waiting
- **WHEN** the named patient exists and `estado` is not `EN_COLA`, or `triage_event_id` is missing
- **THEN** the response is HTTP 409 with `error.codigo` `paciente_no_en_cola` and the bed system is not called

#### Scenario: Blank patient id
- **WHEN** the body contains `paciente_id` as an empty or whitespace string
- **THEN** the response is HTTP 422 with `error.codigo` `payload_invalido`

#### Scenario: Body is not an object
- **WHEN** the body is not a JSON object
- **THEN** the response is HTTP 400 with `error.codigo` `payload_invalido`

### Requirement: Reserve excludes a second live claim
Before any bed call, the system SHALL set `asignacion_box.estado` to `EN_CURSO` and `en_curso_desde` to the operational clock for the chosen episode, preserving `box`, `total_intentos`, and `ultimo_error`. A second command for an episode whose `EN_CURSO` lock is younger than 30 seconds MUST NOT call the bed system.

#### Scenario: Overlapping automatic commands claim different episodes
- **WHEN** two `POST /asignaciones-box` requests without `paciente_id` overlap and two eligible episodes exist
- **THEN** the two requests claim different episodes

#### Scenario: Fresh lock rejects the same explicit patient
- **WHEN** the named patient has `asignacion_box.estado` `EN_CURSO` and `en_curso_desde` is less than 30 seconds before the operational clock
- **THEN** the response is HTTP 422 with `error.codigo` `asignacion_en_curso` and the bed system is not called

### Requirement: Abandoned lock can be claimed again
The system SHALL allow a new command to claim an `EN_CURSO` row whose `en_curso_desde` is at least 30 seconds before the operational clock, using the same `clave` and continuing `numero_intento` from the current maximum.

#### Scenario: Expired lock reuses the clave
- **WHEN** `asignacion_box.estado` is `EN_CURSO` and `en_curso_desde` is at least 30 seconds before the operational clock
- **THEN** the next command for that episode calls the bed system with the same `clave` and the next `numero_intento`

### Requirement: Successful close stores one box
When the bed call returns a non-empty `box`, `asignacion_box.box` is null, and no other row has `estado` `BOX_ASIGNADO` for that label, the system SHALL set both assignment and patient box state to `BOX_ASIGNADO`, store that `box`, clear `ultimo_error`, leave `paciente.estado` as `EN_COLA`, append one `cambio_estado` row, and return HTTP 201. An occupied label MUST NOT be confirmed on the claimant.

#### Scenario: First success returns 201
- **WHEN** the bed system returns `box` `BOX-3` for `clave` `box:PAC-201:EV-0005`, no `box` is stored yet, and no other row holds `BOX-3` as `BOX_ASIGNADO`
- **THEN** `paciente.estado` is `EN_COLA`, `estado_box` is `BOX_ASIGNADO`, `box` is `BOX-3`, and the response is HTTP 201 with `estado` `asignado`

#### Scenario: Box audit row shares the close transaction
- **WHEN** a first successful assignment changes `estado_box` from `SIN_ASIGNAR` to `BOX_ASIGNADO`
- **THEN** `cambio_estado` contains `tipo` `box`, `desde` `SIN_ASIGNAR`, `hasta` `BOX_ASIGNADO`, `causa_tipo` `comando`, and `causa_id` equal to the `clave`

#### Scenario: CA5 records one box after two transient failures
- **WHEN** the first two attempts are HTTP 503 and the third returns `BOX-1` for the same `clave`, and no other row holds `BOX-1` as `BOX_ASIGNADO`
- **THEN** one `box` is stored, three attempts share that `clave`, the patient stays `EN_COLA` with `BOX_ASIGNADO`, and the simulator lists that `clave` once

#### Scenario: An occupied label is not a successful close
- **WHEN** the bed system returns a non-empty `box`, the claimant's `asignacion_box.box` is null, and another row already has `estado` `BOX_ASIGNADO` for that label
- **THEN** the response is not HTTP 201 and the claimant's `paciente.box` and `asignacion_box.box` stay null

### Requirement: Failure stays pending in queue
When the bed call ends without a `box` because retries are exhausted or the outcome is non-retryable, and the patient is still `EN_COLA`, the system SHALL set `estado_box` and `asignacion_box.estado` to `PENDIENTE_DE_BOX`, leave priority fields unchanged, append `cambio_estado` only if `estado_box` changed, store at most one `pendiente_de_box` alert for the episode, and return HTTP 200.

#### Scenario: CA6 timeout keeps the patient waiting
- **WHEN** three attempts for an episode end as `timeout`
- **THEN** the response is HTTP 200 with `estado` `pendiente_de_box`, `box` null, `intentos` 3, and `ultimo_error` `timeout`, and the patient remains `EN_COLA`

#### Scenario: Pending alert is unique per episode
- **WHEN** a command exhausts retries for `paciente_id` `PAC-201` episode `1`
- **THEN** exactly one `alerta` exists with `tipo` `pendiente_de_box` and `clave_dedup` `pendiente_de_box:PAC-201:1`

#### Scenario: A second exhaustion does not duplicate the alert
- **WHEN** the episode is already `PENDIENTE_DE_BOX` and another command exhausts retries
- **THEN** the episode still has one `pendiente_de_box` alert and no additional `cambio_estado` row is written for an unchanged `estado_box`

#### Scenario: Queue position is preserved
- **WHEN** the selected episode becomes `PENDIENTE_DE_BOX`
- **THEN** `GET /cola` keeps that episode in the same relative order, and `categoria`, `escalada_a`, and `triage_en` are unchanged

#### Scenario: Non-retryable outcome stops
- **WHEN** the first attempt is `http_4xx` or `respuesta_invalida`
- **THEN** `estado_box` is `PENDIENTE_DE_BOX`, `ultimo_error` is that classification, and no further attempt is sent for that command

### Requirement: Episode that leaves the queue is annulled
If the patient is not `EN_COLA` when the bed call returns, the system SHALL set `asignacion_box.estado` to `ANULADA`, leave `paciente` unchanged, and return HTTP 409 with `error.codigo` `episodio_ya_no_en_cola`.

#### Scenario: Care starts during the bed call
- **WHEN** `inicio_atencion` is accepted after the reserve commits and before close
- **THEN** `asignacion_box.estado` is `ANULADA`, the assignment command does not change `paciente`, and the response is HTTP 409 with `error.codigo` `episodio_ya_no_en_cola`

#### Scenario: Unexpected connector failure leaves the lock
- **WHEN** the bed connector raises after reserve commits and before a classified `ResultadoLlamadaResiliente` exists
- **THEN** `asignacion_box.estado` stays `EN_CURSO` until a later command whose `en_curso_desde` is at least `ASIGNACION_EN_CURSO_TTL_SEG` old reclaims the same `clave`

### Requirement: Conflicting box keeps the original
When a successful response carries a `box` different from a non-null stored `asignacion_box.box`, the system SHALL keep the stored `box`, leave the patient `BOX_ASIGNADO`, emit one `inconsistencia_camas` alert, and return HTTP 200 with `estado` `asignado`.

#### Scenario: A different label does not replace the stored box
- **WHEN** `asignacion_box.box` is `BOX-3` and a later success for the same `clave` returns `BOX-4`
- **THEN** `paciente.box` stays `BOX-3` and one `alerta` exists with `tipo` `inconsistencia_camas` and `clave_dedup` `inconsistencia_camas:{clave}:BOX-4`

### Requirement: Assignment response fields
A 200 or 201 body SHALL include `estado` (`asignado` or `pendiente_de_box`), `paciente_id`, `clave`, `box` (null when pending), `intentos` equal to `asignacion_box.total_intentos`, and `ultimo_error` (null when `estado` is `asignado`). `sistema.reloj_de_dominio` MUST stay unchanged. `ocurrido_en`, `registrado_en`, `emitida_en`, and `desde_en` MUST use the operational clock truncated to `YYYY-MM-DDTHH:MM`.

#### Scenario: Pending body uses cumulative attempts
- **WHEN** retries end as `timeout` for `PAC-201` and `clave` `box:PAC-201:EV-0005` on the first command
- **THEN** the body is `estado` `pendiente_de_box`, `paciente_id` `PAC-201`, `clave` `box:PAC-201:EV-0005`, `box` null, `intentos` equal to `total_intentos`, and `ultimo_error` `timeout`

#### Scenario: Domain clock does not move
- **WHEN** a command assigns a box or marks the episode `PENDIENTE_DE_BOX`
- **THEN** `sistema.reloj_de_dominio` is unchanged

### Requirement: Attempt history survives a failed close
`intento_asignacion` rows committed before close MUST remain if the close transaction rolls back, and that rollback MUST leave `paciente.estado_box` unchanged.

#### Scenario: Close failure keeps attempts and patient state
- **WHEN** attempt rows are already stored and the close transaction fails
- **THEN** those `intento_asignacion` rows remain and `paciente.estado_box` is the value from before close

### Requirement: Assignment integrity conflicts
The system SHALL map a second `clave` for the same episode to HTTP 409 `conflicto_episodio`, and reuse of a `clave` with a different patient or episode to HTTP 409 `conflicto_clave`, without calling the bed system.

#### Scenario: Second clave for the same episode
- **WHEN** an `asignacion_box` row already exists for the episode under a different `clave`
- **THEN** the response is HTTP 409 with `error.codigo` `conflicto_episodio` and no bed-system request is sent

### Requirement: Bed outage does not reverse accepted work
When the bed system is unreachable, a `POST /asignaciones-box` command SHALL still close the claimed episode as `PENDIENTE_DE_BOX` after the retry budget, persist one `pendiente_de_box` alert, and MUST NOT roll back previously accepted events or other patients' rows.

#### Scenario: Connection failure leaves the episode pending
- **WHEN** an eligible `EN_COLA` episode is claimed and every bed attempt is `error_conexion` or `timeout` until retries are exhausted
- **THEN** the assignment response is HTTP 200 with `estado` `pendiente_de_box` and `box` null, `paciente.estado` stays `EN_COLA`, `estado_box` is `PENDIENTE_DE_BOX`, and previously accepted `evento_recibido` rows for that patient remain `aceptado`

#### Scenario: Failed assignment does not mutate other episodes
- **WHEN** two `EN_COLA` episodes exist and assignment for the named patient exhausts retries because the bed system is down
- **THEN** the other episode's `paciente`, `evento_recibido`, and `estado_box` rows are unchanged

### Requirement: Later command recovers a pending clave
A later `POST /asignaciones-box` for an episode whose `estado_box` is `PENDIENTE_DE_BOX` SHALL reuse `clave` `box:{paciente_id}:{triage_event_id}`, MUST NOT start a worker or scheduler, and MUST NOT query `GET /estado` as part of recovery. If the bed system already stored that `clave`, the command SHALL confirm that same `box` and MUST NOT emit a second `pendiente_de_box` alert.

#### Scenario: Last attempt times out after the simulator binds the clave
- **WHEN** the first two attempts of a command fail without storing a `clave`, the last attempt stores a `box` then exceeds `CAMAS_TIMEOUT_SEG`, and the command returns `pendiente_de_box`
- **THEN** `GET /estado` on the simulator lists that `clave` once, the episode remains `PENDIENTE_DE_BOX` with `box` null, and exactly one `pendiente_de_box` alert exists for that episode

#### Scenario: Second command confirms the bound box
- **WHEN** that pending episode is targeted by a later `POST /asignaciones-box` while the simulator still holds the same `clave`
- **THEN** the response `estado` is `asignado`, `box` matches the simulator row, `GET /estado` still lists that `clave` once, `estado_box` is `BOX_ASIGNADO`, and the episode still has exactly one `pendiente_de_box` alert

#### Scenario: Recovery does not call GET /estado from urgencia
- **WHEN** a later command recovers a pending episode
- **THEN** `urgencia` sends only `POST /asignar` with the stored `clave` and does not call `GET /estado`

### Requirement: Group 1 does not release a bound clave after eligibility loss
When an episode leaves `EN_COLA` after a pending close, this change SHALL NOT add box release, `GET /estado` reconciliation, or a worker. A later `POST /asignaciones-box` for that patient SHALL be ineligible. Group 1 evidence is the outage path with **no** stored external `clave`. A `clave` already bound during the pending window, then abandoned because the episode left the queue, remains out of Group 1 (reduced HU-05-04B).

#### Scenario: Care start after pending does not release camas
- **WHEN** assignment against an unreachable bed system left `PENDIENTE_DE_BOX` with no external `clave`, and a valid `inicio_atencion` then moves the episode to `EN_ATENCION`
- **THEN** a later `POST /asignaciones-box` for that `paciente_id` is not eligible, `urgencia` does not call `GET /estado`, and the simulator is not asked to release a box
