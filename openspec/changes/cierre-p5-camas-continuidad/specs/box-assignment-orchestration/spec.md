# Spec Delta

## ADDED Requirements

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
