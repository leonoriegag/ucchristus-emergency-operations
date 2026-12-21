# bed-simulator Specification

## Purpose

Provides the in-memory simulated bed API used to assign box labels and to test idempotency, latency, and transient failure without a real hospital bed system.

## Requirements

### Requirement: Successful box assignment
The simulator SHALL accept `POST /asignar` with non-empty string fields `paciente_id` and `clave` and, on success, respond HTTP 200 with the assigned `paciente_id` and `box`.

#### Scenario: First new clave receives the first pool label
- **WHEN** a client posts a new `clave` for `paciente_id` `PAC-201` and the attempt succeeds
- **THEN** the response is HTTP 200 with `paciente_id` `PAC-201` and `box` `BOX-1`

### Requirement: Idempotent clave
The simulator SHALL return the stored assignment for a repeated `clave` and SHALL NOT create a second assignment or advance the box pool.

#### Scenario: Same clave returns the same box
- **WHEN** a `clave` has already been stored and the client posts `POST /asignar` again with that `clave`
- **THEN** the response contains the stored `box` and `GET /estado` lists that `clave` once

#### Scenario: Different paciente_id does not open a second assignment
- **WHEN** a client repeats a stored `clave` with a different `paciente_id`
- **THEN** the response returns the originally stored `paciente_id` and `box`, and `GET /estado` still lists one row for that `clave`

#### Scenario: Replay does not advance the seeded sequence
- **WHEN** a seeded process receives a repeated `clave` between two new claves
- **THEN** the outcomes of those new claves match a run that omitted the replay

### Requirement: Transient failure does not assign
On a failed new attempt the simulator SHALL respond HTTP 503 and SHALL NOT store that `clave` or advance the box pool.

#### Scenario: Failure leaves the pool unmoved
- **WHEN** the first new `POST /asignar` attempt is selected to fail and a later new `clave` succeeds
- **THEN** the failed response is HTTP 503, that `clave` is absent from `GET /estado`, and the successful `box` is `BOX-1`

### Requirement: Independent latency and failure draws
For each new attempt the simulator SHALL draw failure and latency independently. Failure SHALL occur when the draw is below `PROB_FALLO` (default 0.2). Latency SHALL be from 0 through `LATENCIA_MAX_SEG` seconds (default 6).

#### Scenario: Seeded sequence is repeatable
- **WHEN** two fresh processes use the same `SEMILLA` and receive the same sequence of new claves
- **THEN** each position has the same success or HTTP 503 outcome, the same latency, and the same `box` when successful

### Requirement: Fast mode scales waits
When `MODO_RAPIDO` is true, the simulator SHALL divide both random and forced waits by 10.

#### Scenario: Forced delay is divided by ten
- **WHEN** `MODO_RAPIDO` is true, control sets `retardo_seg` to 4, and a new attempt succeeds
- **THEN** that attempt waits 0.4 seconds

### Requirement: Deterministic fault control
`POST /control` SHALL set the number of following new attempts that fail with HTTP 503 and SHALL set or clear a forced wait. Control overrides SHALL NOT consume the seeded random sequence. An already stored `clave` SHALL ignore both overrides.

#### Scenario: Two forced failures then one success
- **WHEN** a client sets `fallos_consecutivos` to 2 and then posts three new claves
- **THEN** the first two responses are HTTP 503 with nothing stored, and the third response is HTTP 200 with one stored assignment

#### Scenario: Forced delay replaces the random wait
- **WHEN** `MODO_RAPIDO` is false, a client sets `retardo_seg` to 2, and a new attempt succeeds
- **THEN** that attempt waits 2 seconds

#### Scenario: Null delay restores random latency
- **WHEN** a client posts `retardo_seg` as null
- **THEN** later new attempts use the random latency draw again

#### Scenario: Omitted control fields stay unchanged
- **WHEN** a client posts only `fallos_consecutivos`
- **THEN** the current delay override remains unchanged

#### Scenario: Forced failures do not advance the seed
- **WHEN** a seeded process uses forced HTTP 503 responses and then clears that control
- **THEN** the next new attempts follow the seed from its first unused draw

#### Scenario: Stored clave ignores control
- **WHEN** a `clave` is already stored and control then sets failures and a delay
- **THEN** repeating that `clave` returns HTTP 200 with the stored `box` and does not consume a forced failure

