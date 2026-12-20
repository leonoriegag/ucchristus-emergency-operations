# active-box-exclusivity Specification

## Purpose

Keeps one active local holder for each box label so a rotated simulator label cannot be confirmed for a second episode.

## Requirements

### Requirement: Simulator exclusivity is limited to one clave
The bed simulator SHALL return the same box for a repeated `clave` and SHALL list each stored `clave` once from `GET /estado`. After the configured pool wraps, a new `clave` SHALL reuse a label that an earlier `clave` still holds. The urgencia service MUST NOT treat that wrap as a release.

#### Scenario: A repeated clave returns the original box
- **WHEN** `POST /asignar` succeeds for a `clave` and the same `clave` is sent again
- **THEN** the second response returns the same `paciente_id` and `box`, and `GET /estado` lists that `clave` once

#### Scenario: Pool wrap reuses a label that is still held
- **WHEN** the simulator has already stored one successful `clave` for every label in the pool and a further new `clave` succeeds
- **THEN** the new `clave` receives `BOX-1` while the first `clave` still returns `BOX-1`

### Requirement: Only an active assignment occupies a label
The system SHALL treat a label as occupied only when an `asignacion_box` row has `estado` `BOX_ASIGNADO` and `box` equal to that label. Rows in `EN_CURSO`, `PENDIENTE_DE_BOX`, or `ANULADA` MUST NOT occupy a label.

#### Scenario: A pending episode does not block the label
- **WHEN** one episode is `PENDIENTE_DE_BOX` with `box` null and another eligible episode receives `BOX-1`
- **THEN** the second episode is confirmed `BOX_ASIGNADO` with `box` `BOX-1`

#### Scenario: An annulled assignment does not occupy the label
- **WHEN** an assignment is `ANULADA` and another eligible episode receives a label that no `BOX_ASIGNADO` row holds
- **THEN** that other episode is confirmed `BOX_ASIGNADO` with the returned label

### Requirement: An active box label is unique
The schema SHALL reject a second `asignacion_box` row that has `estado` `BOX_ASIGNADO` and the same non-null `box` as an existing active row.

#### Scenario: A second active row for one label fails
- **WHEN** one row is `BOX_ASIGNADO` with `box` `BOX-1` and another row is inserted or updated to `BOX_ASIGNADO` with `box` `BOX-1`
- **THEN** SQLite raises `IntegrityError` and the first row remains the only active holder of `BOX-1`

### Requirement: An occupied label is not confirmed
When a successful bed response returns a label that another episode already holds as `BOX_ASIGNADO`, and the claimant's stored `box` is null, the system SHALL leave the claimant `EN_COLA` and `PENDIENTE_DE_BOX`, keep both box fields null, set `ultimo_error` to `box_ocupado`, store one `inconsistencia_camas` alert, and return HTTP 200.

#### Scenario: The claimant stays pending
- **WHEN** `PAC-A` episode `1` is `BOX_ASIGNADO` with `BOX-1` and `PAC-B` receives `BOX-1` with no stored box
- **THEN** the response is HTTP 200 with `estado` `pendiente_de_box`, `box` null, `ultimo_error` `box_ocupado`, and `clave` `box:PAC-B:{triage_event_id}`
- **AND** `PAC-B` stays `EN_COLA` with `estado_box` `PENDIENTE_DE_BOX` and `box` null
- **AND** `PAC-B`'s `asignacion_box.box` stays null and `PAC-A` stays `BOX_ASIGNADO` with `BOX-1`
- **AND** one alert has `tipo` `inconsistencia_camas` and `clave_dedup` `inconsistencia_camas:{clave}:box_ocupado:BOX-1`
- **AND** `sistema.reloj_de_dominio` is unchanged

#### Scenario: The first collision writes one box audit row
- **WHEN** the claimant's `estado_box` changes from `SIN_ASIGNAR` to `PENDIENTE_DE_BOX` because the label is occupied
- **THEN** `cambio_estado` gains one row with `tipo` `box`, `hasta` `PENDIENTE_DE_BOX`, `causa_tipo` `comando`, and `causa_id` equal to the `clave`

#### Scenario: A repeated collision does not add another alert or audit row
- **WHEN** the same claimant receives the same occupied label again and `estado_box` is already `PENDIENTE_DE_BOX`
- **THEN** the command reuses the same `clave`, exactly one alert with that `clave_dedup` exists, and no further `cambio_estado` row is written for the unchanged `estado_box`

