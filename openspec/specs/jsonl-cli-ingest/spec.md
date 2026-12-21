# jsonl-cli-ingest Specification

## Purpose

Lets an operator load a UTF-8 JSONL event file through the `urgencia` CLI so a full challenge dataset can be replayed with a computed summary and without calling the bed system.

## Requirements

### Requirement: JSONL CLI load in file order
The CLI command `python -m urgencia cargar <jsonl>` SHALL read a UTF-8 JSONL file, process one event per non-empty line in file order, and give each line its own processing transaction.

#### Scenario: Valid file of one arrival
- **WHEN** an operator runs `python -m urgencia cargar` on a JSONL file with one valid `llegada` line
- **THEN** the process exits `0` and the summary reports `recibidos` 1 and `aceptados` 1

#### Scenario: Empty file
- **WHEN** an operator runs `python -m urgencia cargar` on an empty file
- **THEN** the process exits `0` and the summary reports `recibidos` 0, `aceptados` 0, `duplicados` 0, and `rechazados` empty

### Requirement: Load continues after an invalid line
The load SHALL count an unparseable or rejected line without stopping later lines, and SHALL print a computed summary of `recibidos`, `aceptados`, `duplicados`, and rejected `event_id`s.

#### Scenario: Invalid line then valid line
- **WHEN** a JSONL file contains an unparseable line followed by a valid `llegada`
- **THEN** both lines are counted, the valid event is accepted, and later lines still process

#### Scenario: Missing file is a process error
- **WHEN** the path does not exist or cannot be read
- **THEN** the process exits non-zero and does not print a success summary as if the file were loaded

#### Scenario: Invalid corte timestamp is a process error
- **WHEN** `--corte` or `evaluar --referencia` is not `YYYY-MM-DDTHH:MM`
- **THEN** the process exits `1` without a traceback as the success path

### Requirement: Optional inclusive corte filter
When `--corte` is supplied as `YYYY-MM-DDTHH:MM`, the load SHALL skip lines whose parseable `fecha_hora` is after that corte. When `--corte` is omitted, every non-empty line is processed.

#### Scenario: Corte at 12:00 skips later events
- **WHEN** an operator loads `05_urgencia/eventos.jsonl` with `--corte 2026-12-16T12:00`
- **THEN** only lines with `fecha_hora` less than or equal to `2026-12-16T12:00` are processed

#### Scenario: Default loads the whole file
- **WHEN** an operator loads a file without `--corte` that includes a line whose `fecha_hora` is after `2026-12-16T12:00`
- **THEN** that later line is processed in file order (not skipped)

### Requirement: Load does not assign boxes or evaluate time
JSONL load SHALL NOT call the bed system and SHALL NOT persist SLA, escalation, or saturation side effects as part of ingest.

#### Scenario: Load without a bed process
- **WHEN** `cargar` runs while no bed simulator is listening
- **THEN** events are still processed, `ConectorCamasHTTP.asignar_box` is not invoked, and no HTTP `POST /asignar` is sent

#### Scenario: Load does not emit temporal alerts by itself
- **WHEN** events up to `2026-12-16T12:00` are loaded and no separate temporal evaluation is run
- **THEN** no new `tiempo_excedido` or `saturacion` alerts and no `cambio_estado` rows with `tipo` `escalamiento` are written by the load command

### Requirement: Rerun of the same file is idempotent on domain
A second load of the same JSONL SHALL classify extra copies as duplicates, SHALL NOT apply a second domain transition for the same accepted `event_id`, and SHALL still exit `0` when the file is readable.

#### Scenario: File loaded twice
- **WHEN** the same valid JSONL is loaded a second time without `--corte`
- **THEN** the second summary counts those `event_id`s as `duplicados` and episode state matches the first load
