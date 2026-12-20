# Spec Delta

## MODIFIED Requirements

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