### Requirement: Control acknowledgment
`POST /control` SHALL respond HTTP 200 with the remaining forced-failure count and the current delay override, or HTTP 422 when a field violates its minimum.

#### Scenario: Applied control state is echoed
- **WHEN** a client posts `fallos_consecutivos` 2 and `retardo_seg` 1.5
- **THEN** the response is HTTP 200 and reports 2 remaining forced failures and a delay override of 1.5

#### Scenario: Negative control value is rejected
- **WHEN** a client posts `fallos_consecutivos` -1
- **THEN** the response is HTTP 422 and the previous control state is unchanged

### Requirement: Late binding of a successful assignment
On a successful new attempt the simulator SHALL store the assignment before applying the wait.

#### Scenario: Estado shows the box while the response is still delayed
- **WHEN** a new successful attempt has a positive wait
- **THEN** `GET /estado` contains that `clave` and `box` before `POST /asignar` returns

### Requirement: Single assignment for one clave
Concurrent `POST /asignar` calls that share a new `clave` SHALL create exactly one assignment.

#### Scenario: Overlapping calls share one box
- **WHEN** two `POST /asignar` requests with the same new `clave` are in flight together and both succeed
- **THEN** both responses contain the same `box` and `GET /estado` lists that `clave` once

### Requirement: Rotating box labels
The simulator SHALL give each successive new successful `clave` the next label from `BOX-1` through `BOX-{CANTIDAD_BOXES}` (default 8) and then wrap. A repeated label SHALL NOT mean the earlier assignment was released.

#### Scenario: Pool wraps and keeps both rows
- **WHEN** `CANTIDAD_BOXES` new claves have succeeded and another new `clave` succeeds
- **THEN** the newest `box` is `BOX-1` and `GET /estado` still contains the first row and the newest row

#### Scenario: Distinct concurrent claves receive distinct next labels
- **WHEN** two new distinct claves succeed together
- **THEN** `GET /estado` contains both rows with two different next pool labels

### Requirement: No release and no exhaustion error
The simulator SHALL NOT expose a box-release operation and SHALL NOT reject a new `clave` because every label has already been issued.

#### Scenario: Wrap stays on the assignment contract
- **WHEN** more successful new claves have been stored than `CANTIDAD_BOXES`
- **THEN** each attempt is still HTTP 200 or HTTP 503, never an exhaustion status, and no request removes an existing `GET /estado` row

### Requirement: Invalid assignment request
The simulator SHALL reject a `POST /asignar` body that is not a JSON object or that lacks a non-empty string `paciente_id` or `clave`, and SHALL NOT store an assignment.

#### Scenario: Missing clave
- **WHEN** a client posts `{"paciente_id": "PAC-201"}`
- **THEN** the response is HTTP 422 with `{"error": "solicitud_invalida"}` and `GET /estado` is unchanged

### Requirement: Assignment listing
`GET /estado` SHALL return HTTP 200 and `{"asignaciones": [...]}` containing only successful assignments, in storage order, each with `clave`, `paciente_id`, and `box`.

#### Scenario: No assignments yet
- **WHEN** no attempt has succeeded
- **THEN** `GET /estado` returns HTTP 200 and `{"asignaciones": []}`

#### Scenario: Failed attempt is omitted
- **WHEN** an attempt returns HTTP 503
- **THEN** that `clave` is absent from `asignaciones`

### Requirement: Process-local state
The simulator SHALL keep assignments and control overrides only in the running process. A new process SHALL start with an empty assignment list and no forced failure or delay.

#### Scenario: Restart clears assignments
- **WHEN** a process that stored an assignment is replaced by a new process
- **THEN** `GET /estado` returns an empty `asignaciones` array

### Requirement: Loopback process without clinical state
The simulator process SHALL listen on `127.0.0.1` port `8001` and SHALL assign boxes using only the request, the pool, the seed, and control state.

#### Scenario: Assignment does not require the emergency database
- **WHEN** the emergency service database is absent and a client posts a valid new `POST /asignar`
- **THEN** the simulator still returns HTTP 200 or HTTP 503 from its own state

### Requirement: Assignment attempt log
The simulator SHALL emit one structured log record for each `POST /asignar`, including `clave`, `paciente_id`, the outcome, and `box` when a box is returned.

#### Scenario: Successful attempt is logged
- **WHEN** `POST /asignar` returns HTTP 200 for a new `clave`
- **THEN** the process log includes that `clave`, `paciente_id`, a new-assignment outcome, and the returned `box`
