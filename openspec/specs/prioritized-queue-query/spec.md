# prioritized-queue-query Specification

## Purpose

Provides a strictly read-only prioritized waiting queue query (`GET /cola`) so supervisors can inspect which `EN_COLA` patients should be attended next at an explicit or operational reference timestamp.

## Requirements

### Requirement: Prioritized queue inclusion and ordering
The system SHALL return only episodes currently in `EN_COLA` state, ordered deterministically by ascending `categoria_efectiva`, then descending `espera_min`, then ascending `paciente_id`, with 1-based `posicion`.

#### Scenario: CA1 and CA2 queue ordering at 11:05
- **WHEN** `GET /cola?referencia=2026-12-16T11:05` is called with `PAC-101` (`C3`, triage `10:00`), `PAC-102` (`C4`, triage `10:05`), `PAC-103` (`C2`, triage `10:20`), and `PAC-104` (`C4`, triage `07:00`) all in `EN_COLA`
- **THEN** the system returns HTTP `200` with `total: 4` and `cola` ordered as `PAC-103` (`categoria_efectiva: 2`, `escalada: false`, `motivo: null`), `PAC-104` (`categoria_efectiva: 3`, `escalada: true`, `motivo: "escalada de C4 a C3: espera 245 min > 2 x 120 min"`), `PAC-101` (`categoria_efectiva: 3`, `escalada: false`), and `PAC-102` (`categoria_efectiva: 4`, `escalada: false`)

#### Scenario: Deterministic tie-breaking by paciente_id
- **WHEN** two `EN_COLA` episodes have the same `categoria_efectiva` and identical `espera_min` at `referencia`
- **THEN** the episode with the lexicographically smaller `paciente_id` appears first

#### Scenario: Episodes outside EN_COLA are excluded
- **WHEN** patients exist in `REGISTRADO`, `EN_ATENCION`, or `CERRADO` alongside `EN_COLA` patients (including `PENDIENTE_DE_BOX` and `BOX_ASIGNADO` patients still in `EN_COLA`)
- **THEN** only `EN_COLA` episodes appear in `cola`, while `REGISTRADO`, `EN_ATENCION`, and `CERRADO` episodes are excluded

### Requirement: Reference timestamp resolution and validation
The system SHALL resolve `referencia` as `max(reloj_operativo, reloj_de_dominio)` when omitted, and SHALL reject an explicit `referencia` that is malformed or earlier than `reloj_de_dominio` with HTTP `422`.

#### Scenario: Default reference time when omitted
- **WHEN** `GET /cola` is called without `referencia`
- **THEN** the system evaluates the queue at `max(reloj.ahora(), reloj_de_dominio)` (or `reloj.ahora()` when `reloj_de_dominio` is unset) and echoes `referencia` in `YYYY-MM-DDTHH:MM` format

#### Scenario: Reject reference time earlier than reloj_de_dominio
- **WHEN** `GET /cola?referencia=2026-12-16T10:00` is called while `reloj_de_dominio` is `2026-12-16T11:05`
- **THEN** the system returns HTTP `422` with `ErrorResponse` containing `error.codigo: "referencia_pasada"`

#### Scenario: Reject malformed reference timestamp
- **WHEN** `GET /cola?referencia=invalid-date` or a timezone-aware timestamp is requested
- **THEN** the system returns HTTP `422` with `ErrorResponse`

### Requirement: Wait-time SLA and response schema completeness
The system SHALL include all `ColaItem` fields (`posicion`, `paciente_id`, `categoria`, `categoria_efectiva`, `escalada`, `motivo`, `triage_en`, `espera_min`, `tiempo_objetivo_min`, `excedido`, `exceso_min`, `estado_box`, `box`) for each queued episode.

#### Scenario: Strict greater-than SLA boundary
- **WHEN** a `C3` episode (`objetivo: 60`) has waited exactly `60` minutes (`espera_min: 60`) at `referencia`
- **THEN** `excedido` is `false` and `exceso_min` is `0`

#### Scenario: SLA exceeded calculation
- **WHEN** a `C3` episode (`objetivo: 60`) has waited `65` minutes at `referencia`
- **THEN** `excedido` is `true`, `exceso_min` is `5`, and `tiempo_objetivo_min` is `60`

### Requirement: Strictly read-only queue query
The system SHALL execute `GET /cola` without persisting alerts, escalations, state changes, or clock updates.

#### Scenario: Repeated queries produce zero side effects
- **WHEN** `GET /cola?referencia=2026-12-16T12:00` is called multiple times for episodes whose wait times exceed SLA or escalation thresholds
- **THEN** identical responses are returned and zero rows are inserted or modified in `alerta`, `cambio_estado`, `paciente`, or `sistema`

### Requirement: CA1 queue matches file at 11:05
After PAC-101 through PAC-104 events with `fecha_hora` less than or equal to `2026-12-16T11:05` are ingested and temporal evaluation runs at that corte, `GET /cola?referencia=2026-12-16T11:05` SHALL match `criterios_1_y_2.cola_esperada` from `05_urgencia/ejemplos_aceptacion.json` (order, `paciente_id`, `categoria_efectiva`, `escalada`, `motivo`). Tests SHALL read expected rows from that file, not from copied literals in production code.

#### Scenario: Named CA1 at 11:05
- **WHEN** those four patients' events through `2026-12-16T11:05` are ingested, evaluation runs at that corte, and the queue is queried at that `referencia`
- **THEN** `cola` matches `criterios_1_y_2.cola_esperada` from the JSON file

### Requirement: Full-day queue matches file at 12:00
After events with `fecha_hora` less than or equal to `2026-12-16T12:00` are ingested and temporal evaluation runs at that corte, `GET /cola?referencia=2026-12-16T12:00` SHALL match `dia_completo.cola_esperada` from `05_urgencia/ejemplos_aceptacion.json` for `paciente_id`, `categoria_efectiva`, and `escalada` in listed order. Expected values SHALL be read from that file.

#### Scenario: dia_completo cola at 12:00
- **WHEN** the official JSONL is loaded with corte `2026-12-16T12:00`, evaluation runs at that corte, and the queue is queried at that `referencia`
- **THEN** `cola` matches `dia_completo.cola_esperada` from the JSON file in order

### Requirement: Queue query survives bed unavailability
`GET /cola` SHALL return HTTP 200 without calling the bed system when the bed system is unreachable, and SHALL still include `EN_COLA` episodes whose `estado_box` is `PENDIENTE_DE_BOX`.

#### Scenario: Queue responds while beds are down
- **WHEN** the bed system does not accept connections and `GET /cola` is called with a valid `referencia`
- **THEN** the response is HTTP 200, no `POST /asignar` or `GET /estado` request is sent, and any `PENDIENTE_DE_BOX` episode that is `EN_COLA` remains in `cola` with `estado_box` `PENDIENTE_DE_BOX`