### Requirement: A stored box takes precedence over the returned label
When the claimant's `asignacion_box.box` is already non-null, the system SHALL keep that stored box and MUST NOT apply the occupied-label pending close to replace it.

#### Scenario: A different stored label stays confirmed
- **WHEN** the claimant's stored `box` is `BOX-3` and a later success for the same `clave` returns `BOX-1`, which another episode holds as `BOX_ASIGNADO`
- **THEN** the claimant stays `BOX_ASIGNADO` with `box` `BOX-3` and the response `estado` is `asignado`

#### Scenario: Confirming an occupied stored label does not clear it
- **WHEN** the claimant's stored `box` is `BOX-3`, another row is already `BOX_ASIGNADO` with `BOX-3`, and a later success returns a different label
- **THEN** the command does not end as `box_ocupado` and the stored `box` remains `BOX-3`

### Requirement: Occupant identity stays on the alert
The assignment HTTP body SHALL NOT include the occupying patient. The alert `datos_json` SHALL include `clave`, `box`, `paciente_id_ocupante`, and `episodio_ocupante`.

#### Scenario: The response hides the occupant
- **WHEN** a command ends as `box_ocupado` for `BOX-1` held by `PAC-A` episode `1`
- **THEN** the HTTP body has no occupant fields, and `GET /alertas?tipo=inconsistencia_camas` returns `paciente_id_ocupante` `PAC-A` and `episodio_ocupante` `1`

### Requirement: Re-entry keeps the previous active box
Closing an episode and opening the next one SHALL leave the previous `asignacion_box` row `BOX_ASIGNADO`. The new episode SHALL use `clave` `box:{paciente_id}:{new_triage_event_id}`.

#### Scenario: The previous label is still occupied after re-entry
- **WHEN** episode `1` is `BOX_ASIGNADO` with `BOX-1`, the patient reaches `CERRADO`, a new episode is `EN_COLA` with a new triage event id, and the bed system returns `BOX-1`
- **THEN** episode `1`'s assignment row is still `BOX_ASIGNADO` with `BOX-1`, and the new episode ends as `box_ocupado`

#### Scenario: A free label confirms the new episode
- **WHEN** episode `1` is `BOX_ASIGNADO` with `BOX-1`, the patient reaches `CERRADO`, a new episode is `EN_COLA` with a new triage event id, and the first bed response for that new `clave` is `BOX-2` while no active row holds `BOX-2`
- **THEN** the new episode is `BOX_ASIGNADO` with `BOX-2` and `clave` `box:{paciente_id}:{new_triage_event_id}`, and episode `1`'s row is unchanged
- **AND** a later command for a `clave` the bed system already stored does not receive a different label from this change

### Requirement: Clinical closure does not free a box
`alta` and `hospitalizacion` SHALL NOT delete or rewrite the episode's `asignacion_box` row. The system SHALL NOT expose an operation that releases a box.

#### Scenario: Discharge leaves the active assignment
- **WHEN** an episode that is `BOX_ASIGNADO` with `BOX-1` receives `alta` or `hospitalizacion`
- **THEN** that `asignacion_box` row remains `estado` `BOX_ASIGNADO` and `box` `BOX-1`

### Requirement: Concurrent commands confirm one holder of a label
Two overlapping assignment commands for different episodes that both receive the same label SHALL confirm exactly one `BOX_ASIGNADO` holder and SHALL end the other as `box_ocupado` without HTTP 500.

#### Scenario: Two episodes receive BOX-1 together
- **WHEN** two eligible episodes are assigned at the same time and both bed responses are `BOX-1`
- **THEN** one row is `BOX_ASIGNADO` with `BOX-1`, the other episode is `PENDIENTE_DE_BOX` with `ultimo_error` `box_ocupado`, and neither command returns HTTP 500

### Requirement: Concurrent commands for one episode leave one row
Two overlapping `POST /asignaciones-box` commands for the same episode SHALL leave one `asignacion_box` row whose `clave` is `box:{paciente_id}:{triage_event_id}`.

#### Scenario: The same patient is claimed twice
- **WHEN** two commands target the same eligible episode at the same time
- **THEN** exactly one `asignacion_box` row exists for that episode and its `clave` is `box:{paciente_id}:{triage_event_id}`
